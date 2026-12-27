"""Contract and failure paths for application restart. No real Kit shutdown in pytest."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from isaac_sim_mcp_extension.handlers import restart
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session as connect

from isaac_mcp.output_contract import output_schema
from isaac_mcp.tools import register_all_tools


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    app = Mock()
    api = SimpleNamespace(get_app=lambda: app)
    kit = SimpleNamespace(app=api)
    monkeypatch.setitem(sys.modules, "omni.kit.app", api)
    monkeypatch.setitem(sys.modules, "omni.kit", kit)
    monkeypatch.setattr(sys.modules["omni"], "kit", kit, raising=False)
    monkeypatch.setattr(restart, "list_jobs", lambda **kw: {"data": {"count": 0}})
    monkeypatch.setattr(restart, "_verify", lambda p: p.read_bytes())
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    source = tmp_path / "original.usda"
    source.write_text("before")
    root = Mock(anonymous=False, realPath=str(source), dirty=True)

    def save():
        source.write_text("after")
        root.dirty = False
        return True

    root.Save.side_effect = save
    root.Export.side_effect = lambda dest: Path(dest).write_text("copy")
    stage = Mock()
    stage.GetRootLayer.return_value = root
    stage.GetSessionLayer.return_value = None
    stage.GetUsedLayers.return_value = [root]
    adapter = Mock()
    adapter.get_stage.return_value = stage
    adapter.get_simulation_state.return_value = {"timeline_state": "stopped"}
    return restart.RestartHandler(adapter), app, root, source


@pytest.mark.parametrize("explicit", [False, True])
def test_restart_saves_current_source_before_request(runtime, explicit):
    invoke, app, root, source = runtime

    def inspect_source(**kwargs):
        assert source.read_text() == "after"

    app.restart.side_effect = inspect_source
    result = invoke(save=True, save_path=str(source) if explicit else None)
    assert result["code"] == "RESTART_REQUESTED"
    assert result["data"]["save_mode"] == "in_place"
    assert result["data"]["saved"]
    root.Save.assert_called_once()
    assert invoke(save=False)["code"] == "RESTART_PENDING"
    app.restart.assert_called_once_with(args=[], overwrite_args=False, uncancellable=True)


@pytest.mark.parametrize("mode", ["generated", "save_as", "discard"])
def test_restart_other_destinations(runtime, tmp_path, mode):
    invoke, app, root, source = runtime
    if mode == "generated":
        root.realPath, root.anonymous = "", True
    path = tmp_path / "new.usda" if mode == "save_as" else None
    result = invoke(save=mode != "discard", save_path=str(path) if path else None)
    data = result["data"]
    assert data["save_mode"] == mode and data["restart_requested"]
    assert source.read_text() == "before"
    if mode == "discard":
        assert not data["saved"] and data["save_path"] is None
        root.Export.assert_not_called()
    else:
        assert data["saved"] and Path(data["save_path"]).read_text() == "copy"
    app.restart.assert_called_once()


@pytest.mark.parametrize(
    "reason",
    [
        "save_failure",
        "reopen_failure",
        "exists",
        "wrong_extension",
        "relative",
        "bad_boolean",
        "path_without_save",
        "busy",
        "playing",
        "other_layer",
    ],
)
def test_failed_save_or_unsafe_request_keeps_kit_running(runtime, monkeypatch, reason):
    invoke, app, root, source = runtime
    args = {"save": True}
    if reason == "save_failure":
        root.Save.side_effect = None
        root.Save.return_value = False
    if reason == "reopen_failure":
        monkeypatch.setattr(restart, "_verify", Mock(side_effect=RuntimeError("bad USD")))
    if reason == "exists":
        other = source.with_name("existing.usda")
        other.write_text("original")
        args["save_path"] = str(other)
    if reason == "wrong_extension":
        args["save_path"] = str(source.with_suffix(".txt"))
    if reason == "relative":
        args["save_path"] = "relative.usd"
    if reason == "bad_boolean":
        args["save"] = "false"
    if reason == "path_without_save":
        args.update(save=False, save_path=str(source))
    if reason == "busy":
        monkeypatch.setattr(restart, "list_jobs", lambda **kw: {"data": {"count": 1}})
    if reason == "playing":
        invoke.adapter.get_simulation_state.return_value = {"timeline_state": "playing"}
    if reason == "other_layer":
        invoke.adapter.get_stage().GetUsedLayers.return_value = [root, Mock(dirty=True)]
    response = invoke(**args)
    assert response["status"] == "error"
    assert response["data"]["restart_requested"] is False
    app.restart.assert_not_called()
    if reason == "exists":
        assert other.read_text() == "original"


def test_progressive_restart_input_and_output(monkeypatch):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", "progressive")
    monkeypatch.setenv("ISAAC_MCP_OUTPUT_SCHEMA", "on_demand")
    app = FastMCP("runtime-control")
    conn = Mock(port=8766)
    conn.send_command.return_value = {
        "status": "success",
        "code": "RESTART_REQUESTED",
        "data": {
            "save_mode": "in_place",
            "saved": True,
            "save_path": "D:/test.usd",
            "restart_requested": True,
            "previous_pid": 123,
        },
    }
    register_all_tools(app, lambda: conn)
    name = "runtime_control"
    args = {"action": "restart", "save": True, "save_path": None}

    async def run():
        async with connect(app._mcp_server) as c:
            assert name not in {x.name for x in (await c.list_tools()).tools}
            req = {"name": name, "selectors": {"action": "restart"}}
            await c.call_tool("load_tools", {"tools": [req], "output_schemas": [name]})
            tool = next(t for t in (await c.list_tools()).tools if t.name == name)
            assert tool.annotations.destructiveHint and not tool.annotations.idempotentHint
            assert tool.outputSchema == output_schema(name)
            assert tool.inputSchema["properties"]["save"]["description"]
            validator = Draft202012Validator(tool.inputSchema)

            async def plan(*steps):
                result = await c.call_tool("preflight_plan", {"steps": list(steps)})
                data = result.structuredContent["data"]
                assert not data["dispatched"]
                return data["valid"]

            step = {"name": name, "arguments": args}
            for invalid in [
                {"action": "restart"},
                dict(args, save="false"),
                dict(args, save=False, save_path="D:/test.usd"),
                dict(args, save_path="relative.usd"),
                dict(args, save_path="D:/test.txt"),
                dict(args, action="quit"),
            ]:
                assert not validator.is_valid(invalid)
                assert not await plan({"name": name, "arguments": invalid})
            assert not await plan(step, {"name": "get_scene_info", "arguments": {}})
            assert not await plan({"name": "control_timeline", "arguments": {"action": "play"}}, step)
            for valid in [
                {"action": "restart", "save": False},
                {"action": "restart", "save": True},
                dict(args, save_path="D:/test.usd"),
                args,
            ]:
                validator.validate(valid)
                assert await plan({"name": name, "arguments": valid})
            conn.send_command.assert_not_called()
            result = await c.call_tool(name, args)
            assert not result.isError
            assert json.loads(result.content[0].text)["data"] == result.structuredContent["data"]
            Draft202012Validator(tool.outputSchema).validate(result.structuredContent)
            conn.send_command.assert_called_once_with("simulation.restart", {"save": True, "save_path": None})

    asyncio.run(run())
