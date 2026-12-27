---
name: isaacsim-mcp
description: Inspect or operate a live Isaac Sim Stage through IsaacSim-MCP. Use for scene, USD, physics, robot, sensor and image tasks, dynamic tool discovery, plan preflight or MCP response diagnosis. Excludes Isaac Lab training and documentation-only API research.
---

# isaacsim-mcp skills

Use the registered Isaac Sim control server. NVIDIA documentation services cannot observe a Stage. Keep the assignment's limits on targets, actions, versions and evidence. An inspection request leaves the scene and timeline unchanged.

## Choose the next call

When the tool name is unknown in progressive mode, call `discover_tools` with `{"query":"restart"}` or Chinese keywords. Each `data.matches` entry gives the group, tool, selectors, optional preparation and example call. Review the example, replace sample values and confirm authorization. For a guarded sequence put the adapted calls into a single plan. Search itself never executes or loads a tool.

For an authorized application restart, load `runtime_control` from `diagnostics` and use `action="restart"` as the last plan step. Stop playback and finish managed jobs first. Require an explicit save decision. With `save=true`, omit `save_path` or set it to null to save in place or generate a new file for an unnamed stage. Use `save=false` only to discard edits. Record returned paths. Verify a changed `runtime.pid` and `stage_available` via `get_capabilities` before continuing. Never blindly retry. Saved stages are not automatically reopened.

1. For live work, inspect the current `tools/list` and call `get_capabilities(detail="summary")`. Check `data.mcp_server.tool_profile`, runtime, extension and backend. Use `detail="full"` only for capabilities or limits the summary omits. A failed live check calls for `get_runtime_status` and inspection of `data.runtime.availability_code`. A local status success alone cannot establish readiness.
2. In `progressive`, first reuse a matching visible tool. Discover a named operation before guessing fields. Use `load_tools` for selected reads. For a guarded sequence, submit the complete known steps to `preflight_plan`. This includes writes, previews and capture. Preflight runs nothing. Never load tools in the middle of a plan. Refresh the list when it changes.
3. Check the Stage, Prim, timeline and authority relevant to the request. Execute only the next approved named call with the exact checked arguments. Inspect `isError` and `structuredContent.status`, `code`, `data` and `readback` after each call. Keep `command_id` for diagnosis. Stop on partial or uncertain outcomes and reconcile state before any retry.

## Read only what applies

- [Session and contracts](references/session.md) for profiles, selectors, output schemas, plan ordering, errors and stale clients.
- [Scene and physics](references/scene-physics.md) for asset search, Stage identity, placement, body configuration and a 5 kg example.
- [ScriptNode replay](references/operations.md#scriptnode-replay) for controllers that work once, fail on a second Play, or return missing joint data after Stop.
- [Operations and evidence](references/operations.md) for finding a group, robot commands, cameras, jobs and result checks.
- [Workspace checks and verification](references/verification.md) for project development, live readiness, isolated testing and defect acceptance. Use the repository workspace and verifier skills when applicable.

For an orchestrated assignment, retain the packet's approved operation and version. Return observed facts and unresolved checks to the owner. A configuration readback alone proves neither persistence nor behavior.
