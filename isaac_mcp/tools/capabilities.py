# MIT License
# Copyright (c) 2023-2025 omni-mcp
# Copyright (c) 2026 whats2000

"""Runtime capability discovery MCP tool."""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Callable, Literal

from mcp.server.fastmcp import FastMCP

from isaac_mcp import __version__
from isaac_mcp.runtime_status import IsaacRuntimeUnavailableError
from isaac_mcp.runtime_status import get_runtime_status as read_runtime_status
from isaac_mcp.tool_inventory import tool_count
from isaac_mcp.tool_profiles import CONSOLIDATED_REPLACEMENTS, VALID_TOOL_PROFILES

if TYPE_CHECKING:
    from isaac_mcp.connection import IsaacConnection


def register_tools(mcp: FastMCP, get_connection: "Callable[[], IsaacConnection]") -> None:
    @mcp.tool("get_capabilities")
    def get_capabilities(detail: Literal["full", "summary"] = "full") -> str:
        """Discover the live Isaac Sim MCP runtime and its explicit limitations.

        Returns the Isaac Sim version, selected adapter, active physics backend,
        adapter-owned PhysX/Newton matrix, extension states, sensor warm-up
        policy, feature flags, and unsupported arguments. This query is
        read-only and works while the USD stage is still starting.

        Args:
            detail: Use summary for connection checks. Full includes backend limits, flags and the command registry.
        """
        try:
            conn = get_connection()
            result = conn.send_command("system.get_capabilities")
            tool_profile = str(getattr(mcp, "tool_profile", "legacy"))
            data = result.setdefault("data", {})
            data["mcp_server"] = {
                "name": "isaacsim-mcp-server",
                "version": __version__,
                "transport": "streamable_http_to_tcp"
                if os.getenv("ISAAC_MCP_TRANSPORT", "stdio").strip().lower() in {"http", "streamable-http"}
                else "stdio_to_tcp",
                "live_control_port": conn.port,
                "tool_profile": tool_profile,
                "public_tool_count": tool_count(tool_profile),
                "available_tool_profiles": sorted(VALID_TOOL_PROFILES),
                "consolidated_replacements": CONSOLIDATED_REPLACEMENTS if tool_profile == "consolidated" else {},
            }
            if tool_profile == "progressive":
                from isaac_mcp.disclosure.server import active_count

                data["mcp_server"]["public_tool_count"] = active_count.get() or tool_count(tool_profile)
                data["mcp_server"]["catalog_tool_count"] = tool_count("consolidated")
            if detail == "summary" and result.get("status") == "success":
                # Do not truncate errors or present absent feature lists as empty.
                result["data"] = {
                    "detail": "summary",
                    "mcp_server": {k: v for k, v in data["mcp_server"].items() if k != "consolidated_replacements"},
                    "runtime": {
                        k: data.get("runtime", {}).get(k)
                        for k in ("isaac_sim_version", "adapter", "pid", "stage_available")
                        if k in data.get("runtime", {})
                    },
                    "extension": {k: data.get("extension", {}).get(k) for k in ("version", "command_count")},
                    "active_backend": data.get("backend_matrix", {}).get("active_backend"),
                    **({"command": data["command"]} if "command" in data else {}),
                }
            return json.dumps(result, sort_keys=True)
        except IsaacRuntimeUnavailableError as exc:
            return json.dumps(exc.to_response(), indent=2, sort_keys=True)
        except Exception as e:
            return json.dumps({"status": "error", "message": str(e)}, indent=2, sort_keys=True)

    @mcp.tool("get_runtime_status")
    def get_runtime_status() -> str:
        """Read supervisor, crash, restart, and protocol-health state without requiring Isaac Sim.

        This local diagnostic remains available when the extension socket is
        closed. It includes bounded, redacted evidence from the current Kit log
        and the previous crash session when available. It never starts, stops,
        or mutates Isaac Sim and never replays a failed command.
        """
        runtime = read_runtime_status()
        return json.dumps(
            {
                "status": "success",
                "code": "RUNTIME_STATUS_READ",
                "message": "Read Isaac Sim runtime supervisor status",
                "data": {"runtime": runtime},
            },
            indent=2,
            sort_keys=True,
        )
