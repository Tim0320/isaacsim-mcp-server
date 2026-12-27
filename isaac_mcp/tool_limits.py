"""Project the extension's static limits onto the raw FastMCP tool schemas."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .tool_profiles import CONSOLIDATED_REPLACEMENTS

# Wheels carry the same file as the Kit extension. Source checkouts read the
# original so changing a limit does not require a generation step or Kit imports.
_path = Path(__file__).with_name("tool_limits.json")
if not _path.is_file():
    _path = Path(__file__).resolve().parents[1] / "isaac.sim.mcp_extension/config/tool_limits.json"
LIMITS = json.loads(_path.read_text(encoding="utf-8"))


def _range(key: str) -> dict[str, int | float]:
    lower, upper = LIMITS[key]
    return {"minimum": lower, "maximum": upper}


# Keep constraints scoped to the tool. For example, a log query, list_jobs
# and spawn_human each have different semantics for the field named count.
_ROS2 = {
    "domain_id": _range("domain_id"),
    "qos_profile": {"enum": list(LIMITS["qos_profiles"])},
    "topic_name": {"pattern": LIMITS["ros_name_pattern"]},
    "node_namespace": {"pattern": "^$|" + LIMITS["ros_name_pattern"]},
    "frame_id": {"pattern": LIMITS["ros_frame_pattern"]},
    "camera_type": {"enum": LIMITS["camera_types"]},
    "lidar_type": {"enum": LIMITS["lidar_types"]},
    "target_prims": {"minItems": 1, "items": {"type": "string", "pattern": "^/"}},
}
_MOTION = {"timeout_ms": _range("motion_timeout_ms"), "max_iterations": _range("max_iterations")}
_DELETE = {"post_delete_updates": _range("post_delete_updates")}
_HUMAN_ACTION = {"speed_mps": {"exclusiveMinimum": 0}, "duration_seconds": {"minimum": 0}}
_RULES = {
    "list_jobs": {"count": _range("job_count")},
    "start_job": {"deadline_ms": _range("deadline_ms")},
    "create_ros2_publisher": _ROS2,
    "list_nvidia_assets": {"max_results": _range("max_results")},
    "set_physics_params": {
        "time_step": {**_range("time_step"), "description": "Seconds per step. Use 1 / integer Hz."}
    },
    "compute_ik": _MOTION,
    "plan_joint_trajectory": _MOTION,
    "execute_trajectory": _MOTION,
    "set_joint_drive_config": {
        field: _range("joint_drive") for field in ("stiffness", "damping", "max_force", "max_velocity")
    },
    "delete_object": _DELETE,
    "delete_sensor": _DELETE,
    "spawn_human": {"count": _range("human_count"), "seed": _range("seed")},
    "set_human_behavior": _HUMAN_ACTION,
    "set_human_action": _HUMAN_ACTION,
    "bake_navmesh": {"max_frames": _range("navmesh_frames"), "timeout_seconds": _range("navmesh_timeout_seconds")},
    "create_sdg_job": {
        "camera_prim_path": {"pattern": "^/World/"},
        "frame_count": _range("sdg_frames"),
        "resolution": {"minItems": 2, "maxItems": 2, "items": {"type": "integer", **_range("sdg_resolution")}},
        "annotations": {
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": "string", "enum": LIMITS["sdg_annotations"]},
        },
        "randomizers": {"maxItems": LIMITS["max_randomizers"]},
        "seed": _range("seed"),
        "rt_subframes": _range("rt_subframes"),
        "delta_time": _range("delta_time"),
    },
}
for _name in ("create_ros2_publisher", "set_human_action"):
    for _alias in CONSOLIDATED_REPLACEMENTS[_name]:
        _RULES[_alias] = _RULES[_name]


def _operation_constraints(name: str, schema: dict[str, Any]) -> None:
    """Declare nested constraints before progressive projection removes nullable alternatives."""
    if name == "runtime_control":
        # Publish even a single Literal as a discoverable action.
        action = schema["properties"]["action"]
        action.pop("const", None)
        action["enum"] = ["restart"]
        schema["if"] = {"properties": {"save": {"const": False}}, "required": ["save"]}
        schema["then"] = {"properties": {"save_path": {"type": "null"}}}
        for branch in schema["properties"]["save_path"]["anyOf"]:
            if branch.get("type") == "string":
                branch["pattern"] = r"^(?:[A-Za-z]:[\\/]|/(?!/))[^\r\n\x00]+\.[uU][sS][dD][aAcC]?$"
    elif name == "spawn_human":
        # The extension accepts trimmed, mixed-case behavior names.
        schema["if"] = {
            "required": ["behavior"],
            "properties": {"behavior": {"pattern": r"^\s*[Pp][Aa][Tt][Rr][Oo][Ll]\s*$"}},
        }
        schema["then"] = {
            "required": ["patrol_points"],
            "properties": {
                "patrol_points": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}},
                }
            },
        }
    elif name == "edit_action_graph":
        # Allow an empty companion list when the other list contains an actual edit.
        schema["anyOf"] = [
            {"required": [key], "properties": {key: {"type": "array", "minItems": 1}}}
            for key in ("values", "connections")
        ]
        for key, items in (
            (
                "values",
                {
                    "type": "object",
                    "required": ["attr", "value"],
                    "properties": {"attr": {"type": "string", "pattern": r"\S"}, "value": {}},
                },
            ),
            (
                "connections",
                {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string", "pattern": r"\S"}},
            ),
        ):
            field = schema["properties"][key]
            for branch in field.get("anyOf", [field]):
                if branch.get("type") == "array":
                    branch["items"] = items


def apply_limits(name: str, schema: dict[str, Any]) -> None:
    """Constrain only parameters declared by this named tool, preserving nullable fixed profiles."""
    properties = schema["properties"]
    _operation_constraints(name, schema)
    for key, rule in _RULES.get(name, {}).items():
        if key not in properties:
            continue
        prop = properties[key]
        for branch in prop.get("anyOf", [prop]):
            if branch.get("type") != "null":
                branch.update(rule)
