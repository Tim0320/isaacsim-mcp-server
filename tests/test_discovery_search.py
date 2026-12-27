"""Keyword search must return usable, scoped examples without dispatching any tool."""

import asyncio
import json
from unittest.mock import Mock

import pytest
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session as connect

from isaac_mcp.disclosure.catalog import ALIASES, CORE, PRIMARY, requires_plan
from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.disclosure.examples import example_for
from isaac_mcp.disclosure.plan import check_plan
from isaac_mcp.disclosure.schemas import project, variants
from isaac_mcp.output_contract import output_schema
from isaac_mcp.tools import register_all_tools


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", "progressive")
    monkeypatch.setenv("ISAAC_MCP_OUTPUT_SCHEMA", "on_demand")
    app = FastMCP("search")
    connection = Mock(side_effect=AssertionError("Discovery tried to access Isaac Sim"))
    register_all_tools(app, connection)
    yield app
    connection.assert_not_called()


def test_search_ranking(server):
    search = server.list_tools.__self__.search
    for query, name, selector in [
        ("restart", "runtime_control", "restart"),
        ("重啟", "runtime_control", "restart"),
        ("重新啟動 Isaac Sim", "runtime_control", "restart"),
        ("  ＲＥＳＴＡＲＴ  ", "runtime_control", "restart"),
        ("restart simulation", "runtime_control", "restart"),
        ("reboot", "runtime_control", "restart"),
        ("restar", "runtime_control", "restart"),
        ("runtime", "get_runtime_status", None),
        ("讀取場景資訊", "get_scene_info", None),
        ("儲存場景", "save_stage_as", None),
        ("建立方塊", "create_object", None),
        ("delete cube", "delete_object", None),
        ("設定剛體質量", "physics_body_config", "configure"),
        ("讀取剛體", "physics_body_config", "get"),
        ("mass_kg", "physics_body_config", None),
        ("查詢物理材質", "material_definition", "get"),
        ("建立物理材質", "material_definition", "physics"),
        ("新增燈光", "light_config", "create"),
        ("暫停模擬", "control_timeline", "pause"),
        ("匯入 URDF", "import_urdf", None),
        ("打開夾爪", "control_gripper", "open"),
        ("逆運動學", "compute_ik", None),
        ("camera depth image", "capture_camera_output", "depth"),
        ("刪除相機", "delete_sensor", None),
        ("清理輸出檔案", "cleanup_artifacts", None),
        ("連接動作圖", "action_graph_connection", "connect"),
        ("發布 ROS2 相機", "create_ros2_publisher", "camera"),
        ("合成資料", "get_replicator_status", None),
        ("建立人物", "spawn_human", None),
        ("取消背景任務", "job_control", "cancel"),
        ("執行 Python 腳本", "execute_script", None),
    ]:
        data, _ = search.find(query, None, 3)
        match = data["matches"][0]
        assert match["name"] == name, (query, match)
        if selector:
            assert selector in match["selectors"].values(), (query, match)
    data, _ = search.find("runtime", None, 3)
    assert [m["name"] for m in data["matches"]] == ["get_runtime_status", "runtime_control"]


def test_all_names_aliases_and_projected_examples(server):
    router = server.list_tools.__self__
    for query in [*PRIMARY, *ALIASES]:
        data, _ = router.search.find(query, None, 3)
        (match,) = data["matches"]
        name = ALIASES.get(query, query)
        assert match["name"] == name and match["group"] == PRIMARY[name]
        assert not check_plan(router.catalog, [match["example"]])[1], query
    for name, tool in router.catalog.items():
        for selection in variants(tool):
            m = example_for(router.catalog, name, selection, frozenset())
            call = m["example"]
            assert call["name"] == name
            assert selection.items() <= call["arguments"].items()
            assert not check_plan(router.catalog, [call])[1], call
            if requires_plan(name, call["arguments"]):
                assert m["prepare"] == {"name": "preflight_plan", "arguments": {"steps": [call]}}
            elif name in CORE:
                assert "prepare" not in m
            else:
                assert m["prepare"]["name"] == "load_tools"
                (target,) = m["prepare"]["arguments"]["tools"]
                assert target["name"] == name
                project(tool, target["selectors"], catalog=router.catalog)


def test_search_mcp_steps_and_state(server):
    schema = Draft202012Validator(output_schema("discover_tools"))

    async def run():
        async with connect(server._mcp_server) as client:

            async def search(error=False, **args):
                result = await client.call_tool("discover_tools", args)
                assert result.isError == error
                body = result.structuredContent
                schema.validate(body)
                assert body == {**json.loads(result.content[0].text), "result": result.content[0].text}
                assert body["data"]["dispatched"] is False
                return body["data"]

            initial = (await client.list_tools()).tools
            assert {t.name for t in initial} == set(CORE) | set(CONTROLS)
            for bad in [
                {"query": ""},
                {"query": "   "},
                {"query": "x" * 129},
                {"query": 3},
                {"query": "restart", "limit": 0},
                {"query": "restart", "limit": 11},
                {"query": "restart", "limit": True},
                {"query": "restart", "group": "unknown"},
                {"limit": 1},
                {"query": "restart", "selectors": {}},
                {"query": "restart", "schema": "output"},
                {"query": "restart", "name": "runtime_control"},
                {"name": "restart"},
                {"name": "open_gripper"},
            ]:
                await search(error=True, **bad)
            assert (await search(query="notarealtool"))["matches"] == []
            assert (await search(query="restart", group="physics"))["total"] == 0
            limited = await search(query="camera", limit=1)
            assert len(limited["matches"]) == 1 < limited["total"]
            (m,) = (await search(query="重啟", group="diagnostics"))["matches"]
            assert m["example"] == {
                "name": "runtime_control",
                "arguments": {"action": "restart", "save": True, "save_path": None},
            }
            assert m["group"] == "diagnostics"
            assert (await client.list_tools()).tools == initial
            prepared = await client.call_tool(**m["prepare"])
            assert prepared.structuredContent["data"]["valid"]
            planned = (await client.list_tools()).tools
            assert len(planned) == len(initial) + 1
            other = (await search(query="讀取剛體"))["matches"][0]
            assert other["prepare"]["name"] == "load_tools"
            assert (await client.list_tools()).tools == planned
            assert (await client.call_tool(**other["prepare"])).structuredContent["data"]["loaded"] == [
                "physics_body_config"
            ]
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert tools["physics_body_config"].inputSchema["properties"]["action"]["enum"] == ["get"]
            assert "runtime_control" not in tools

    asyncio.run(run())
