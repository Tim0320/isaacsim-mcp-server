# Workspace checks and verification

Use the section matching the task. An MCP-only assignment stays within its approved tools and packet. A host check, repository change or simulator test needs its own scope.

## Find the project instructions

When this skill lives at `skills/isaacsim-mcp/SKILL.md` in a confirmed IsaacSim-MCP checkout, use that checkout as the root. For an installed copy, use the approved repository or packet paths. Never infer a repository by walking up from an arbitrary installed skill.

| Task | Repository source to consult |
|---|---|
| Development, runtime or extension diagnosis | `.agents/skills/omniverse-windows-workspace/SKILL.md`. Select the relevant capability reference there. |
| Feature or defect acceptance involving execution, logs, rendering or runtime readback | Also consult `.agents/skills/isaacsim-project-verifier/SKILL.md` and its `references/verification-contract.md`. |

For Agent 1, resolve `skills.sim_operations`, `skills.sim_workspace` and `skills.sim_verifier` from verified host data through the task packet. Read only authorized resources. A standalone installation can use the checks below for normal operation. If required project evidence is unavailable, identify the gap and continue independent work.

## Establish readiness

- For documentation or offline planning, leave the live host untouched. For repository work, confirm root, remote, branch, HEAD and local changes. Preserve existing work. Back up affected files without secrets before modifying them. Run focused tests and lint for code changes.
- On the authorized Windows host, follow the workspace's `references/mcp-routing.md` and run its `scripts/check-environment.ps1` before live Stage work. Check the configured runtime, virtual environment, extension listener and target instance. For an MCP-only worker use host evidence from the packet and the named protocol checks. Do not launch a second Kit instance to diagnose a loaded extension.
- Distinguish the client's MCP transport from the extension TCP endpoint. A successful connection to a port cannot identify the scene. Check current capabilities and target identity. Use the active backend matrix for PhysX or Newton. Preserve the configured GPU selection. If support is unclear, pause only the dependent operation.

## Match evidence to the claim

1. Identify the expected change, protected state, prior values and success criteria. Destructive tests belong inside an explicitly confirmed scratch Stage and a unique owned namespace. An empty or anonymous Stage does not establish ownership.
2. Correlate the MCP response, action-specific readback and relevant server and Kit logs by `command_id` and time window. Preserve warnings and errors with their operation. Record unavailable logs as a gap. Avoid attributing unrelated old errors to the current request.
3. For visible changes, inspect a native camera image along with state. Preserve existing camera pose, resolution and lifecycle. Use a temporary camera only within approved scope. Verify motion using at least two distinct simulation times with corresponding transforms or sensor state. If pixels are unavailable, mark visual acceptance pending.
4. Remove only approved test-owned resources. Verify disappearance of temporary Prims and render products, expected timeline state, restored settings and continued service health. Report observed values, test outcomes, artifacts, remaining gaps and whether persistence or behavior was tested.

## Same-stage replay

When repeated motion is authorized, test on an isolated copy with the same controller source and initial state. Preserve dirty user layers before replacing a Stage. If preservation fails, stop before replacement.

- Open once. Run Play → Stop → Play through two complete cycles without reopening the USD, reloading the graph, or resetting the node by hand. If completion triggers automatic Stop, verify the timeline returns to the start and use Play directly. Separately check that mid-run Pause → Play resumes the same run.
- Check for two distinct initializations, fresh valid joint samples, phase progression and task completion in both runs. Compare physical readbacks at the start, during motion and after release before reset. For pick and place, verify lift, crossing, release and stable final support on the destination. Retain per-run timestamps and inspect Kit logs for ScriptNode exceptions even when graph status is clean.
- Use Play for playback-driven graphs. Where stepping requires a paused timeline, use brief `step_simulation` calls with `observe_prims` for physics observations. Do not assume paused steps fire `OnPlaybackTick`. A post-Stop sample may already show the reset pose.
- Report replay as unverified if only one run was authorized or measured. Reopening tests persistence and can hide stale state. For failure diagnosis see [ScriptNode replay](operations.md#scriptnode-replay).

## Handle failures

On timeout, disconnect, crash or uncertain delivery, stop sending writes and reconcile state first. Never infer retry permission from a retry budget. During project defect repair, track location, phase, signature, change, attempt and evidence. After three consecutive failed corrections of the same issue at the same location and phase, stop mutating that item, preserve all three attempts and report the blocker. A distinct downstream failure starts a new count. Continue independent checks.
