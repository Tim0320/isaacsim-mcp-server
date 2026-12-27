"""Raw MCP argument checks shared by the server and controlled clients.

Run before defaults, type coercion or removal of unexpected keys. External
authorization policies and the extension's runtime guards still apply.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

from jsonschema import Draft202012Validator, ValidationError

from .tool_limits import LIMITS

MIN_INLINE_BYTES, MAX_INLINE_BYTES = LIMITS["inline_max_bytes"]
CAMERA_OUTPUT_TYPES = frozenset(
    {
        "rgb",
        "depth",
        "distance_to_image_plane",
        "semantic_segmentation",
        "instance_segmentation",
        "instance_id_segmentation",
        "normals",
        "motion_vectors",
    }
)


@dataclass(frozen=True)
class ClientPreflightRejected(ValueError):
    code: str
    message: str

    def __str__(self) -> str:
        return self.message


def _required_text(arguments: Mapping[str, Any], name: str) -> None:
    value = arguments.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ClientPreflightRejected("CLIENT_REQUIRED_FIELD", f"{name} must be a non-empty string for this action")


def _constraint_message(error: ValidationError) -> str:
    """Describe a declared bound, never the supplied argument or the raw validator message."""
    if error.validator == "anyOf" and [v.get("required") for v in error.validator_value] == [
        ["values"],
        ["connections"],
    ]:
        return "supply at least one attribute edit in values or one source/target pair in connections"
    if error.validator == "pattern" and error.validator_value == r"\S":
        return "expected a nonblank attribute path"
    if error.validator in {"oneOf", "anyOf"} and all(set(v) == {"required"} for v in error.validator_value):
        count = "exactly one" if error.validator == "oneOf" else "at least one"
        return f"supply {count} of " + ", ".join(" + ".join(v["required"]) for v in error.validator_value)
    if error.validator == "not":
        rule = error.validator_value
        if "required" in rule:
            keys = rule["required"]
            if len(keys) == 1:
                return "omit " + keys[0] + " for this selection"
            return "do not combine " + " and ".join(keys)
        if "anyOf" in rule and all("required" in v for v in rule["anyOf"]):
            return "omit these fields for this selection: " + ", ".join(k for v in rule["anyOf"] for k in v["required"])
        if rule.get("pattern") == "^sdg-":
            return "use sdg_job_control for SDG cancellation"
        if rule.get("const") == [0, 0, 0, 0]:
            return "joint quaternion must not be zero"
    if error.validator == "dependentRequired":
        return "supply dependent fields together: " + ", ".join(error.validator_value)
    if error.validator == "oneOf" and all("mode" in v.get("properties", {}) for v in error.validator_value):
        return "choose inline with inline_script or file with script_file"
    if error.validator == "oneOf" and all("operation" in v.get("properties", {}) for v in error.validator_value):
        return "check operation and its required fields: " + ", ".join(
            v["properties"]["operation"]["const"] for v in error.validator_value
        )
    if error.validator in {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems"}:
        return f"{error.validator} {error.validator_value}"
    if error.validator == "enum":
        return "expected one of " + ", ".join(map(str, error.validator_value))
    if error.validator == "type" and isinstance(error.validator_value, str):
        return f"expected {error.validator_value}"
    return f"invalid {error.validator}"


def _schema_validate(arguments: Mapping[str, Any], input_schema: Mapping[str, Any]) -> None:
    """Validate the actual ``tools/list`` schema before action-specific rules."""
    try:
        Draft202012Validator(input_schema).validate(dict(arguments))
    except ValidationError as exc:
        # Unwrap only nullable fields. Keep the item path and use the failing constraint
        # within that branch, not the alternative's "expected null" error.
        while exc.validator == "anyOf":
            options = [i for i, s in enumerate(exc.validator_value) if s.get("type") != "null"]
            if len(options) != 1:
                break
            inner = next((e for e in exc.context if e.schema_path and e.schema_path[0] == options[0]), None)
            if inner is None:
                break
            exc = inner
        location = ".".join(str(part) for part in exc.absolute_path) or "arguments"
        # Never include the offending value (it may be script source or a credential).
        if exc.validator == "required":
            missing = ", ".join(k for k in exc.validator_value if k not in exc.instance)
            raise ClientPreflightRejected("CLIENT_SCHEMA_VALIDATION", f"{location}: required {missing}") from exc
        raise ClientPreflightRejected("CLIENT_SCHEMA_VALIDATION", f"{location}: {_constraint_message(exc)}") from exc


# Only branch-specific fields belong here. Keys shared by every branch are
# already covered by the public schema. Check presence, including false/null.
_BRANCH_FIELDS = {
    "query_prim": {"list": "root_path prim_type", "get": "prim_path"},
    "semantic_labels": {"set": "taxonomy labels overwrite preview"},
    "typed_attribute": {"set": "type_name value custom overwrite preview"},
    "physics_body_config": {"configure": "body_type collider_enabled approximation mass_kg density_kg_m3"},
    "collision_group": {"create": "collider_paths filtered_group_paths invert_filtered_groups merge_group_name"},
    "physics_joint": {
        "create": "joint_type body1 body0 axis lower_limit upper_limit local_position0 local_rotation0 "
        "local_position1 local_rotation1 collision_enabled"
    },
    "control_gripper": {"set_width": "width_m"},
    "control_mobile_base_velocity": {"set": "forward_mps lateral_mps yaw_radps"},
    "material_definition": {
        "get": "material_path",
        "create": "material_type prim_path color roughness metallic static_friction dynamic_friction restitution",
    },
    "material_binding": {"apply": "material_path"},
    "light_config": {"create": "light_type position rotation"},
    "query_human": {"list": "root_prim_path include_external", "get": "human_path"},
    "set_human_action": {
        "target": "target_position target_prim_path speed_mps auto_brake",
        "look_at": "target_position target_prim_path duration_seconds",
        "idle": "facing_position facing_prim_path",
    },
    "create_ros2_publisher": {
        "clock": "reset_on_stop",
        "tf": "target_prims parent_prim static_publisher",
        "joint_state": "target_prim",
        "camera": "camera_prim_path render_product_path frame_id camera_type use_system_time",
        "lidar": "lidar_prim_path render_product_path frame_id lidar_type use_system_time",
    },
    "sdg_job_control": {"cancel": "preview"},
    "query_action_graph": {
        "list": "root_path include_disabled",
        "get": "graph_path include_values include_script_source",
    },
}


def _validate_operation(tool: str, args: Mapping[str, Any]) -> None:
    selector = "publisher_type" if tool == "create_ros2_publisher" else "action"
    action = args.get(selector)
    branches = _BRANCH_FIELDS.get(tool)
    if branches:
        specific = set(" ".join(branches.values()).split())
        unused = sorted(specific.intersection(args) - set(branches.get(action, "").split()))
        if unused:
            raise ClientPreflightRejected(
                "CLIENT_INVALID_COMBINATION", f"{tool} {selector}={action} does not accept {', '.join(unused)}"
            )
    if tool == "edit_composition_arc" and action != "add":
        if any(args.get(k) is not None for k in ("asset_path", "target_prim_path")):
            raise ClientPreflightRejected(
                "CLIENT_INVALID_COMBINATION", "Only add accepts asset_path or target_prim_path"
            )
    if tool == "apply_stage_batch":
        for i, op in enumerate(args.get("operations", [])):
            if "preview" in op:
                raise ClientPreflightRejected(
                    "CLIENT_INVALID_COMBINATION", f"operations[{i}]: use only top-level preview"
                )
            for flag in ("custom", "overwrite"):
                if flag in op and not isinstance(op[flag], bool):
                    raise ClientPreflightRejected("CLIENT_SCHEMA_VALIDATION", f"operations[{i}].{flag} must be boolean")
            if op.get("operation") == "edit_composition_arc":
                _validate_operation("edit_composition_arc", op)
    if tool == "cancel_job" or (tool == "job_control" and action == "cancel"):
        if str(args.get("job_id", "")).startswith("sdg-"):
            raise ClientPreflightRejected(
                "CLIENT_INVALID_COMBINATION", "Use the dedicated SDG cancellation tool with preview"
            )


def validate_tool_call(tool_name: str, arguments: Mapping[str, Any], input_schema: Mapping[str, Any]) -> None:
    """Reject malformed action branches before the controlled client dispatches.

    ``input_schema`` is supplied by the current MCP ``tools/list`` response.
    The action rules supplement JSON Schema where conditional requirements are
    not expressible in the registered top-level schema.
    """
    if not isinstance(arguments, Mapping):
        raise ClientPreflightRejected("CLIENT_ARGUMENTS_MAPPING_REQUIRED", "tool arguments must be an object")
    properties = input_schema.get("properties")
    if not isinstance(properties, Mapping):
        raise ClientPreflightRejected("CLIENT_SCHEMA_INVALID", "tools/list input schema has no properties mapping")
    unknown = sorted(set(arguments) - set(properties))
    if unknown:
        raise ClientPreflightRejected("CLIENT_UNKNOWN_FIELD", f"tool schema does not define: {', '.join(unknown)}")
    _schema_validate(arguments, input_schema)
    _validate_operation(tool_name, arguments)

    if tool_name == "set_physics_params" and arguments.get("time_step") is not None:
        dt = arguments["time_step"]
        low, high = LIMITS["time_step"]
        if (
            isinstance(dt, bool)
            or not isinstance(dt, (int, float))
            or not low <= dt <= high
            or not math.isclose(dt, 1 / round(1 / dt), **LIMITS["time_step_tolerance"])
        ):
            raise ClientPreflightRejected("CLIENT_INVALID_TIME_STEP", "time_step must equal 1 / integer Hz")

    if tool_name == "query_prim" and arguments.get("action") == "get":
        _required_text(arguments, "prim_path")
    elif tool_name in {"physics_body_config", "configure_physics_body"}:
        _required_text(arguments, "prim_path")
        if tool_name == "configure_physics_body" or arguments.get("action") == "configure":
            configurable = ("body_type", "collider_enabled", "approximation", "mass_kg", "density_kg_m3")
            if not any(name in arguments and arguments[name] is not None for name in configurable):
                raise ClientPreflightRejected(
                    "CLIENT_ACTION_FIELDS_REQUIRED",
                    "physics_body_config(action=configure) requires at least one configuration field",
                )
    elif tool_name == "capture_camera_output":
        if "prim_path" in arguments:
            _required_text(arguments, "prim_path")
        output_type = arguments.get("output_type", "depth")
        if output_type not in CAMERA_OUTPUT_TYPES:
            raise ClientPreflightRejected(
                "CLIENT_INVALID_CAMERA_OUTPUT_TYPE",
                f"output_type must be one of {sorted(CAMERA_OUTPUT_TYPES)}",
            )
        return_mode = arguments.get("return_mode", "artifact")
        if return_mode == "image" and output_type != "rgb":
            raise ClientPreflightRejected(
                "CLIENT_INVALID_COMBINATION", "return_mode='image' requires output_type='rgb'"
            )
        if arguments.get("output_path") is not None and arguments.get("return_mode", "artifact") != "artifact":
            raise ClientPreflightRejected("CLIENT_INVALID_COMBINATION", "output_path requires return_mode='artifact'")
    if tool_name in {"capture_camera_output", "capture_image", "get_lidar_point_cloud"}:
        if arguments.get("return_mode") in {"inline", "image"}:
            inline_max_bytes = arguments.get("inline_max_bytes", 1024 * 1024)
            if (
                isinstance(inline_max_bytes, bool)
                or not isinstance(inline_max_bytes, int)
                or not MIN_INLINE_BYTES <= inline_max_bytes <= MAX_INLINE_BYTES
            ):
                raise ClientPreflightRejected(
                    "CLIENT_INVALID_INLINE_LIMIT",
                    f"inline_max_bytes must be an integer from {MIN_INLINE_BYTES} to {MAX_INLINE_BYTES}",
                )
