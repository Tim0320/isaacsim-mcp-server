"""Limits must survive every registration, action projection and preflight path."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import Mock

import pytest
from isaac_sim_mcp_extension import tool_limits as extension_limits
from isaac_sim_mcp_extension.handlers import jobs, ros2
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from isaac_mcp.client_preflight import ClientPreflightRejected, validate_tool_call
from isaac_mcp.disclosure.plan import check_plan
from isaac_mcp.disclosure.schemas import project
from isaac_mcp.tool_limits import LIMITS
from isaac_mcp.tool_profiles import CONSOLIDATED_REPLACEMENTS
from isaac_mcp.tools import register_all_tools


def _server(monkeypatch, profile):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", profile)
    server = FastMCP("constraints")
    connect = Mock(side_effect=AssertionError("Validation must not contact Isaac Sim"))
    register_all_tools(server, connect)
    return server, connect


@pytest.fixture(scope="module")
def catalog():
    with pytest.MonkeyPatch.context() as monkeypatch:
        server, _ = _server(monkeypatch, "full")
        return {t.name: t for t in asyncio.run(server.list_tools())}


def _field(tool, key, value):
    return Draft202012Validator(tool.inputSchema["properties"][key]).is_valid(value)


def test_kit_and_wire_agree_on_job_and_ros2_bounds(catalog):
    assert LIMITS == extension_limits.LIMITS
    for count in (0, 1, 50, 64, 65, True, "5", 2.5):
        allowed = jobs.list_jobs(count)["status"] == "success"
        assert _field(catalog["list_jobs"], "count", count) == allowed
    assert _field(catalog["get_isaac_logs"], "count", 100)
    assert _field(catalog["spawn_human"], "count", 25)
    assert not _field(catalog["spawn_human"], "count", 26)
    name = "create_ros2_publisher"
    for tool in [catalog[n] for n in (name, *CONSOLIDATED_REPLACEMENTS[name])]:
        for value in (-1, 0, 232, 233, None, False, "9"):
            assert _field(tool, "domain_id", value) == (ros2._validate_domain(value) is None)
        for value in (*ros2.QOS_PROFILES, "custom", ""):
            assert _field(tool, "qos_profile", value) == (ros2._validate_qos(value) is None)
    assert _field(catalog[name], "qos_profile", None)
    for kind in ("clock", "camera", "lidar", "tf", "joint_state"):
        view = project(catalog[name], {"publisher_type": kind})
        for key in ("qos_profile", "domain_id"):
            assert not _field(view, key, None)
        assert _field(view, "domain_id", 232)
        assert not _field(view, "domain_id", 233)
        assert not _field(view, "qos_profile", "custom")
        assert _field(view, "node_namespace", "")
        assert _field(view, "topic_name", "/test/clock")
        assert not _field(view, "topic_name", "/bad name")


@pytest.mark.parametrize(
    "name,key,valid,invalid",
    [
        ("list_nvidia_assets", "max_results", 250, 251),
        ("start_job", "deadline_ms", 300000, 300001),
        ("spawn_human", "seed", 4294967295, 4294967296),
        ("set_human_behavior", "speed_mps", 1.0, 0),
        ("set_human_look_at", "duration_seconds", 0, -1),
        ("bake_navmesh", "max_frames", 10000, 10001),
        ("bake_navmesh", "timeout_seconds", 240, 0.99),
        ("compute_ik", "max_iterations", 100000, 100001),
        ("plan_joint_trajectory", "timeout_ms", 120000, 120001),
        ("execute_trajectory", "timeout_ms", 1, 0),
        ("set_joint_drive_config", "damping", 0.0, -0.1),
        ("delete_sensor", "post_delete_updates", 240, 241),
        ("delete_object", "post_delete_updates", 1, 0),
        ("create_sdg_job", "frame_count", 1000, 1001),
        ("create_sdg_job", "resolution", [4096, 1], [4097, 1]),
        ("create_sdg_job", "annotations", ["rgb"], ["rgb", "rgb"]),
        ("create_sdg_job", "annotations", ["semantic_segmentation"], ["invalid"]),
        ("create_sdg_job", "seed", 0, -1),
        ("create_sdg_job", "rt_subframes", 64, 65),
        ("create_sdg_job", "delta_time", 1, 1.1),
        ("create_sdg_job", "randomizers", [], [{}] * 33),
        ("create_sdg_job", "camera_prim_path", "/World/Cam", "/Other/Cam"),
        ("create_ros2_publisher", "lidar_type", "point_cloud", "unknown"),
        ("create_ros2_publisher", "camera_type", "rgb", "unknown"),
        ("create_ros2_publisher", "frame_id", "camera", "/camera"),
    ],
)
def test_scoped_fields(catalog, name, key, valid, invalid):
    assert _field(catalog[name], key, valid)
    assert not _field(catalog[name], key, invalid)


def test_time_step_and_nested_sensor_limits(catalog):
    for dt in [0.0001, 1 / 60, 1]:
        validate_tool_call("set_physics_params", {"time_step": dt}, catalog["set_physics_params"].inputSchema)
    for dt in [0.0, 0.00009, 1.1, 0.3]:
        with pytest.raises(ClientPreflightRejected):
            validate_tool_call("set_physics_params", {"time_step": dt}, catalog["set_physics_params"].inputSchema)
    for name in ("capture_image", "capture_camera_output", "get_lidar_point_cloud"):
        with pytest.raises(ClientPreflightRejected):
            validate_tool_call(name, {"return_mode": "inline", "inline_max_bytes": 4194305}, catalog[name].inputSchema)
    step = {
        "name": "start_job",
        "arguments": {
            "command_type": "sensors.capture_image",
            "params": {"prim_path": "/World/Cam", "return_mode": "inline", "inline_max_bytes": 4194305},
        },
    }
    assert check_plan(catalog, [step])[1][0]["step"] == 1


@pytest.mark.parametrize("profile", ["legacy", "full", "consolidated", "progressive"])
def test_invalid_arguments_never_reach_the_extension(monkeypatch, profile):
    app, connect = _server(monkeypatch, profile)

    async def run():
        async with create_connected_server_and_client_session(app) as client:

            async def names():
                return {t.name for t in (await client.list_tools()).tools}

            ros_name = "create_ros2_clock_publisher" if profile == "legacy" else "create_ros2_publisher"
            args = {} if profile == "legacy" else {"publisher_type": "clock"}
            invalid = [
                {"name": "list_jobs", "arguments": {"count": 65}},
                {"name": ros_name, "arguments": {**args, "domain_id": 233}},
                {"name": ros_name, "arguments": {**args, "qos_profile": "custom"}},
            ]
            if profile == "progressive":
                initial = await names()
                step = {"name": "create_object", "arguments": {"prim_path": "/World/Test", "object_type": "Cube"}}
                plan = await client.call_tool("preflight_plan", {"steps": [step, *invalid]})
                body = json.loads(plan.content[0].text)
                assert plan.isError and body["code"] == "PLAN_INVALID"
                assert [e["step"] for e in body["data"]["errors"]] == [2, 3, 4]
                messages = [e["message"] for e in body["data"]["errors"]]
                assert "count: maximum 64" in messages[0]
                assert "domain_id: maximum 232" in messages[1]
                assert "sensor_data" in messages[2] and "custom" not in messages[2]
                assert body["data"]["dispatched"] is False
                assert await names() == initial
                await client.call_tool("load_tools", {"groups": ["jobs", "ros2"]})
            for request in invalid:
                result = await client.call_tool(**request)
                body = json.loads(result.content[0].text)
                assert result.isError and body["data"]["dispatched"] is False
            connect.assert_not_called()

    asyncio.run(run())
