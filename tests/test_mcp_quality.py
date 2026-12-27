"""Check MCP recovery, contract regressions and agreement with extension validators."""

import asyncio
import importlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from isaac_sim_mcp_extension.handlers import jobs, ros2
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import TextContent

from isaac_mcp.disclosure.catalog import PRIMARY
from isaac_mcp.disclosure.schemas import project
from isaac_mcp.output_contract import output_schema
from isaac_mcp.recovery import add_recovery
from isaac_mcp.responses import normalize_response, parse_envelope_text
from isaac_mcp.tools import register_all_tools
from scripts.check_mcp_quality import BUDGETS, boundary_results, check_budgets, check_tool


@pytest.fixture(scope="module")
def catalog():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("ISAAC_MCP_TOOL_PROFILE", "consolidated")
        app = FastMCP("quality")
        register_all_tools(app, lambda: None)
        return {t.name: t for t in asyncio.run(app.list_tools())}


def test_schema_preflight_and_extension_agree(catalog):
    for case in boundary_results(catalog):
        key, value = case["field"], case["value"]
        if key == "count":
            accepted = jobs.list_jobs(count=value)["status"] == "success"
        elif key == "domain_id":
            accepted = ros2._validate_domain(value) is None
        else:
            assert key == "qos_profile"
            accepted = ros2._validate_qos(value) is None
        assert case["schema"] == case["preflight"] == accepted == case["expected"], case


def test_quality_gate_catches_drift_without_changing_the_catalog(catalog):
    tool = project(catalog["physics_body_config"], {"action": "configure"})
    fields = tool.inputSchema["properties"]
    fields["operation"] = {"type": "string"}
    fields["mass_kg"]["description"] = "Mass in grams"
    tool.annotations.readOnlyHint = True
    tool.annotations.destructiveHint = True
    tool.outputSchema = output_schema(tool.name)
    tool.outputSchema["properties"].pop("recovery")
    tool.description = "Returns: JSON."
    errors = []
    check_tool(tool, tool.name, errors)
    for marker in ("synonyms", "units", "missing help", "contradictory", "response contract", "repetitive"):
        assert any(marker in e for e in errors), errors
    assert "operation" not in catalog[tool.name].inputSchema["properties"]
    errors.clear()
    check_budgets(BUDGETS["startup"] + 1, {"stage": BUDGETS["group"] + 1}, {"tool": BUDGETS["view"] + 1}, errors)
    assert len(errors) == 3


@pytest.mark.parametrize(
    "code,category,tool",
    [
        ("INVALID_ARGUMENT", "input", None),
        ("PLAN_MISMATCH", "plan", "preflight_plan"),
        ("PLAN_EXPIRED", "plan", "preflight_plan"),
        ("TOOL_NOT_LOADED", "discovery", "discover_tools"),
        ("TIMELINE_NOT_STOPPED", "prerequisite", "get_simulation_state"),
        ("ROS2_PREREQUISITE_MISSING", "extension", "get_ros2_status"),
        ("RUNTIME_UNSUPPORTED", "unsupported", "get_capabilities"),
        ("ISAAC_RUNTIME_CRASHED", "runtime", "get_runtime_status"),
        ("ISAAC_CONNECTION_LOST", "delivery_unknown", "get_runtime_status"),
        ("UNKNOWN_COMMAND", "unsupported", "get_capabilities"),
        ("INVALID_RESPONSE_STATUS", "protocol", "get_capabilities"),
        ("IDEMPOTENCY_KEY_CONFLICT", "conflict", None),
        ("SCRIPT_DENIED", "permission", None),
        ("SCRIPT_EXECUTION_DISABLED", "permission", None),
        ("SOURCE_OVERWRITE_FORBIDDEN", "permission", None),
        ("HUMAN_PREREQUISITE_MISSING", "prerequisite", "get_capabilities"),
        ("REPLICATOR_RUNTIME_UNAVAILABLE", "extension", "get_replicator_status"),
        ("SDG_MANIFEST_NOT_READY", "prerequisite", None),
        ("GRAPH_DISABLED", "prerequisite", "get_action_graph_status"),
        ("BODY_ROLLBACK_FAILED", "rollback", None),
        ("COMMAND_FAILED", "execution", "get_runtime_status"),
    ],
)
def test_recovery_routes_without_replay(code, category, tool):
    body = normalize_response({"status": "error", "code": code, "data": {"secret": "private"}})
    add_recovery(body, "delete_object")
    hint = body["recovery"]
    assert body["code"] == code and hint["category"] == category and hint.get("suggested_tool") == tool
    assert hint["retryable"] is False and "private" not in str(hint)
    assert tool is None or tool in PRIMARY or tool in {"preflight_plan", "discover_tools"}
    assert normalize_response(body) == body


def test_unknown_delivery_and_rollback_override_retry_and_never_forward_instructions():
    for name, args, expected in (
        ("physics_body_config", {"action": "get"}, True),
        ("physics_body_config", {"action": "configure"}, False),
        ("get_isaac_logs", {"clear": True}, False),
        ("execute_script", {}, False),
    ):
        b = normalize_response(
            {"status": "timeout", "code": "TIMEOUT", "recovery": {"suggested_tool": "execute_script"}}
        )
        add_recovery(b, name, args)
        assert b["recovery"]["retryable"] is expected
        assert b["recovery"]["suggested_tool"] == "get_runtime_status"
        b["data"]["runtime"] = {"command_delivery": "unknown"}
        add_recovery(b, name, args)
        assert not b["recovery"]["retryable"] and b["recovery"]["category"] == "delivery_unknown"
        b["readback"] = {"rolled_back": False}
        add_recovery(b, name, args)
        assert b["recovery"]["category"] == "rollback"


def test_wire_recovery_preserves_code_and_distinguishes_missing_from_multiple(monkeypatch):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", "consolidated")
    conn = Mock(port=8766)
    app = FastMCP("failure")
    register_all_tools(app, lambda: conn)

    async def run():
        async with create_connected_server_and_client_session(app) as client:
            for paths in ("[]", "['/A', '/B']"):
                conn.send_command.return_value = {
                    "status": "error",
                    "code": "PHYSICS_PARAMS_READ_FAILED",
                    "message": "Expected exactly one existing PhysicsScene, found: " + paths,
                }
                reply = await client.call_tool("get_physics_params", {})
                text = reply.content[0].text
                b = parse_envelope_text(text)
                assert reply.isError and reply.structuredContent == {**b, "result": text}
                Draft202012Validator(output_schema("get_physics_params")).validate(reply.structuredContent)
                assert b["code"] == "PHYSICS_PARAMS_READ_FAILED"
                hint = b["recovery"]
                assert not hint["retryable"]
                if paths == "[]":
                    assert hint["reason"] == "PHYSICS_SCENE_MISSING" and hint["requires_scene_change"]
                    assert hint["suggested_tool"] == "create_physics_scene"
                else:
                    assert hint["suggested_tool"] == "get_scene_info"
                    assert hint["reason"] == "PHYSICS_SCENE_AMBIGUOUS"

    asyncio.run(run())
    assert conn.send_command.call_count == 2


def test_existing_scene_without_runtime_readback_is_not_missing():
    body = normalize_response(
        {
            "status": "error",
            "code": "PHYSICS_PARAMS_READ_FAILED",
            "message": "No runtime PhysX scene read-back is available for /World/PhysicsScene",
        }
    )
    add_recovery(body, "get_physics_params")
    assert body["recovery"]["reason"] == "PHYSICS_READBACK_UNAVAILABLE"
    assert body["recovery"]["requires_scene_change"] is False
    assert body["recovery"]["suggested_tool"] == "get_capabilities"


@pytest.mark.parametrize(
    "status,code,expected",
    [
        ("success", "OK", False),
        ("cancelled", "JOB_CANCELLED", False),
        ("cancelled", "MOTION_CANCELLED", False),
        ("cancelled", "CANCELLED", True),
        ("partial", "PARTIAL", True),
        ("unsupported", "NO_BACKEND", True),
    ],
)
def test_recovery_is_only_added_when_action_is_needed(status, code, expected):
    body = normalize_response({"status": status, "code": code, "recovery": {"retryable": True}})
    add_recovery(body, "delete_object")
    assert ("recovery" in body) is expected
    if expected:
        assert body["recovery"]["retryable"] is False


@pytest.mark.parametrize(
    "verifier",
    [
        "artifact_transport",
        "camera_outputs",
        "camera_rgb",
        "lidar_config",
        "lidar_point_cloud",
        "native_image_content",
        "robot_joint_control",
        "robot_joint_drive_config",
        "sensor_lifecycle",
    ],
)
def test_verifier_payload_supports_legacy_and_current_errors(verifier):
    module = importlib.import_module(f"scripts.verify_{verifier}_live")
    parse = module._text_envelope if verifier == "native_image_content" else module._payload

    def verify(body):
        return parse(SimpleNamespace(content=[TextContent(type="text", text=json.dumps(body))]))

    body = normalize_response({"status": "error"})
    assert verify(body) == body
    add_recovery(body)
    assert verify(body) == body
    with pytest.raises(ValueError):
        verify({**body, "status": "success"})
    with pytest.raises(ValueError):
        verify({k: v for k, v in body.items() if k != "readback"})
