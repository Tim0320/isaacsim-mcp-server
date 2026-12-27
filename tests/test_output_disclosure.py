"""MCP schema reads, projections and session-local output selection."""

import asyncio
import json
from unittest.mock import Mock

import pytest
from jsonschema import Draft202012Validator
from mcp.server.fastmcp import FastMCP
from mcp.shared.exceptions import McpError
from mcp.shared.memory import create_connected_server_and_client_session as connect
from mcp.types import CallToolResult
from pydantic import AnyUrl, ValidationError

from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.output_contract import output_schema
from isaac_mcp.tools import register_all_tools

BODY = "physics_body_config"
GET = {"name": BODY, "selectors": {"action": "get"}}


def build(monkeypatch, profile="progressive", mode=None):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", profile)
    if mode is None:
        monkeypatch.delenv("ISAAC_MCP_OUTPUT_SCHEMA", raising=False)
    else:
        monkeypatch.setenv("ISAAC_MCP_OUTPUT_SCHEMA", mode)
    app = FastMCP("test")
    conn = Mock(port=8766)
    conn.send_command.return_value = {"status": "success", "data": {"mass_kg": 5.0}}
    register_all_tools(app, lambda: conn)
    return app, conn


async def read(client, name):
    reply = await client.read_resource(AnyUrl(f"isaacsim://tools/{name}/output-schema"))
    (item,) = reply.contents
    assert item.mimeType == "application/schema+json"
    return json.loads(item.text)


async def listing(client):
    return {t.name: t for t in (await client.list_tools()).tools}


async def control(client, name, /, error=False, **args):
    result = await client.call_tool(name, args)
    assert result.isError == error
    assert result.structuredContent == {**json.loads(result.content[0].text), "result": result.content[0].text}
    Draft202012Validator(await read(client, name)).validate(result.structuredContent)
    assert result.structuredContent["data"]["dispatched"] is False
    if error:
        assert result.structuredContent["code"] == "INVALID_ARGUMENT"
        assert result.structuredContent["recovery"]["retryable"] is False
    return result.structuredContent["data"]


@pytest.mark.parametrize("profile", ["legacy", "consolidated", "full", "progressive"])
def test_resource_matches_all_inline_contracts(monkeypatch, profile):
    app, conn = build(monkeypatch, profile)
    inline, _ = build(monkeypatch, profile, "inline")

    async def run():
        async with connect(app) as client, connect(inline) as old:
            templates = (await client.list_resource_templates()).resourceTemplates
            assert "isaacsim://tools/{name}/output-schema" in {t.uriTemplate for t in templates}
            actual, reference = await listing(client), await listing(old)
            assert actual.keys() == reference.keys()
            for name, tool in actual.items():
                assert "outputSchema" not in tool.model_dump(exclude_none=True)
                assert tool.annotations and tool.annotations == reference[name].annotations
                assert tool.inputSchema == reference[name].inputSchema
                assert await read(client, name) == reference[name].outputSchema == output_schema(name)
            denied = {
                "legacy": BODY,
                "consolidated": "get_physics_body",
                "progressive": "get_physics_body",
                "full": "preflight_plan",
            }
            for name in ("no_such_tool", denied[profile]):
                with pytest.raises(McpError):
                    await read(client, name)

    asyncio.run(run())
    conn.send_command.assert_not_called()


def test_session_pins_are_local_and_replace_only_on_valid_selection(monkeypatch):
    app, conn = build(monkeypatch)

    async def run():
        async with connect(app) as one, connect(app) as two:
            initial = await listing(two)
            await control(one, "load_tools", tools=[GET], output_schemas=[BODY, "get_scene_info", "discover_tools"])
            pinned = await listing(one)
            assert {n for n, t in pinned.items() if t.outputSchema} == {BODY, "get_scene_info", "discover_tools"}
            assert pinned[BODY].annotations.readOnlyHint
            assert pinned[BODY].outputSchema == await read(one, BODY)
            assert await listing(two) == initial
            assert all(t.outputSchema is None for t in CONTROLS.values())
            for args in (
                {"output_schemas": [BODY]},
                {"output_schemas": ["unknown"]},
                {"tools": [GET], "output_schemas": [BODY, BODY]},
            ):
                await control(one, "load_tools", error=True, **args)
                assert await listing(one) == pinned
            await control(one, "load_tools", tools=[GET])
            assert all(t.outputSchema is None for t in (await listing(one)).values())
            await control(one, "load_tools")
            assert await listing(one) == initial

    asyncio.run(run())
    conn.send_command.assert_not_called()


@pytest.mark.parametrize("mode", ["on_demand", "inline"])
def test_discovery_views_do_not_dispatch_or_consume_plan(monkeypatch, mode):
    app, conn = build(monkeypatch, mode=mode)

    async def run():
        async with connect(app) as client:
            for bad in (
                {"schema": "both"},
                {"group": "physics", "schema": "output"},
                {"name": BODY, "schema": "bad"},
                {"name": "get_physics_body", "schema": "output"},
                {"name": BODY, "schema": "output", "selectors": {"action": "bad"}},
                {"name": "load_tools", "selectors": {"action": "get"}},
            ):
                await control(client, "discover_tools", error=True, **bad)
            default = await control(client, "discover_tools", **GET)
            assert ("outputSchema" in default) == (mode == "inline")
            args = {"action": "get", "prim_path": "/World/Cube"}
            await control(client, "preflight_plan", steps=[{"name": BODY, "arguments": args}])
            before = await listing(client)
            schema = await read(client, BODY)
            for request in (GET, {"name": "load_tools"}):
                inp = await control(client, "discover_tools", schema="input", **request)
                out = await control(client, "discover_tools", schema="output", **request)
                both = await control(client, "discover_tools", schema="both", **request)
                assert "outputSchema" not in inp and "annotations" in inp
                assert out == {
                    "name": request["name"],
                    "outputSchema": await read(client, request["name"]),
                    "dispatched": False,
                }
                assert both == {**inp, **out}
            conn.send_command.assert_not_called()
            assert before == await listing(client)
            reply = await client.call_tool(BODY, args)
            Draft202012Validator(schema).validate(reply.structuredContent)
            assert reply.structuredContent["data"]["mass_kg"] == 5
            assert BODY not in await listing(client)

    asyncio.run(run())
    conn.send_command.assert_called_once()


def test_mode_and_envelope_validation(monkeypatch):
    with pytest.raises(ValueError, match="ISAAC_MCP_OUTPUT_SCHEMA"):
        build(monkeypatch, mode="disabled")
    app, _ = build(monkeypatch)
    metadata = app._tool_manager.get_tool(BODY).fn_metadata
    with pytest.raises(ValidationError):
        metadata.convert_result(CallToolResult(content=[], structuredContent={"result": "incomplete"}))
    damaged = output_schema(BODY)
    damaged["properties"]["data"]["properties"]["mass_kg"]["type"].clear()
    assert output_schema(BODY)["properties"]["data"]["properties"]["mass_kg"]["type"] == ["number", "null"]
