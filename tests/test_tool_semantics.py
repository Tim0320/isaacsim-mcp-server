"""Public MCP contracts across fixed profiles and progressive projections."""

import asyncio
import json
from unittest.mock import Mock

import pytest
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from isaac_mcp.disclosure.catalog import ALIASES, CORE, PRIMARY, READ_ACTIONS
from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.disclosure.schemas import project, variants
from isaac_mcp.disclosure.server import _accepted
from isaac_mcp.responses import STATUSES
from isaac_mcp.tools import _serialize_tool_response, register_all_tools


def _app(monkeypatch, profile):
    monkeypatch.setenv("ISAAC_MCP_OUTPUT_SCHEMA", "inline")
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", profile)
    app = FastMCP("contracts")
    conn = Mock(port=8766)
    register_all_tools(app, lambda: conn)
    return app, conn


def _check(tool):
    assert tool.description.strip()
    hints = tool.annotations.model_dump(exclude_none=True)
    assert set(hints) == {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"}
    assert all(type(flag) is bool for flag in hints.values())
    assert not (hints["readOnlyHint"] and hints["destructiveHint"])
    for key, field in tool.inputSchema["properties"].items():
        assert field.get("description", "").strip(), (tool.name, key)
    schema = tool.outputSchema
    assert schema["additionalProperties"] is False
    assert (
        set(schema["required"])
        == set(schema["properties"]) - {"recovery"}
        == {
            "status",
            "code",
            "message",
            "data",
            "readback",
            "warnings",
            "artifacts",
            "command_id",
            "timing",
            "schema_version",
            "result",
        }
    )
    assert schema["properties"]["recovery"] == {"type": "object"}
    assert set(schema["properties"]["status"]["enum"]) == STATUSES
    assert schema["properties"]["result"]["type"] == "string"


@pytest.mark.parametrize("profile", ["legacy", "full", "consolidated", "progressive"])
def test_every_public_tool_and_operation_has_contract(monkeypatch, profile):
    app, conn = _app(monkeypatch, profile)
    entries = {tool.name: tool for tool in asyncio.run(app.list_tools())}
    for tool in entries.values():
        _check(tool)
    if profile == "progressive":
        assert set(entries) == set(CORE) | set(CONTROLS)
        assert entries["discover_tools"].annotations.readOnlyHint
        for key in ("load_tools", "preflight_plan"):
            assert not entries[key].annotations.readOnlyHint
            assert not entries[key].annotations.openWorldHint
        for key in ("tools", "steps"):
            parent = entries["load_tools" if key == "tools" else "preflight_plan"]
            nested = parent.inputSchema["properties"][key]["items"]["properties"]
            assert all(p["description"] for p in nested.values())
    if profile == "full":
        assert set(entries) == set(PRIMARY) | set(ALIASES)
        for name in PRIMARY:
            for selectors in variants(entries[name]):
                view = project(entries[name], selectors)
                _check(view)
                if name in READ_ACTIONS:
                    assert view.annotations.readOnlyHint == (selectors["action"] == READ_ACTIONS[name])
                    assert not entries[name].annotations.readOnlyHint
        for name in ("get_physics_body", "get_semantic_labels", "get_motion_status", "get_material_binding"):
            assert entries[name].annotations.readOnlyHint
        for name in ("get_isaac_logs", "read_artifact", "capture_image", "configure_physics_body"):
            assert not entries[name].annotations.readOnlyHint
        for name in ("execute_script", "create_ros2_tf_publisher", "generate_3d"):
            assert entries[name].annotations.openWorldHint
        assert entries["delete_object"].annotations.destructiveHint
        assert not entries["create_object"].annotations.idempotentHint
        material = entries["material_definition"]
        assert entries["create_material"].annotations.destructiveHint
        assert project(material, {"action": "create", "material_type": "pbr"}).annotations.destructiveHint
        assert not project(material, {"action": "create", "material_type": "physics"}).annotations.destructiveHint
        lidar = entries["get_lidar_point_cloud"]
        assert project(lidar, {"return_mode": "metadata"}).annotations.readOnlyHint
        assert not project(lidar, {"return_mode": "artifact"}).annotations.readOnlyHint
        for mode, units in {"position": "rad or m", "velocity": "rad/s or m/s", "effort": "N·m or N"}.items():
            view = project(entries["set_joint_command"], {"mode": mode})
            assert units in view.inputSchema["properties"]["values"]["description"]
        assert "density_kg_m3" in entries["configure_physics_body"].inputSchema["properties"]["mass_kg"]["description"]
        assert "[0, 1]" in entries["create_material"].inputSchema["properties"]["restitution"]["description"]
        assert "forward_mps" not in project(entries["control_mobile_base_velocity"], {"action": "stop"}).description
    conn.send_command.assert_not_called()


@pytest.mark.parametrize(
    "status,code,error,advance",
    [
        ("success", "OK", False, True),
        ("partial", "PARTIAL", False, False),
        ("error", "FAILED", True, False),
        ("unsupported", "NO_BACKEND", True, False),
        ("timeout", "TIMEOUT", True, False),
        ("cancelled", "CANCELLED", True, False),
        ("cancelled", "JOB_CANCELLED", False, True),
        ("cancelled", "MOTION_CANCELLED", False, True),
    ],
)
def test_envelope_and_plan_advancement(status, code, error, advance):
    reply = _serialize_tool_response(
        {"status": status, "code": code, "data": {"p": 1}, "readback": {"ok": True}},
        2.0,
        command_id="wire",
        native_results=True,
    )
    text = reply.content[0].text
    assert reply.structuredContent == {**json.loads(text), "result": text}
    assert reply.structuredContent["readback"] == {"ok": True}
    assert reply.isError is error
    assert _accepted(reply) is advance
    assert _accepted((None, {"result": text})) is advance


def test_named_discovery_and_ordered_plan_over_mcp(monkeypatch):
    app, conn = _app(monkeypatch, "progressive")
    conn.send_command.return_value = {"status": "success", "data": {}, "readback": {"mass_kg": 5.0}}

    async def run():
        async with create_connected_server_and_client_session(app) as client:

            async def call(name, args, error=False):
                tool = next(t for t in (await client.list_tools()).tools if t.name == name)
                result = await client.call_tool(name, args)
                assert result.isError == error, result
                data = result.structuredContent
                Draft202012Validator(tool.outputSchema).validate(data)
                assert data == {**json.loads(result.content[0].text), "result": result.content[0].text}
                return data

            name = "physics_body_config"
            target = "/World/Body"
            steps = [
                {
                    "name": name,
                    "arguments": {
                        "action": "configure",
                        "prim_path": target,
                        "mass_kg": 5.0,
                        "body_type": "dynamic",
                        "collider_enabled": True,
                    },
                },
                {"name": name, "arguments": {"action": "get", "prim_path": target}},
            ]
            error = await call("preflight_plan", {"steps": [{"name": name, "arguments": {"preview": True}}]}, True)
            assert error["code"] == "PLAN_INVALID" and not error["data"]["dispatched"]
            assert (await call("preflight_plan", {"steps": steps}))["data"]["valid"]
            for step in steps:
                action = step["arguments"]["action"]
                view = (await call("discover_tools", {"name": name, "selectors": {"action": action}}))["data"]
                tool = next(t for t in (await client.list_tools()).tools if t.name == name)
                assert view["annotations"] == tool.annotations.model_dump(exclude_none=True)
                assert view["annotations"]["readOnlyHint"] == (action == "get")
                assert view["outputSchema"] == tool.outputSchema
                assert (await call(name, step["arguments"]))["readback"] == {"mass_kg": 5.0}
            assert name not in {t.name for t in (await client.list_tools()).tools}

    asyncio.run(run())
    assert conn.send_command.call_count == 2
