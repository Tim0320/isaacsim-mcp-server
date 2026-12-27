"""Server boundary tests. No sockets or running Kit instance required."""

import asyncio
import json
import re
from unittest.mock import Mock

import pytest
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from isaac_mcp.connection import IsaacConnection
from isaac_mcp.output_contract import output_schema
from isaac_mcp.responses import normalize_response
from isaac_mcp.runtime_status import IsaacRuntimeUnavailableError
from isaac_mcp.tool_profiles import REPLACED_LEGACY_TOOLS
from isaac_mcp.tools import register_all_tools


def _app(monkeypatch, profile="full"):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", profile)
    conn = Mock(port=8766)
    conn.send_command.return_value = {"status": "success", "data": {}}
    app = FastMCP("boundary")
    register_all_tools(app, lambda: conn)
    return app, conn


def test_timeout_after_send_is_uncertain_and_not_retried(monkeypatch):
    conn = IsaacConnection(host="127.0.0.1", port=8877)
    transport = Mock()
    conn.sock = transport
    monkeypatch.setattr(conn, "connect", lambda: True)
    monkeypatch.setattr(conn, "receive_full_response", Mock(side_effect=TimeoutError("timeout")))
    result = conn.send_command("physics.configure_body", {"mass_kg": 2.0}, command_id="uncertain")
    transport.sendall.assert_called_once()
    assert result["command_id"] == "uncertain"
    assert result["status"] == "timeout" and result["data"]["runtime"]["command_delivery"] == "unknown"
    assert conn.sock is None


@pytest.mark.parametrize("chunks", [[b""], [b'{"status":"succ', b""]])
def test_disconnect_after_send_is_uncertain_even_if_runtime_recovers(monkeypatch, chunks):
    conn = IsaacConnection(host="127.0.0.1", port=8877)
    transport = Mock()
    conn.sock = transport
    transport.recv.side_effect = chunks
    monkeypatch.setattr(conn, "connect", lambda: True)
    monkeypatch.setattr(
        "isaac_mcp.connection.get_runtime_status", lambda **_: {"availability_code": "ISAAC_RUNTIME_READY"}
    )
    with pytest.raises(IsaacRuntimeUnavailableError) as exc:
        conn.send_command("physics.configure_body", {"mass_kg": 2.0}, command_id="lost")
    body = exc.value.to_response()
    transport.sendall.assert_called_once()
    assert body["status"] == "error" and body["code"] == "ISAAC_CONNECTION_LOST"
    assert body["command_id"] == "lost" and body["data"]["runtime"]["command_delivery"] == "unknown"
    assert conn.sock is None


def test_all_tools_publish_closed_objects_and_reject_extra_fields_before_defaults(monkeypatch):
    app, conn = _app(monkeypatch)

    async def run():
        for tool in await app.list_tools():
            assert tool.inputSchema["additionalProperties"] is False
            result = await app.call_tool(tool.name, {"preveiw": True, "command_id": "unknown-key"})
            body = json.loads(result.content[0].text)
            assert result.isError, tool.name
            assert result.structuredContent == {**body, "result": result.content[0].text}, tool.name
            Draft202012Validator(output_schema(tool.name)).validate(result.structuredContent)
            assert body["code"] == "INVALID_ARGUMENT" and body["command_id"] == "unknown-key"
            assert body["data"] == {"reason": "CLIENT_UNKNOWN_FIELD", "dispatched": False}

    asyncio.run(run())
    conn.send_command.assert_not_called()


def test_protocol_blocks_unsafe_payloads_without_losing_error_envelope(monkeypatch):
    app, conn = _app(monkeypatch)
    path = "/World/Probe"
    examples = [
        ("clear_scene", {"preview": True}),
        ("physics_body_config", dict(action="configure", prim_path=path, mass_kg=2, preview=True)),
        ("physics_body_config", dict(action="get", prim_path=path, mass_kg=1)),
        ("configure_physics_body", dict(prim_path=path, mass=2.0)),
        ("configure_physics_body", dict(prim_path=path)),
        ("query_prim", dict(action="get")),
        ("query_prim", dict(action="list", prim_path=path)),
        ("light_config", dict(action="modify", prim_path=path, position=[1, 2, 3])),
        ("material_definition", dict(action="create", material_path=path)),
        ("create_ros2_publisher", dict(publisher_type="clock", target_prims=[path])),
        ("set_human_action", dict(action="idle", human_path=path, target_position=[1, 2, 3])),
        ("apply_stage_batch", dict(preview=False, operations=[dict(operation="set_variant", preview=True)])),
        ("apply_stage_batch", dict(preview=False, operations=[dict(operation="set_attribute", overwrite="false")])),
        (
            "edit_composition_arc",
            dict(prim_path=path, arc_type="reference", action="clear", asset_path="one.usda", preview=False),
        ),
        ("cancel_job", dict(job_id="sdg-42")),
        ("job_control", dict(action="cancel", job_id="sdg-42")),
        ("get_isaac_logs", dict(clear="false")),
        ("create_object", dict(scale="[1,2,3]")),
        *[("delete_action_graph", dict(graph_path=path, preview=v)) for v in (None, 0, 1, "true", "false")],
    ]

    async def run():
        async with create_connected_server_and_client_session(app) as client:
            for name, args in examples:
                reply = await client.call_tool(name, dict(args, command_id="check-rejection"))
                assert reply.isError, (name, args)
                body = json.loads(reply.content[0].text)
                assert reply.structuredContent == {**body, "result": reply.content[0].text}
                assert body["status"] == "error" and body["code"] == "INVALID_ARGUMENT"
                assert body["command_id"] == "check-rejection"
                assert body["data"]["dispatched"] is False

    asyncio.run(run())
    conn.send_command.assert_not_called()


def test_both_body_entry_points_preserve_omissions_and_explicit_false(monkeypatch):
    app, conn = _app(monkeypatch)

    async def run():
        for name, selector in [("configure_physics_body", {}), ("physics_body_config", {"action": "configure"})]:
            for changes in [{"mass_kg": 2.0}, {"collider_enabled": False}]:
                args = {"prim_path": "/World/Probe", **changes}
                await app.call_tool(name, {**selector, **args})
                conn.send_command.assert_called_with("physics.configure_body", {**args, "preserve_unspecified": True})
        for flag in (True, False):
            await app.call_tool("delete_action_graph", dict(graph_path="/World/Graph", preview=flag))
            assert conn.send_command.call_args.args[1]["preview"] is flag

    asyncio.run(run())


@pytest.mark.parametrize(
    "status,code,expected",
    [
        ("success", "OK", False),
        ("error", "FAILED", True),
        ("timeout", "TIMEOUT", True),
        ("unsupported", "UNAVAILABLE", True),
        ("partial", "PARTIAL_SUCCESS", False),
        ("cancelled", "CANCELLED", True),
        ("cancelled", "JOB_CANCELLED", False),
        ("cancelled", "MOTION_CANCELLED", False),
        ("failed", "X", True),
        ("unknown", "X", True),
    ],
)
def test_failure_signals_preserve_downstream_evidence(monkeypatch, status, code, expected):
    app, conn = _app(monkeypatch)
    conn.send_command.return_value = {
        "status": status,
        "code": code,
        "command_id": "downstream",
        "readback": {"rolled_back": False},
        "warnings": ["check"],
        "artifacts": [{"handle": "fixture"}],
    }

    async def run():
        async with create_connected_server_and_client_session(app) as client:
            result = await client.call_tool("get_scene_info", {"command_id": "caller"})
            b = json.loads(result.content[0].text)
            assert result.isError is expected
            assert b["command_id"] == "downstream" and "COMMAND_ID_MISMATCH" in b["warnings"][-1]
            assert b["artifacts"] == [{"handle": "fixture"}] and b["readback"] == {"rolled_back": False}
            if status in {"failed", "unknown"}:
                assert b["code"] == "INVALID_RESPONSE_STATUS" and b["data"]["original_status"] == status
                assert normalize_response(b) == b
            else:
                assert (b["status"], b["code"]) == (status, code)

    asyncio.run(run())


def test_compact_help_only_mentions_visible_mcp_names(monkeypatch):
    app, _ = _app(monkeypatch, "consolidated")
    for t in asyncio.run(app.list_tools()):
        help_text = (t.description or "") + " " + json.dumps(t.inputSchema)
        # Names after a dot are literal socket commands, e.g. sensors.capture_image.
        assert not (set(re.findall(r"(?<![.\w])\w+", help_text)) & REPLACED_LEGACY_TOOLS), t.name
        assert "\nArgs:\n" not in (t.description or "")
    assert "sensors.capture_image" in json.dumps(app._tool_manager.get_tool("start_job").parameters)


def test_capability_summary_is_opt_in_and_preserves_diagnostics(monkeypatch):
    app, conn = _app(monkeypatch, "consolidated")
    conn.send_command.side_effect = lambda _: {
        "status": "success",
        "command_id": "probe",
        "data": {
            "extension": {"command_count": 3, "command_names": ["x", "y", "z"]},
            "backend_matrix": {"active_backend": "physx"},
            "command": {"write": False},
        },
    }

    async def run():
        async with create_connected_server_and_client_session(app) as client:
            summary = json.loads((await client.call_tool("get_capabilities", {"detail": "summary"})).content[0].text)
            complete = json.loads((await client.call_tool("get_capabilities", {})).content[0].text)
            assert summary["command_id"] == "probe" and summary["data"]["command"] == {"write": False}
            assert summary["data"]["active_backend"] == "physx"
            assert summary["data"]["extension"]["command_count"] == 3
            assert "command_names" not in summary["data"]["extension"]
            assert "consolidated_replacements" not in summary["data"]["mcp_server"]
            assert complete["data"]["extension"]["command_names"] == ["x", "y", "z"]
            assert complete["data"]["mcp_server"]["consolidated_replacements"]

    asyncio.run(run())
