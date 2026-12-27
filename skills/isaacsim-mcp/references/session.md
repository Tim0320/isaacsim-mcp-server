# Session and contracts

Examples are individual `tools/call` params. Replace example paths with verified targets. If the host already selected the tool, send only the inner `arguments`. Use the same MCP session throughout.

## Identify the interface

```json
{"name":"get_capabilities","arguments":{"detail":"summary"}}
```

- `progressive` exposes core queries, local controls, selected views and the next planned operation. Fewer visible tools can be normal. A missing group member is not evidence of a missing extension.
- `consolidated` has fixed canonical names. `legacy` uses the older surface. `full` includes both for migration. For fixed profiles follow the advertised schemas and perform equivalent scope, input and safety checks without calling absent controls.
- If discovery is unavailable, check the actual profile, tool list and client refresh support. Reconnect the MCP client after a server upgrade when necessary. A reconnect discards the selection and pending plan. A running extension can serve a new client. Avoid starting duplicate servers or restarting Kit just to refresh schemas.

## Request the minimum view

If the name is unknown, try `discover_tools` with `{"query":"restart"}` or `{"query":"讀取剛體"}`. Optionally filter by `group` or set `limit` from 1 to 10 (default 3). Each match identifies its group and canonical tool. Review its example, verify authorization and replace illustrative paths, IDs, confirmations and values. If present, `prepare` shows the load or preflight request. For multiple operations, submit one ordered plan containing the adapted calls. Refresh the tool list before using the checked arguments. Search alone does not load tools or change the plan.

To browse instead, `discover_tools({})` returns groups. A group query returns members and valid selector keys. Skip these lookups for a known name.

```json
{"name":"discover_tools","arguments":{"group":"physics"}}
```

```json
{"name":"discover_tools","arguments":{"name":"physics_body_config","selectors":{"action":"get"}}}
```

Check the projected schema's required fields, enums, units and descriptions. `selectors` narrow the view. Send the selected `action`, `mode` or subtype again as a flat argument when actually calling the tool. Use JSON booleans. Never add undeclared fields such as `preview` or nest arguments under `params` unless that exact tool asks for it.

`readOnlyHint`, `destructiveHint`, `idempotentHint` and `openWorldHint` describe the view. They grant no permissions. A mixed view can be more conservative than one selected action. A read-only hint does not waive the server's plan requirement.

## Read output contracts only when needed

Replies stay structured when `outputSchema` is omitted. Use the current profile's `resources/read` URI `isaacsim://tools/physics_body_config/output-schema` for a bare schema. Parse `contents[0].text`. Substitute another registered name as needed. In progressive sessions that advertise `schema`, a tool-only client can also use this call.

```json
{"name":"discover_tools","arguments":{"name":"physics_body_config","schema":"output"}}
```

`schema` accepts `input`, `output` or `both` with a name. The output contract is per tool. Inspect the selected action for input and hints. A valid discovery or resource read preserves the current plan.

The next example selects a read and requests its schema for client-side validation. Omit `output_schemas` for normal reads. Its names must be visible after selection. `load_tools` replaces the selection and clears pending steps. An empty request resets to core and controls. Check a refreshed list even when only the schema changed.

```json
{"name":"load_tools","arguments":{"tools":[{"name":"physics_body_config","selectors":{"action":"get"}}],"output_schemas":["physics_body_config"]}}
```

```json
{"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}}
```

For a client that requires every schema inline, the server supports `ISAAC_MCP_OUTPUT_SCHEMA=inline`. The default is `on_demand`. Do not change the user's configuration for a single lookup.

## Plan and recover

- Before submitting a plan, complete unrelated queries. Preflight writes, timeline actions, previews, sensor capture, artifact operations, background starts and scripts. If unsure, preflight the exact operation. A supported preview needs its own authorization and never implies a later write.
- Use concrete `{name, arguments}` steps in order, including any intermediate reads. Require success, `data.valid=true` and `data.dispatched=false`. Check `data.next` and refresh the list. Static checks cannot guarantee runtime support or rollback.
- Call each original tool exactly once in order. Preserve explicit defaults, number representations, IDs and keys. Refresh after changes. Avoid extra calls between steps. End a segment when a later input depends on an observed result such as a job ID. Plan the remainder with the real value.
- `PLAN_INVALID` identifies one-based `data.errors[].step` values. Correct the whole rejected sequence. On `PLAN_REQUIRED`, plan before executing. On mismatch, expiry, interruption or partial results, preserve successful steps, check actual state and plan just the outstanding work. Do not assume a prior permit survives an error.
- Inspect `warnings`, `artifacts` and `recovery` when present. A timeout may follow a completed write. Never replay blindly, even with an idempotency key. If structured fields are unavailable, parse the compatibility JSON in `result` or the first text block once. Keep one representation in context.
