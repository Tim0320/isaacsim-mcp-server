"""Keep the published quick start executable against the registered MCP server."""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path
from unittest.mock import Mock

from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from isaac_mcp.disclosure.catalog import CORE, MEMBERS
from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.tool_profiles import DEFAULT_TOOL_PROFILE
from isaac_mcp.tools import register_all_tools

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]


def examples(path, lang="json"):
    return re.findall(r"```" + lang + r"\n(.*?)\n```", (ROOT / path).read_text(encoding="utf8"), re.S)


def test_profile_configuration_and_tree_agree_with_the_server():
    template = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text(encoding="utf8").splitlines()
        if line and not line.startswith("#")
    )
    readme = tomllib.loads(examples("README.md", "toml")[0])
    codex = readme["mcp_servers"]["isaac-sim-live"]
    other = json.loads(examples("docs/getting-started/INSTALLATION_WINDOWS.md")[0])["mcpServers"]["isaac-sim-live"]
    assert other == codex
    assert readme["features"]["mcp_tool_list_changed"] is True
    assert all(template[k] == v for k, v in codex["env"].items())
    assert template["ISAAC_MCP_TOOL_PROFILE"] == "progressive"
    assert DEFAULT_TOOL_PROFILE == "legacy"
    tree = examples("README.md", "text")[0]
    assert set(re.findall(r" +([a-z0-9]+)$", tree, re.M)) == set(MEMBERS)
    assert set(re.findall(r"─ ([a-z_]+) ", tree)) == set(CORE) | set(CONTROLS)


def test_documented_read_and_cube_preflight_use_the_expected_session(monkeypatch):
    monkeypatch.setenv("ISAAC_MCP_TOOL_PROFILE", "progressive")
    app = FastMCP("docs")
    conn = Mock(port=8766)
    conn.send_command.return_value = {"status": "success", "data": {}}
    register_all_tools(app, lambda: conn)
    requests = [json.loads(block) for block in examples("README.md")]
    guide = [json.loads(block) for block in examples("docs/reference/PROGRESSIVE_DISCLOSURE.md")]
    plan = next(x for x in guide if x.get("name") == "preflight_plan")
    steps = plan["arguments"]["steps"]

    async def run():
        async with create_connected_server_and_client_session(app) as client:

            async def listing():
                return {t.name: t.inputSchema for t in (await client.list_tools()).tools}

            initial = await listing()
            assert set(initial) == set(CORE) | set(CONTROLS)
            for request in requests:
                reply = await client.call_tool(**request)
                assert not reply.isError
            selected = await listing()
            assert selected["physics_body_config"]["properties"]["action"]["enum"] == ["get"]
            assert "mass_kg" not in selected["physics_body_config"]["properties"]
            conn.send_command.assert_called_once()
            conn.reset_mock()
            await client.call_tool("load_tools", {})
            ok = await client.call_tool(**plan)
            assert not ok.isError and json.loads(ok.content[0].text)["data"]["valid"]
            assert set(await listing()) == set(initial) | {steps[0]["name"]}
            steps[2]["arguments"]["restitution"] = 2.0
            rejected = await client.call_tool(**plan)
            body = json.loads(rejected.content[0].text)
            assert rejected.isError and body["code"] == "PLAN_INVALID"
            assert body["data"]["errors"][0]["step"] == 3
            assert body["data"]["dispatched"] is False
            assert await listing() == initial
            conn.send_command.assert_not_called()

    asyncio.run(run())
