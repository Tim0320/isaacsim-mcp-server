# MIT License
#
# Copyright (c) 2023-2025 omni-mcp
# Copyright (c) 2026 whats2000
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Isaac Sim MCP Server — entry point.

Registers all tools from tools/ submodules and starts the FastMCP server.
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from isaac_mcp.connection import get_isaac_connection, reset_isaac_connection
from isaac_mcp.tool_profiles import resolve_tool_profile
from isaac_mcp.tools import register_all_tools

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("IsaacMCPServer")


@asynccontextmanager
async def server_lifespan(server: FastMCP) -> AsyncIterator[Dict[str, Any]]:
    """Manage server startup and shutdown lifecycle."""
    try:
        logger.info("IsaacMCP server starting up")
        if resolve_tool_profile() == "progressive":
            # Local discovery and static preflight do not require a Kit connection.
            yield {}
            return
        try:
            get_isaac_connection()
            logger.info("Successfully connected to Isaac on startup")
        except Exception as e:
            logger.warning(f"Could not connect to Isaac on startup: {e}")
        yield {}
    finally:
        reset_isaac_connection()
        logger.info("IsaacMCP server shut down")


_CALL_INSTRUCTIONS = (
    "Use command_id to correlate logs. idempotency_key works only where supported. "
    "On error inspect recovery. Verify state before retrying. Never auto-replay writes.\n"
    "Read output schemas at isaacsim://tools/{name}/output-schema.\n"
)
_INSTRUCTIONS = (
    _CALL_INSTRUCTIONS
    + """\
Control the live Isaac Sim editor between frames. Prefer named tools.
Use get_capabilities(detail="summary") for connection checks, full for support
and limitations. Inspect stage and timeline before writes. Verify target paths,
units and sizes. Only send fields for the chosen action. Use JSON booleans.
Only tools declaring preview support it. Preview before applying a change.
A write without preview support can apply immediately.

Read structuredContent.status, code and readback. A partial result requires inspection.
After timeout or disconnect, verify state before retrying. Camera image mode
adds native image content. Prefer metadata or artifact handles for large data.

Debugging is step-only on a frozen timeline. Never play during stepping.
Inspect joints, physics and get_isaac_logs for [PRINT] output. Stop resets to
spawn state. Use playback for ScriptNode graphs. Stop any competing graph
before calling execute_script, which can silently disturb active controllers.
Use trusted scripts only. ScriptNode needs setup(db), compute(db), a timeline
stop reset, and physics warm-up before articulation writes. Inspect live state
after playback starts because objects created before play can become stale.
"""
)

_CONSOLIDATED_INSTRUCTIONS = """
Use the listed canonical tools. Choose action for operations, mode for joint
commands, publisher_type for ROS 2, and output_type for camera channels.
"""
_LOCAL_HTTP_HOSTS = (
    "localhost",
    "localhost:*",
    "127.0.0.1",
    "127.0.0.1:*",
    "[::1]",
    "[::1]:*",
)
_LOCAL_HTTP_ORIGINS = (
    "http://localhost:*",
    "http://127.0.0.1:*",
    "http://[::1]:*",
)


def _transport_security_settings() -> TransportSecuritySettings:
    """Build FastMCP DNS-rebinding protection settings from exact host values."""
    allowed_hosts = list(_LOCAL_HTTP_HOSTS)
    configured_hosts = os.getenv("MCP_ALLOWED_HOSTS", "")

    for value in configured_hosts.split(","):
        host = value.strip()
        if not host:
            continue
        if "*" in host or host.startswith(".") or "://" in host or "/" in host:
            raise ValueError(
                "MCP_ALLOWED_HOSTS must contain comma-separated exact host values without schemes, paths, or wildcards"
            )

        allowed_hosts.append(host)
        if ":" not in host or (host.startswith("[") and host.endswith("]")):
            allowed_hosts.append(f"{host}:*")

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(dict.fromkeys(allowed_hosts)),
        allowed_origins=list(_LOCAL_HTTP_ORIGINS),
    )


def _create_mcp() -> FastMCP:
    """Create the MCP server with Streamable HTTP settings from the environment."""
    profile = resolve_tool_profile()
    instructions = _INSTRUCTIONS
    if profile == "consolidated":
        instructions += _CONSOLIDATED_INSTRUCTIONS
    elif profile == "progressive":
        instructions = (
            _CALL_INSTRUCTIONS
            + """Use discover_tools(query=keywords) for group, prepare and example. Adapt sample values to the authorized task.
Inspect by name and selectors only when more details are needed.
load_tools replaces the session selection. Refresh tools/list after changes.
Before any write, preview, capture or background operation, submit the whole ordered
list of {name, arguments} steps to preflight_plan. It validates locally and runs nothing.
Confirm authorization, target, support and timeline separately. Call each original named
tool with identical arguments in order. Refresh tools/list for the next step.
Check structuredContent.status, code and readback. Stop on failure or partial results. No global rollback.
Use get_capabilities(detail="summary") for connectivity, full for support and limits.
Only send preview where declared. Never turn rejected previews into writes.
"""
        )
    return FastMCP(
        "IsaacSimMCP",
        instructions=instructions,
        lifespan=server_lifespan,
        host=os.getenv("ISAAC_MCP_HTTP_HOST", "127.0.0.1"),
        port=int(os.getenv("ISAAC_MCP_HTTP_PORT", "8000")),
        streamable_http_path="/mcp",
        transport_security=_transport_security_settings(),
    )


mcp = _create_mcp()

register_all_tools(mcp, get_isaac_connection)


def main():
    transport = os.getenv("ISAAC_MCP_TRANSPORT", "stdio").strip().lower()
    profile = resolve_tool_profile()

    if transport == "stdio":
        logger.info("Starting MCP using stdio transport with %s tool profile", profile)
        mcp.run()
    elif transport in {"http", "streamable-http"}:
        logger.info(
            "Starting MCP using Streamable HTTP at http://%s:%s%s with %s tool profile",
            mcp.settings.host,
            mcp.settings.port,
            mcp.settings.streamable_http_path,
            profile,
        )
        mcp.run(transport="streamable-http")
    else:
        raise ValueError(
            f"Unsupported ISAAC_MCP_TRANSPORT: {transport!r}; expected 'stdio', 'http', or 'streamable-http'"
        )


if __name__ == "__main__":
    main()
