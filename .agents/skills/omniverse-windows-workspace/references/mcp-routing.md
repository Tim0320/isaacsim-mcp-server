# MCP routing

Select the route from the requested outcome.

| Route | Endpoint/process | Use for | Do not use as evidence for |
| --- | --- | --- | --- |
| NVIDIA documentation | configured streamable HTTP MCP services | `omni.ui`, Kit, OpenUSD, Isaac Sim APIs and examples | live stage changes |
| Isaac Sim live | this repository's stdio MCP plus extension TCP socket | create, query, edit, simulate, and delete stage objects | documentation service health |

The stdio MCP server communicates with the Isaac Sim extension over TCP. `ISAAC_MCP_PORT` selects the socket and defaults to `8766`.

## Live MCP client baseline

Use the repository virtual environment so the client can launch the server without activating a shell:

```json
{
  "mcpServers": {
    "isaac-sim-live": {
      "command": "<repository>\\.venv\\Scripts\\python.exe",
      "args": ["-m", "isaac_mcp.server"],
      "env": {
        "ISAAC_MCP_PORT": "8766",
        "ISAAC_MCP_TOOL_PROFILE": "progressive"
      }
    }
  }
}
```

Store machine-specific absolute paths in the MCP client's local configuration, never in this portable skill.

For clients supporting dynamic lists, choose `progressive`. On the tested Codex build enable `mcp_tool_list_changed` under `[features]`. For fixed catalogs use `consolidated`. Omitting the variable preserves `legacy`. Reserve `full` for migration. Reconnect after profile changes. See [tool profiles](../../../../docs/reference/TOOL_PROFILES.md).

### Progressive session

Read `structuredContent` directly. Output schemas are optional in tool listings. If validation is needed, read `isaacsim://tools/{name}/output-schema` or call `discover_tools` with a name and `schema="output"`. Both keep a valid plan in place. Before preflight, `load_tools.output_schemas` can attach schemas for selected names. Clients requiring every schema inline can set `ISAAC_MCP_OUTPUT_SCHEMA=inline` and reconnect.

1. Inspect `get_capabilities(detail="summary")` and `tools/list`. Check `detail="full"` before relying on backend-specific behavior. If the Extension is unavailable, use `get_runtime_status`.
2. Start with `discover_tools`, then select a group or a canonical name with selectors. Use `load_tools` for a specific read. Use `sensors` for Camera and LiDAR, `materials` for materials and `humans` for people.
3. Inspect the target and timeline. Submit the full sequence of known `{name, arguments}` steps to `preflight_plan` before a guarded call, including capture and preview. Check `data.valid`. Preflight runs nothing and confers no authorization.
4. Call the next named tool with exactly the checked arguments. Refresh `tools/list` after each notification, including changes to an existing name. Do not call `load_tools` during a plan. It cancels pending steps.
5. Stop on errors, partial completion or a lost connection. Check state before planning the remaining work. See [session semantics](../../../../docs/reference/PROGRESSIVE_DISCLOSURE.md) and the [operation table](../../../../docs/reference/DISCLOSURE_INVENTORY.md).

Send only fields for the selected action. Use JSON booleans. Send `preview` only when that action supports it. Never retry a rejected preview as an immediate write without authorization. For a body edit, read the target, verify a stopped timeline, submit only the requested settings, then compare readback with the prior body and collider state. See the [call contract](../../../../docs/reference/CALL_CONTRACT.md).

## Documentation MCP rule

Documentation MCP endpoints are optional and deployment-specific. Discover their configured URLs from the current workspace or client instead of assuming fixed ports. If a local `kit-usd-agents` stack uses ports `9901` through `9904`, keep its Isaac documentation service distinct from `isaac-sim-live`.

Check streamable HTTP MCP health with a JSON-RPC `initialize` request to `/mcp` and an `Accept` header containing both `application/json` and `text/event-stream`. A plain `GET /health` is not equivalent.

## Live-control fallback

If `isaac-sim-live` tools are absent:

1. Inspect the current client's MCP configuration without exposing secrets.
2. Confirm the configured Python executable and `-m isaac_mcp.server` command exist.
3. Restart or open a new client task after adding MCP configuration because tool discovery usually occurs at task startup.
4. Confirm the Isaac Sim extension socket is listening before scene operations.
5. Do not substitute documentation tools for live control.
