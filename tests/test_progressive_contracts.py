"""Operation contracts must agree with preflight even without a running extension."""

import asyncio
import json
from unittest.mock import Mock

import pytest
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session as connect

from isaac_mcp.disclosure.catalog import PRIMARY
from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.disclosure.plan import check_plan
from isaac_mcp.disclosure.schemas import JOB_TOOLS, project, variants
from isaac_mcp.output_contract import output_schema
from isaac_mcp.tools import register_all_tools


@pytest.fixture(scope="module")
def catalog():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("ISAAC_MCP_TOOL_PROFILE", "consolidated")
        env.setenv("ISAAC_MCP_OUTPUT_SCHEMA", "on_demand")
        server = FastMCP("definitions")
        conn = Mock(port=8766)
        register_all_tools(server, lambda: conn)
        tools = {t.name: t for t in asyncio.run(server.list_tools())}
        assert tools.keys() == PRIMARY.keys()
        yield tools
        conn.send_command.assert_not_called()


def view(catalog, name, **selectors):
    return project(catalog[name], selectors, catalog=catalog)


@pytest.mark.parametrize(
    "name,selectors,args",
    [
        ("create_object", {}, {"size": 1.0, "scale": [1, 1, 1]}),
        ("physics_body_config", {"action": "configure"}, {"prim_path": "/World/A", "mass_kg": 1, "density_kg_m3": 2}),
        (
            "physics_body_config",
            {"action": "configure"},
            {"prim_path": "/World/A", "body_type": "static", "mass_kg": 1},
        ),
        (
            "physics_body_config",
            {"action": "configure"},
            {"prim_path": "/World/A", "collider_enabled": False, "approximation": "convex_hull"},
        ),
        ("transform_object", {}, {"prim_path": "/World/A"}),
        ("set_physics_params", {}, {}),
        ("generate_3d", {}, {}),
        ("light_config", {"action": "modify"}, {"prim_path": "/World/A"}),
        ("set_human_behavior", {}, {"human_path": "/World/A"}),
        ("set_joint_drive_config", {}, {"prim_path": "/World/A"}),
        (
            "set_joint_command",
            {"mode": "effort"},
            {"prim_path": "/World/A", "joint_indices": [0], "joint_names": ["A"], "values": [1]},
        ),
        (
            "physics_joint",
            {"action": "create", "joint_type": "fixed"},
            {"joint_path": "/World/J", "body1": "/World/A", "local_rotation1": [0, 0, 0, 0]},
        ),
        (
            "physics_joint",
            {"action": "create", "joint_type": "prismatic"},
            {"joint_path": "/World/J", "body1": "/World/A", "lower_limit": 0},
        ),
        ("edit_action_graph", {}, {"graph_path": "/World/G"}),
        ("create_action_graph", {}, {"inline_script": "pass", "script_file": "a.py"}),
        ("script_node_source", {"action": "configure"}, {"graph_path": "/World/G", "node_path": "/World/G/N"}),
        (
            "script_node_source",
            {"action": "reload"},
            {"graph_path": "/World/G", "node_path": "/World/G/N", "inline_script": "pass"},
        ),
        ("job_control", {"action": "cancel"}, {"job_id": "sdg-experiment"}),
        ("apply_stage_batch", {}, {"operations": [{"operation": "set_variant", "prim_path": "/World/A"}]}),
        (
            "apply_stage_batch",
            {},
            {
                "operations": [
                    {
                        "operation": "set_semantics",
                        "taxonomy": "class",
                        "labels": ["a"],
                        "prim_path": "/World/A",
                        "preview": True,
                    }
                ]
            },
        ),
        ("capture_camera_output", {}, {"return_mode": "image"}),
    ],
)
def test_invalid_input_rejected_in_listing_and_plan(catalog, name, selectors, args):
    args = {**selectors, **args}
    assert not Draft202012Validator(view(catalog, name, **selectors).inputSchema).is_valid(args)
    _, errors = check_plan(catalog, [{"name": name, "arguments": args}])
    assert errors and errors[0]["step"] == 1


@pytest.mark.parametrize("command", JOB_TOOLS)
def test_background_params_come_from_the_actual_tool(catalog, command):
    original = catalog[JOB_TOOLS[command]].model_dump()
    schema = view(catalog, "start_job", command_type=command).inputSchema
    child = schema["properties"]["params"]
    assert child["additionalProperties"] is False
    assert not {"preview", "command_id", "idempotency_key"} & child["properties"].keys()
    valid = Draft202012Validator(schema).is_valid
    args = {"command_type": command}
    assert valid(args) == command.startswith("sensors.")
    assert not valid({**args, "params": {"preview": True}})
    if command.startswith("assets."):
        assert not valid({**args, "params": {}})
        assert valid({**args, "params": {child["required"][0]: "sample"}})
    else:
        assert not valid({**args, "params": {"return_mode": "image"}})
        assert valid({**args, "params": {"return_mode": "metadata"}})
    assert catalog[JOB_TOOLS[command]].model_dump() == original


def test_selected_guidance_survives_filtering(catalog):
    assert "each update" in view(catalog, "set_joint_command", mode="effort").description
    assert "floor=True" not in view(catalog, "clear_scene").description
    assert "keep_environment" in view(catalog, "clear_scene").description
    assert "collider_enabled" in view(catalog, "physics_body_config", action="configure").description
    for sel in variants(catalog["capture_camera_output"]):
        t = view(catalog, "capture_camera_output", **sel)
        if sel.get("output_type", "rgb") != "rgb":
            assert "image" not in t.inputSchema["properties"]["return_mode"]["enum"]
            assert "ImageContent" not in t.description
        if sel.get("return_mode") == "image":
            assert "output_type=rgb" in t.description
    for sel in variants(catalog["get_lidar_point_cloud"]):
        assert "LIDAR_FRAME_NOT_READY" in view(catalog, "get_lidar_point_cloud", **sel).description


def test_output_locations_and_optional_failure_fields(catalog):
    message_only = set()
    for name in catalog.keys() | CONTROLS.keys():
        props = output_schema(name)["properties"]
        if not (props["data"]["properties"].keys() - {"command"}):
            message_only.add(name)
            assert props["message"]["description"]
        if name in catalog:
            Draft202012Validator(props["data"]).validate({"command": {}})
    assert message_only == {"create_physics_scene", "clone_object", "control_timeline", "transform_object"}
    assert "available" in output_schema("set_variant_selection")["properties"]["readback"]["properties"]
    assert "state" in output_schema("start_job")["properties"]["readback"]["properties"]
    assert "physics_dt" in output_schema("get_simulation_state")["properties"]["data"]["properties"]
    assert (
        "shape"
        in output_schema("capture_camera_output")["properties"]["data"]["properties"]["camera_output"]["properties"]
    )


def test_unbounded_robot_limits_are_valid_json_on_both_transports(monkeypatch):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", "progressive")
    app = FastMCP("limits")
    conn = Mock(port=8766)
    conn.send_command.return_value = {
        "status": "success",
        "joint_names": ["J"],
        "num_dof": 1,
        "joint_limits": [{"name": "J", "lower": float("-inf"), "upper": float("inf"), "units": "rad"}],
    }
    register_all_tools(app, lambda: conn)

    async def run():
        async with connect(app._mcp_server) as client:
            await client.call_tool("load_tools", {"groups": ["robot"]})
            r = await client.call_tool("get_robot_info", {"prim_path": "/World/R"})
            assert not r.isError
            data = json.loads(r.content[0].text, parse_constant=pytest.fail)["data"]
            assert data == r.structuredContent["data"]
            assert data["joint_limits"][0]["lower"] == "-Infinity"
            assert data["joint_limits"][0]["upper"] == "Infinity"
            Draft202012Validator(output_schema("get_robot_info")).validate(r.structuredContent)

    asyncio.run(run())


def plan_examples():
    graph = {
        "name": "edit_action_graph",
        "arguments": {"graph_path": "/World/G", "values": [{"attr": "N.inputs:enabled", "value": False}]},
    }
    move = {
        "name": "control_mobile_base_velocity",
        "arguments": {
            "action": "set",
            "prim_path": "/World/R",
            "profile": "nvidia_jetbot_differential",
            "forward_mps": 0.0,
            "yaw_radps": 0.4,
        },
    }
    for valid, args in [
        (False, {"behavior": "patrol"}),
        (False, {"behavior": "patrol", "patrol_points": []}),
        (False, {"behavior": " PaTrol ", "patrol_points": [[0, 0]]}),
        (True, {"behavior": "patrol", "patrol_points": [[0, 0, 0], [1, 2, 3]]}),
        (True, {"behavior": "manual"}),
    ]:
        yield valid, [{"name": "spawn_human", "arguments": args}]
    for valid, args in [
        (False, {"connections": []}),
        (False, {"values": [{}]}),
        (False, {"values": [{"attr": "a"}]}),
        (False, {"connections": [["a"]]}),
        (False, {"connections": [["a", " "]]}),
        (True, {"values": [{"attr": "N.inputs:enabled", "value": False}], "connections": []}),
        (True, {"connections": [["N.outputs:a", "M.inputs:b"]], "values": []}),
    ]:
        yield valid, [{"name": "edit_action_graph", "arguments": {"graph_path": "/World/G", **args}}]
    for action in ("play", "pause", "stop"):
        clock = {"name": "control_timeline", "arguments": {"action": action}}
        yield action == "stop", [clock, graph]
        yield action == "play", [clock, move]
        yield True, [clock, {"name": move["name"], "arguments": {**move["arguments"], "yaw_radps": 0.0}}]


@pytest.mark.parametrize("valid,steps", list(plan_examples()))
def test_nested_edits_and_known_timeline(catalog, valid, steps):
    _, errors = check_plan(catalog, steps)
    assert (not errors) == valid, errors
    if len(steps) == 1:
        step = steps[0]
        schema = view(catalog, step["name"]).inputSchema
        assert Draft202012Validator(schema).is_valid(step["arguments"]) == valid
    else:
        assert all(error["step"] == 2 for error in errors)


def test_physics_defaults_are_valid_json_on_both_transports(monkeypatch):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", "progressive")
    monkeypatch.setenv("ISAAC_MCP_OUTPUT_SCHEMA", "on_demand")
    app = FastMCP("physics")
    conn = Mock(port=8766)
    conn.send_command.return_value = {
        "status": "success",
        "data": {"gravity": [0.0, 0.0, float("nan")]},
        "warnings": ["existing"],
    }
    register_all_tools(app, lambda: conn)

    async def run():
        async with connect(app._mcp_server) as client:
            name = "get_physics_params"
            await client.call_tool("load_tools", {"tools": [{"name": name}], "output_schemas": [name]})
            result = await client.call_tool(name, {})
            assert not result.isError
            payload = json.loads(result.content[0].text, parse_constant=pytest.fail)
            assert payload["data"]["gravity"] == [0.0, 0.0, None]
            assert payload["warnings"][0] == "existing"
            assert "null" in payload["warnings"][-1]
            assert result.structuredContent == {**payload, "result": result.content[0].text}
            Draft202012Validator(output_schema(name)).validate(result.structuredContent)

    asyncio.run(run())
