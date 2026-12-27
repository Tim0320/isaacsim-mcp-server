"""MCP-only guidance. No recovery action dispatches or grants permission."""

from typing import Any

from .tool_semantics import annotations_for


def add_recovery(body: dict[str, Any], name: str = "", args: dict | None = None) -> None:
    """Keep downstream codes and evidence intact. Fail closed on uncertain delivery."""
    status, code = body["status"], body["code"]
    body.pop("recovery", None)  # Never forward downstream instructions as MCP policy.
    if status == "success" or (status == "cancelled" and code in {"JOB_CANCELLED", "MOTION_CANCELLED"}):
        return

    def advise(category, action, tool=None, *, retry=False, scene=None, reason=None):
        body["recovery"] = {
            "category": category,
            "reason": reason or code,
            "action": action,
            "retryable": retry,
            "requires_scene_change": scene,
            **({"suggested_tool": tool} if tool else {}),
        }

    data = body.get("data")
    data = data if isinstance(data, dict) else {}
    runtime = data.get("runtime")
    command = data.get("command")
    read = annotations_for(name, args).readOnlyHint is True and not (isinstance(command, dict) and command.get("write"))
    uncertain = (
        data.get("command_delivery") == "unknown"
        or (isinstance(runtime, dict) and runtime.get("command_delivery") == "unknown")
        or (isinstance(command, dict) and command.get("apply_state") == "unknown")
    )
    readback = body.get("readback")
    if (
        code.endswith("ROLLBACK_FAILED")
        or data.get("rollback_succeeded") is False
        or (isinstance(readback, dict) and readback.get("rolled_back") is False)
    ):
        advise(
            "rollback", "Stop automation. Inspect the affected state and rollback evidence before any further writes."
        )
    elif uncertain or code in {"ISAAC_CONNECTION_LOST", "RESPONSE_TOO_LARGE"}:
        advise(
            "delivery_unknown",
            "Check runtime health, then read back the target or job before any replay.",
            "get_runtime_status",
        )
    elif status == "partial" or status == "cancelled":
        advise("incomplete", "Inspect readback and job state. Replan only the unfinished steps.")
    elif status == "timeout" or code == "TIMEOUT" or code.endswith("_TIMEOUT"):
        advise(
            "timeout", "Check runtime health and verify the outcome before any retry.", "get_runtime_status", retry=read
        )
    elif code in {"PLAN_REQUIRED", "PLAN_INVALID", "PLAN_EXPIRED", "PLAN_MISMATCH"}:
        action = {
            "PLAN_INVALID": "Fix each data.errors step and submit the complete corrected plan.",
            "PLAN_REQUIRED": "Submit all ordered steps before calling this tool.",
            "PLAN_MISMATCH": "Verify completed steps and submit the remaining calls with exact arguments.",
            "PLAN_EXPIRED": "Read back the current state and preflight the remaining steps.",
        }[code]
        advise("plan", action, "preflight_plan", scene=False)
    elif code == "TOOL_NOT_LOADED":
        advise(
            "discovery",
            "Find the canonical name and selectors before loading or planning.",
            "discover_tools",
            scene=False,
        )
    elif code == "IDEMPOTENCY_KEY_CONFLICT":
        advise("conflict", "Check the original command and its outcome. Never change keys just to replay a write.")
    elif (
        code.endswith(("_NOT_OWNED", "_OWNERSHIP_MISMATCH", "_DENIED", "_FORBIDDEN"))
        or "POLICY" in code
        or code == "SCRIPT_EXECUTION_DISABLED"
    ):
        advise("permission", "Verify ownership and policy. Do not bypass the restriction.")
    elif code in {"ROS2_PREREQUISITE_MISSING", "ROS2_BRIDGE_DISABLED"}:
        advise(
            "extension", "Check bridge, core and node availability before publishing.", "get_ros2_status", scene=False
        )
    elif code == "REPLICATOR_RUNTIME_UNAVAILABLE":
        advise("extension", "Inspect Replicator and orchestrator readiness.", "get_replicator_status", scene=False)
    elif code in {"HUMAN_PREREQUISITE_MISSING", "GRAPH_RUNTIME_UNAVAILABLE"}:
        advise("prerequisite", "Check the required extensions and runtime support.", "get_capabilities")
    elif code == "SDG_MANIFEST_NOT_READY":
        advise(
            "prerequisite",
            "Check the SDG job status and wait for a terminal state before reading its manifest.",
            scene=False,
        )
    elif code == "GRAPH_DISABLED":
        advise(
            "prerequisite",
            "Inspect the graph's enabled state and confirm authorization before enabling it.",
            "get_action_graph_status",
        )
    elif code.endswith(("_EXTENSION_DISABLED", "_EXTENSION_UNAVAILABLE", "_EXTENSION_NOT_ENABLED")):
        advise("extension", "Check extension availability and configuration.", "get_capabilities", scene=False)
    elif status == "unsupported" or code.endswith("_UNSUPPORTED") or code == "UNKNOWN_COMMAND":
        advise(
            "unsupported",
            "Inspect backend and feature support before choosing another operation.",
            "get_capabilities",
            scene=False,
        )
    elif code == "INVALID_RESPONSE_STATUS":
        advise(
            "protocol", "Check the extension version and verify the original operation's outcome.", "get_capabilities"
        )
    elif code.startswith("INVALID_") or code.endswith("_REQUIRED") or code == "REQUEST_TOO_LARGE":
        advise("input", "Correct the fields for this operation. Keep preview safeguards intact.", scene=False)
    elif code.startswith("ISAAC_RUNTIME_"):
        advise(
            "runtime",
            "Wait for a healthy extension and verify the previous outcome.",
            "get_runtime_status",
            retry=read and code in {"ISAAC_RUNTIME_RECOVERING", "ISAAC_RUNTIME_UNAVAILABLE"},
        )
    elif code in {
        "TIMELINE_NOT_STOPPED",
        "TIMELINE_STATE_UNAVAILABLE",
        "CAMERA_FRAME_NOT_READY",
        "LIDAR_FRAME_NOT_READY",
    }:
        advise(
            "prerequisite",
            "Inspect timeline and frame readiness before proceeding.",
            "get_simulation_state",
            retry=read and code != "TIMELINE_NOT_STOPPED",
            scene=False,
        )
    elif code == "STAGE_NOT_READY":
        advise(
            "prerequisite",
            "Wait for the stage to finish loading before a bounded read.",
            "get_scene_info",
            retry=read,
            scene=False,
        )
    elif code == "PHYSICS_SCENE_MISSING" or (
        code == "PHYSICS_PARAMS_READ_FAILED"
        and body.get("message") == "Expected exactly one existing PhysicsScene, found: []"
    ):
        # Older extensions only expose this exact diagnostic. A nonempty list
        # can mean multiple scenes, where creating another scene would be wrong.
        advise(
            "prerequisite",
            "Verify the stage. Create a PhysicsScene only with permission and a validated plan.",
            "create_physics_scene",
            scene=True,
            reason="PHYSICS_SCENE_MISSING",
        )
    elif code == "PHYSICS_PARAMS_READ_FAILED" and body["message"].startswith(
        "No runtime PhysX scene read-back is available for "
    ):
        advise(
            "runtime",
            "Check backend and PhysX runtime readiness for the existing scene.",
            "get_capabilities",
            scene=False,
            reason="PHYSICS_READBACK_UNAVAILABLE",
        )
    elif code == "PHYSICS_PARAMS_READ_FAILED" and body["message"].startswith(
        "Expected exactly one existing PhysicsScene, found: ["
    ):
        advise(
            "prerequisite",
            "Inspect the stage for multiple PhysicsScenes. Do not create another one.",
            "get_scene_info",
            reason="PHYSICS_SCENE_AMBIGUOUS",
        )
    elif code == "PHYSICS_PARAMS_READ_FAILED":
        advise("execution", "Inspect the selected physics backend and runtime diagnostics.", "get_capabilities")
    elif code.endswith("_NOT_FOUND") or (code == "COMMAND_FAILED" and body["message"].startswith("Prim not found:")):
        advise("target", "Confirm the target ID or path in the active stage or job list before proceeding.")
    elif code == "INLINE_SIZE_LIMIT_EXCEEDED":
        advise("input", "Choose a bounded artifact or metadata request.", scene=False)
    else:
        advise("execution", "Inspect diagnostics and target state before another attempt.", "get_runtime_status")
