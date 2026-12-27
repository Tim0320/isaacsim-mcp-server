# Operations and evidence

## Find the right group

Use these intent hints only when the tool is unknown. Refresh the group list on version differences. Load a named view where possible.

| Need | Group IDs |
|---|---|
| Scene, composition, geometry, imports | `core`, `stage`, `geometry`, `assets` |
| Bodies, materials, lights, time | `physics`, `materials`, `lighting`, `timeline` |
| Articulations, paths, people | `robot`, `motion`, `humans` |
| Camera, LiDAR, outputs, datasets | `sensors`, `artifacts`, `sdg` |
| OmniGraph, integration, work tracking | `graphs`, `ros2`, `jobs` |
| Logs, governed code | `diagnostics`, `scripts` |

## Robot and motion

A readiness check stops before timeline control or movement. Inspect `get_robot_info` and `get_joint_state` for the intended articulation. Match the joint order, axes, limits, units, controller and timeline to the approved trajectory. For `set_joint_command` select `mode` and send the actual values for the verified joints. Do not mix joint names and indices. Verify observed motion against the approved limits. An accepted command or a planned trajectory alone cannot establish movement or task success.

## ScriptNode replay

**Symptom.** An `OnPlaybackTick` → `ScriptNode` controller works once after opening the USD. After Stop → Play the scene resets but the arm stays idle, or Kit reports `AttributeError: 'NoneType' object has no attribute 'tolist'` in `record_frame`. Check the failing expression and the timeline events. In the FR3 case the completion flag survived Stop and the recorder accessed a stale articulation before checking for reset. A missing joint sample alone does not establish the cause.

**Controller lifecycle**

1. Distinguish Pause → Play (resume the current phase) from Stop → Play (begin a new run). A completed, paused controller may simply resume its completed state. Document how a new run starts. The FR3 demo holds the result for two seconds and stops automatically. Keep that behavior optional for other tasks.
2. Subscribe once per instance to timeline STOP and release the subscription in cleanup. Invalidate readiness and discard the old articulation and motion policy on Stop. Do not rely on ScriptNode setup or cleanup running on every Play. Check for a backward time jump before the completion guard, recording, or any tensor access. If a seek did not reset the physical scene, halt and verify the start state before issuing motion.
3. On the first valid physics tick of a new run, verify the robot and object start state. Bind a fresh articulation, rebuild RMPflow or the applicable controller, and recompute targets from current geometry. Reset the phase, timers, completion flag, failure state and recording ID. Keep fault handling separate from normal completion.
4. Check each joint snapshot for missing data, expected DOF count and order, and finite values before slicing, calling `.tolist()`, or applying targets. On invalid data halt motion and report the Prim, run ID, phase and time. Never substitute zeros or reuse the previous run's sample. Keep recordings separate by run ID.
5. Confirm which source the graph executes. In inline mode update and verify the embedded source in the saved USD. Editing a neighboring Python file alone has no effect. In file mode verify the resolved path and loaded revision.

Use the [same-stage replay check](verification.md#same-stage-replay) before claiming repeatable playback.

## Camera and LiDAR

Check the sensor Prim, viewpoint and timeline. In progressive mode, preflight capture even when the goal is observation. A capture can allocate resources or warm a sensor. Never start playback solely because a frame is unavailable. Use an approved camera or an authorized scratch camera.

```json
{
  "name": "preflight_plan",
  "arguments": {
    "steps": [
      {"name":"capture_camera_output","arguments":{"prim_path":"/World/Camera","output_type":"rgb","return_mode":"image"}}
    ]
  }
}
```

After the authorized capture, inspect the native `ImageContent` block and metadata. Confirm the subject is visible, the view is meaningful and the image matches the named sensor. For motion compare distinct simulation times with matching state or transforms. A repeated static frame is insufficient. For LiDAR check the selected return mode and validity of the point data. Include artifact reads in the plan where required.

## Jobs, logs and recovery

- Distinguish submission from completion. Use the returned identifier with the corresponding family, such as `job_control`, `motion_job` or `sdg_job_control` with `action="get"`. Bound polling, inspect terminal status and verify the result on the correct target. Cancellation requires separate scope.
- For `get_isaac_logs` keep `clear=false` for inspection. Correlate with command IDs. Avoid exposing tokens, credentials, raw image payloads or unrelated log lines.
- Use named operations first. Missing capabilities or policies cannot be bypassed with `execute_script`. Check the actual script policy and code scope before any authorized execution.

## Finish with evidence

Identify the Stage or asset version, actual Prim, operation, command ID and observed values with units. Separate immediate readback, persistence after an authorized reopen, and behavior under an approved test. Mark gaps explicitly. Clean up only owned scratch resources within scope and verify their absence. Do not reopen a user's Stage merely to strengthen a report.
