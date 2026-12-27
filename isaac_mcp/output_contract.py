"""Public MCP output contract shared by FastMCP tools and session controls."""

import json
import os
from collections.abc import Iterable
from copy import deepcopy
from functools import lru_cache
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from .disclosure.catalog import ALIASES
from .responses import SCHEMA_VERSION, STATUSES


class ToolOutput(BaseModel):
    """Envelope plus the compatibility copy of the first text block."""

    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[SCHEMA_VERSION]
    status: Literal["success", "error", "partial", "unsupported", "timeout", "cancelled"]
    code: str
    message: str
    command_id: str
    timing: dict[str, Any]
    warnings: list[Any]
    artifacts: list[Any]
    data: Any
    readback: Any
    result: str
    recovery: dict[str, Any] | None = None


# A failure or legacy extension may return a different payload. Declare stable
# fields when present on objects without making success keys mandatory on errors.
_JOINT_COMMAND = {"applied": "boolean", "prim_path": "string", "joint_names": "array", "joint_indices": "array"}
_JOB = {"job_id": "string", "state": "string"}
_SDG = {**_JOB, "preview": "boolean", "frames_requested": "integer", "frames_completed": "integer"}
_FRAME = {
    "return_mode": "string",
    "artifact_handle": ["string", "null"],
    "output_path": "string",
    "inline": "object",
}
_SCRIPT = {"policy": "object", "stdout": "string", "stderr": "string", "applied": "boolean"}

_DATA_FIELDS = {
    "get_runtime_status": {"runtime": "object"},
    "runtime_control": {
        "restart_requested": "boolean",
        "previous_pid": "integer",
        "saved": "boolean",
        "save_path": ["string", "null"],
        "save_mode": "string",
        "session_path": "string",
    },
    "query_prim": {"path": "string", "prims": "array"},
    "physics_body_config": {
        "applied": "boolean",
        "body_type": ["string", "null"],
        "mass_kg": ["number", "null"],
        "density_kg_m3": ["number", "null"],
        "collider_enabled": "boolean",
    },
    "get_capabilities": {"mcp_server": "object", "runtime": "object", "extension": "object"},
    "get_scene_info": {"prim_count": "integer", "stage_path": ["string", "null"]},
    "get_simulation_state": {
        "timeline_state": "string",
        "current_time": "number",
        "physics_dt": ["number", "null"],
        "isaacsim_version": "string",
    },
    "discover_tools": {
        "matches": "array",
        "total": "integer",
        "groups": "array",
        "tools": "array",
        "name": "string",
        "inputSchema": "object",
        "annotations": "object",
        "outputSchema": "object",
    },
    "load_tools": {"loaded": "array", "public_tool_count": "integer", "plan_cleared": "boolean"},
    "preflight_plan": {
        "valid": "boolean",
        "checked": "integer",
        "errors": "array",
        "next": "string",
        "runtime_checked": "boolean",
        "guarded_steps": "array",
    },
    "list_jobs": {"jobs": "array", "count": "integer", "max_jobs": "integer"},
    "list_ros2_workflows": {"workflows": "array", "workflow_count": "integer"},
    "create_ros2_publisher": {"graph_path": "string", "topic_name": "string", "preview": "boolean"},
    "get_ros2_status": {"prerequisites_met": "boolean"},
    # USD authoring and inspection. Preview fields describe intent, not a write.
    "new_stage": {"preview": "boolean", "scratch_root": "string"},
    "open_stage": {"preview": "boolean", "scratch_root": "string", "path": "string"},
    "save_stage_as": {"preview": "boolean", "path": "string", "overwrite": "boolean"},
    "get_stage_composition": {
        "root_layer": "object",
        "layer_stack": "array",
        "query_root_path": "string",
        "prim_count": "integer",
        "prim_paths": "array",
        "composition_arcs": "array",
        "semantic_labels": "array",
        "variant_selections": "array",
    },
    "edit_sublayer": {"preview": "boolean", "action": "string", "layer_path": "string"},
    "edit_composition_arc": {"preview": "boolean", "prim_path": "string", "arc_type": "string", "action": "string"},
    "set_variant_selection": {
        "preview": "boolean",
        "prim_path": "string",
        "variant_set": "string",
        "selection": "string",
    },
    "semantic_labels": {
        "preview": "boolean",
        "prim_path": "string",
        "taxonomy": "string",
        "labels": ["array", "object"],
    },
    "typed_attribute": {
        "preview": "boolean",
        "prim_path": "string",
        "attribute": "string",
        "type_name": ["string", "null"],
        "authored": "boolean",
    },
    "apply_stage_batch": {"preview": "boolean", "operations": "array"},
    "clear_scene": {"removed_environment": "array"},
    "list_environments": {"environment_count": "integer", "environments": ["object", "array"]},
    "load_environment": {"prim_path": "string"},
    "create_object": {"prim_path": "string", "actual_size": "array", "bounding_box": "object"},
    "delete_object": {"prim_path": "string", "sensor_type": "string"},
    "light_config": {"prim_path": "string"},
    "material_definition": {
        "prim_path": "string",
        "material_path": "string",
        "material_type": "string",
        "static_friction": "number",
        "dynamic_friction": "number",
        "restitution": "number",
    },
    "material_binding": {
        "target_prim_path": "string",
        "material_purpose": "string",
        "material_path": ["string", "null"],
        "resolved": "boolean",
    },
    "collision_group": {
        "group_path": "string",
        "collider_paths": "array",
        "filtered_group_paths": "array",
        "invert_filtered_groups": "boolean",
        "applied": "boolean",
        "atomic": "boolean",
    },
    "physics_joint": {
        "joint_path": "string",
        "joint_type": "string",
        "body0": ["string", "null"],
        "body1": ["string", "null"],
        "units": "object",
        "applied": "boolean",
        "atomic": "boolean",
    },
    "get_physics_state": {
        "prim_path": "string",
        "linear_velocity": ["array", "null"],
        "angular_velocity": ["array", "null"],
    },
    "get_physics_params": {"scene_path": ["string", "null"], "readback": ["object", "null"]},
    "set_physics_params": {
        "scene_path": ["string", "null"],
        "readback": ["object", "null"],
        "requested": "object",
        "atomic": "boolean",
    },
    "step_simulation": {
        "timeline_state": "string",
        "stepped": "integer",
        "prim_states": "array",
        "joint_states": "array",
    },
    # Assets, robots and motion. Commands and measured state are different results.
    "list_nvidia_assets": {"match_count": "integer", "returned_count": "integer", "assets": "array"},
    "spawn_nvidia_asset": {"asset_key": "string", "prim_path": "string", "asset_url": "string"},
    "import_urdf": {"prim_path": "string"},
    "load_usd": {"prim_path": "string"},
    "search_usd": {"prim_path": "string", "url": "string"},
    "generate_3d": {"task_id": ["string", "integer"]},
    "robot_library": {"robot_count": "integer", "robots": ["object", "array"]},
    "create_robot": {"prim_path": "string", "robot_key": "string"},
    "get_robot_info": {"joint_names": "array", "num_dof": "integer", "joint_limits": "array"},
    "get_joint_state": {"prim_path": "string", "joint_count": "integer", "joints": "array"},
    "set_joint_command": {**_JOINT_COMMAND, "mode": "string", "values": "array"},
    "set_joint_drive_config": {**_JOINT_COMMAND, "config": "object"},
    "get_joint_config": {"prim_path": "string", "joint_count": "integer", "joints": "array"},
    "list_controller_profiles": {"profile_count": "integer", "profiles": "object"},
    "control_gripper": {
        **_JOINT_COMMAND,
        "requested_width_m": "number",
        "finger_targets_m": "array",
        "profile": "string",
        "profile_kind": "string",
    },
    "control_mobile_base_velocity": {
        **_JOINT_COMMAND,
        "wheel_velocity_targets_radps": "array",
        "profile": "string",
        "profile_kind": "string",
    },
    "compute_ik": {"prim_path": "string", "joint_names": "array", "joint_positions": "array", "applied": "boolean"},
    "plan_joint_trajectory": {
        "trajectory_id": "string",
        "prim_path": "string",
        "joint_names": "array",
        "applied": "boolean",
    },
    "execute_trajectory": {**_JOB, "trajectory_id": "string", "non_blocking": "boolean", "applied": "boolean"},
    "motion_job": {
        **_JOB,
        "trajectory_id": "string",
        "progress": "number",
        "elapsed_seconds": "number",
        "terminal": "boolean",
    },
    "start_job": {**_JOB, "command_type": "string", "progress": ["number", "null"]},
    "job_control": {**_JOB, "command_type": "string", "progress": ["number", "null"]},
    # Frame metadata stays in data. Managed files also have top-level artifacts.
    "create_camera": {"prim_path": "string"},
    "capture_camera_output": {**_FRAME, "image": "object", "camera_output": "object"},
    "get_camera_calibration": {"calibration": "object"},
    "create_lidar": {"prim_path": "string", "requested_prim_path": "string", "lidar_config": "object"},
    "get_lidar_config": {"lidar_config": "object"},
    "get_lidar_point_cloud": {**_FRAME, "point_count": "integer", "lidar_point_cloud": "object"},
    "delete_sensor": {"prim_path": "string", "sensor_type": "string", "post_delete_updates": "integer"},
    "get_artifact_info": {"handle": "string", "size_bytes": "integer", "mime_type": "string", "sha256": "string"},
    "read_artifact": {
        "handle": "string",
        "offset": "integer",
        "length": "integer",
        "eof": "boolean",
        "next_offset": ["integer", "null"],
        "data_base64": "string",
        "chunk_sha256": "string",
        "total_size_bytes": "integer",
    },
    "delete_artifact": {"handle": "string", "deleted": "boolean", "freed_bytes": "integer"},
    "cleanup_artifacts": {"deleted_count": "integer", "deleted_ids": "array", "freed_bytes": "integer"},
    # Graphs, ROS 2 and scripting.
    "create_action_graph": {"graph_path": "string", "node_count": "integer"},
    "query_action_graph": {"root_path": "string", "graph_count": "integer", "graphs": "array", "graph_path": "string"},
    "edit_action_graph": {"graph_path": "string", "value_count": "integer", "connection_count": "integer"},
    "delete_action_graph": {"graph_path": "string", "deleted_node_count": "integer", "preview": "boolean"},
    "action_graph_connection": {"graph_path": "string", "source": "string", "target": "string", "preview": "boolean"},
    "set_action_graph_enabled": {"graph_path": "string", "enabled": "boolean", "preview": "boolean"},
    "get_action_graph_status": {"graph_path": "string", "enabled": "boolean", "timeline_state": "string"},
    "evaluate_action_graph": {"graph_path": "string"},
    "script_node_source": {"graph_path": "string", "node_path": "string", "mode": "string", "preview": "boolean"},
    "delete_ros2_workflow": {"graph_path": "string", "workflow_type": "string", "preview": "boolean"},
    "get_script_policy": {"enabled": "boolean", "allow_background": "boolean"},
    "get_script_audit_log": {"records": "array", "count": "integer"},
    "get_isaac_logs": {"logs": "array", "records": "array", "record_count": "integer", "log_count": "integer"},
    "execute_script": _SCRIPT,
    "reload_script": {**_SCRIPT, "recompiled_nodes": "array"},
    # People, navigation and Replicator.
    "spawn_human": {"created_prim_paths": "array", "group_path": ["string", "null"]},
    "query_human": {"humans": "array", "count": "integer", "human": "object"},
    "set_human_action": {"preview": "boolean", "plan": "object"},
    "set_human_behavior": {"preview": "boolean", "plan": "object", "changes": "object"},
    "delete_human": {"preview": "boolean", "plan": "object", "deleted_human_path": "string"},
    "get_navmesh_status": {"ready": "boolean", "baking": "boolean", "volume_paths": "array", "area_names": "array"},
    "bake_navmesh": {"preview": "boolean", "plan": "object", "ready": "boolean", "bake_frames": "integer"},
    "get_replicator_status": {
        "job_count": "integer",
        "active_job_count": "integer",
        "active_job_id": ["string", "null"],
        "retained_job_ids": "array",
    },
    "create_sdg_job": {**_SDG, "would_create": "object"},
    "start_sdg_job": {**_SDG, "would_start": "boolean"},
    "sdg_job_control": {**_SDG, "would_cancel": "boolean"},
    "get_sdg_manifest": {"job_id": "string", "manifest": ["object", "array", "null"], "artifacts": "array"},
    "delete_sdg_job": {"job_id": "string", "preview": "boolean", "deleted": "boolean"},
}


# These handlers acknowledge the change in message, without returning the new state.
_MESSAGE_ONLY = {
    "transform_object": "Acknowledges the transform. Read the resulting transform with query_prim.",
    "clone_object": "Names the source and target. Inspect the target with query_prim.",
    "create_physics_scene": "Reports the created scene path. Use get_physics_params to check settings.",
    "control_timeline": "Acknowledges the timeline command. Query get_simulation_state to verify playback and time.",
}

_READBACK_FIELDS = {
    "collision_group": ("group_path", "collider_paths", "filtered_group_paths", "invert_filtered_groups"),
    "physics_joint": ("joint_path", "joint_type", "body0", "body1", "units"),
    "physics_body_config": ("body_type", "mass_kg", "density_kg_m3", "collider_enabled"),
    "material_binding": ("material_path", "material_purpose", "target_prim_path", "resolved"),
    "material_definition": ("material_type", "material_path", "static_friction", "dynamic_friction", "restitution"),
    "create_lidar": ("lidar_config",),
    "start_job": ("job_id", "state"),
    "semantic_labels": ("labels",),
    "set_variant_selection": ("selection",),
}


def _document_result(canonical: str, props: dict) -> None:
    """Describe verified result locations without requiring success fields on errors or previews."""
    data = props["data"]["properties"]
    if canonical in _MESSAGE_ONLY:
        props["message"]["description"] = _MESSAGE_ONLY[canonical]
    if canonical in _READBACK_FIELDS:
        props["readback"]["properties"] = {key: deepcopy(data[key]) for key in _READBACK_FIELDS[canonical]}
    if canonical == "set_variant_selection":
        props["readback"]["properties"]["available"] = {
            "type": "array",
            "items": {"type": "string"},
            "description": "Valid names returned by a successful preview.",
        }
    if canonical == "get_simulation_state":
        data["current_time"]["description"] = "Timeline time in seconds."
        data["physics_dt"]["description"] = "Physics step duration in seconds, when available."
    if canonical == "get_robot_info":
        limit = {"anyOf": [{"type": ["number", "null"]}, {"enum": ["-Infinity", "Infinity", "NaN"]}]}
        data["joint_limits"]["items"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "type": {"type": "string"},
                "units": {"type": "string"},
                "lower": limit,
                "upper": deepcopy(limit),
            },
            "description": "Check units on each joint. Signed Infinity means unbounded. NaN is not a usable limit.",
        }
    if canonical == "discover_tools":
        call = {
            "type": "object",
            "required": ["name", "arguments"],
            "additionalProperties": False,
            "properties": {"name": {"type": "string"}, "arguments": {"type": "object"}},
        }
        data["total"].update(minimum=0, description="Matching tools before the result limit.")
        data["matches"].update(
            maxItems=10,
            description="Ranked examples. Review sample values and permissions. If present run prepare before example.",
            items={
                "type": "object",
                "required": ["name", "group", "selectors", "example"],
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string"},
                    "group": {"type": "string"},
                    "selectors": {"type": "object", "additionalProperties": {"type": "string"}},
                    "choices": {
                        "type": "object",
                        "additionalProperties": {"type": "array", "items": {"type": "string"}},
                    },
                    "prepare": deepcopy(call),
                    "example": call,
                },
            },
        )
    if canonical == "runtime_control":
        data["restart_requested"]["description"] = (
            "Kit accepted the restart request. Verify a new runtime.pid and stage availability before continuing."
        )
        data["save_mode"]["enum"] = ["discard", "in_place", "generated", "save_as"]
        data["session_path"]["description"] = "Separate copy of a nonempty dirty session layer, when present."
        data["save_path"]["description"] = "Resolved destination when saving. Check saved before relying on the file."
    if canonical == "step_simulation":
        data["stepped"]["description"] = (
            "Requested physics steps completed after initialization. Warm-up can move bodies separately."
        )
        for key, measurement in (("prim_states", "Prim state"), ("joint_states", "joint positions")):
            data[key]["description"] = f"Post-step {measurement} per requested path. Check each entry for an error."
    if canonical == "apply_stage_batch":
        data["operations"]["description"] = (
            "Ordered per-edit results. Inspect index, status, code and readback when present."
        )
        props["readback"]["description"] = (
            "Stage composition on success. If application failed, check rolled_back and composition."
        )
    if canonical == "set_physics_params":
        data["rollback_succeeded"] = {
            "type": "boolean",
            "description": "Reported on apply failure. If false, query the current physics parameters.",
        }
    if canonical == "spawn_human":
        data["created_prim_paths"]["description"] = "Check for partial creation before retrying."
    if canonical == "create_object":
        data["actual_size"]["description"] = "Measured XYZ size in meters, when available."
    if canonical in {"set_joint_command", "control_gripper", "control_mobile_base_velocity"}:
        props["readback"]["description"] = (
            "Joint state and targets at command time. Verify subsequent motion with get_joint_state."
        )
    if canonical in {"capture_camera_output", "get_lidar_point_cloud"}:
        data["artifact_handle"]["description"] = (
            "Use read_artifact for a managed handle. A caller-specified path has a null handle."
        )
        data["output_path"]["description"] = "Artifact file path. Explicit paths are unmanaged."
        props["artifacts"]["description"] = (
            "Check managed on each file before requesting handle-based reads or deletion."
        )
        data["inline"]["description"] = "Bounded encoded payload for inline delivery."
        if canonical == "capture_camera_output":
            for key in ("image", "camera_output"):
                data[key]["properties"] = {
                    "dtype": {"type": "string"},
                    "shape": {"type": "array"},
                    "camera_prim": {"type": ["string", "null"]},
                }
            data["camera_output"]["properties"]["annotator_info"] = {
                "description": "Channel-specific information, when supplied by the annotator."
            }
        else:
            data["lidar_point_cloud"]["properties"] = {
                "point_count": {"type": "integer"},
                "fields": {"description": "Per-field type, shape and units when available."},
            }


def inline_outputs() -> bool:
    """Resolve once per server, never from mutable process state during a request."""
    mode = os.getenv("ISAAC_MCP_OUTPUT_SCHEMA", "on_demand").strip().lower()
    if mode not in {"on_demand", "inline"}:
        raise ValueError("ISAAC_MCP_OUTPUT_SCHEMA must be on_demand or inline")
    return mode == "inline"


def register_schema_resource(app, names: Iterable[str]) -> None:
    """Allow profile-scoped schema reads without loading tools or touching Kit."""
    available = frozenset(names)

    @app.resource("isaacsim://tools/{name}/output-schema", mime_type="application/schema+json")
    def read_output_schema(name: str) -> str:
        """Read the JSON output schema of a tool in this profile."""
        if name not in available:
            raise ValueError("Unknown tool in this profile")
        return json.dumps(output_schema(name), ensure_ascii=False, separators=(",", ":"))


@lru_cache(maxsize=1)
def _base_schema() -> dict:
    schema = ToolOutput.model_json_schema()
    schema.pop("title", None)
    schema.pop("description", None)
    props = schema["properties"]
    for field in props.values():
        field.pop("title", None)
    assert set(props["status"]["enum"]) == STATUSES
    props["result"]["deprecated"] = True
    # Omitted on success. Keep the detailed recovery policy out of every tool listing.
    props["recovery"] = {"type": "object"}
    props["timing"].pop("additionalProperties", None)
    for array in ("warnings", "artifacts"):
        props[array].pop("items", None)
    return schema


def output_schema(name: str) -> dict:
    """Build an independent compact schema only for the requested tool."""
    schema = deepcopy(_base_schema())
    props = schema["properties"]
    canonical = ALIASES.get(name, name)
    fields = _DATA_FIELDS.get(canonical, {})
    props["data"]["properties"] = {key: {"type": deepcopy(kind)} for key, kind in fields.items()}
    if name in {"discover_tools", "load_tools", "preflight_plan"}:
        props["data"].update(type="object", required=["dispatched"])
        props["data"]["properties"]["dispatched"] = {"const": False}
    else:
        props["data"]["properties"]["command"] = {"type": "object"}
    _document_result(canonical, props)
    return schema
