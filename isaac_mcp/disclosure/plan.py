"""Static plan checks. Never query Kit, invoke a tool, or return user-supplied values."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from mcp.types import Tool

from isaac_mcp.client_preflight import ClientPreflightRejected, validate_tool_call

from .catalog import requires_plan
from .schemas import BATCH, CHANGES, JOB_TOOLS, project, selected

PATHS = set(
    (
        "prim_path target_prim_path material_path group_path joint_path body0 body1 root_path human_path "
        "camera_prim_path lidar_prim_path graph_path source_path target_prim parent_prim facing_prim_path "
        "root_prim_path readback_root_path"
    ).split()
)
STOPPED = {
    "runtime_control",
    "physics_body_config",
    "physics_joint",
    "collision_group",
    "set_physics_params",
    "apply_stage_batch",
    "edit_action_graph",
    "new_stage",
    "open_stage",
    "save_stage_as",
    "edit_sublayer",
    "edit_composition_arc",
    "set_variant_selection",
    "semantic_labels",
    "typed_attribute",
}


@dataclass(frozen=True)
class Step:
    name: str
    selectors: dict[str, str]
    fingerprint: bytes
    guarded: bool


def encode(data: Any) -> bytes:
    return json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def fingerprint(name: str, args: dict) -> bytes:
    return hashlib.sha256(encode([name, args])).digest()


def validate_arguments(catalog: dict[str, Tool], name: str, args: dict) -> None:
    """Validate original arguments and the narrower projection against the same contract."""
    if name not in catalog:
        raise ValueError("Unknown, legacy or local control name. Use discover_tools.")
    tool = catalog[name]
    validate_tool_call(name, args, tool.inputSchema)
    view = project(tool, selected(tool, args), catalog=catalog)
    validate_tool_call(name, args, view.inputSchema)
    for key, value in args.items():
        if value is None and not (name == "runtime_control" and key == "save_path"):
            raise ValueError(f"Omit null field {key}")
        if key in PATHS and (
            not value.startswith("/")
            or "//" in value
            or (value == "/" and key not in {"root_path", "readback_root_path"})
            or (value != "/" and any(not part.isidentifier() for part in value[1:].split("/")))
        ):
            raise ValueError(f"{key} must be an absolute USD Prim path")
        if key in view.inputSchema["required"] and isinstance(value, str) and not value.strip():
            raise ValueError(f"{key} cannot be blank")
    if "command_id" in args and not re.fullmatch(r"[!-~]{1,128}", args["command_id"]):
        raise ValueError("Invalid command_id")
    if "idempotency_key" in args and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", args["idempotency_key"]):
        raise ValueError("Invalid idempotency_key")
    if name in CHANGES and not any(k in args for k in CHANGES[name].split()):
        raise ValueError("Supply at least one of " + CHANGES[name])
    action = args.get("action")
    if name == "physics_body_config" and action == "configure":
        if args.get("body_type") == "static" and {"mass_kg", "density_kg_m3"} & args.keys():
            raise ValueError("Static bodies cannot carry mass or density")
        if "approximation" in args and args.get("collider_enabled") is False:
            raise ValueError("Approximation requires an enabled collider")
    if name == "physics_joint":
        if ("lower_limit" in args) != ("upper_limit" in args) or args.get("lower_limit", 0) > args.get(
            "upper_limit", 0
        ):
            raise ValueError("Specify ordered joint limits together")
        if any(k in args and not any(args[k]) for k in ("local_rotation0", "local_rotation1")):
            raise ValueError("Joint quaternion must not be zero")
    if name == "material_definition" and args.get("material_type") == "physics":
        if args.get("dynamic_friction", 0.5) > args.get("static_friction", 0.5):
            raise ValueError("dynamic_friction must not exceed static_friction")
    if name == "material_definition" and any(not 0 <= v <= 1 for v in args.get("color", [])):
        raise ValueError("PBR color must be in [0,1]")
    if name == "light_config" and action == "modify" and not {"intensity", "color"} & args.keys():
        raise ValueError("Light modification requires color or intensity")
    if name == "create_object":
        if "size" in args and "scale" in args:
            raise ValueError("Choose size or scale")
        if args.get("object_type", "Cube") != "Xform" and args.get("object_type", "Cube").lower() not in {
            "cube",
            "sphere",
            "cylinder",
            "cone",
            "capsule",
            "plane",
        }:
            raise ValueError("Unsupported object_type")
    if name == "create_action_graph":
        source = {"script_file", "inline_script"} & args.keys()
        if len(source) > 1 or (source and {"connections", "nodes"} & args.keys()):
            raise ValueError("Choose a single script source or an explicit node graph")
    if name == "set_human_action" and "facing_position" in args and "facing_prim_path" in args:
        raise ValueError("Choose only one facing target")
    if "joint_names" in args and "joint_indices" in args:
        raise ValueError("Choose joint_names or joint_indices")
    for field in ("joint_names", "joint_indices"):
        if field in args:
            subset = args[field]
            if not subset or len(subset) != len(set(subset)) or (field == "joint_indices" and min(subset) < 0):
                raise ValueError(f"Invalid {field}")
            if name == "set_joint_command" and len(args["values"]) != len(subset):
                raise ValueError("Joint selection and values must have equal lengths")
    if "resolution" in args and min(args["resolution"]) <= 0:
        raise ValueError("Resolution must be positive")
    if (
        name == "create_lidar"
        and "min_range_m" in args
        and "max_range_m" in args
        and args["min_range_m"] >= args["max_range_m"]
    ):
        raise ValueError("min_range_m must be below max_range_m")
    if name == "job_control" and action == "cancel" and args["job_id"].startswith("sdg-"):
        raise ValueError("Use sdg_job_control")
    if (
        name == "script_node_source"
        and action == "reload"
        and not args.get("mode")
        and ("inline_script" in args or "script_file" in args)
    ):
        raise ValueError("Specify mode when replacing the script source")
    if name == "apply_stage_batch":
        for index, op in enumerate(args["operations"], 1):
            op_name = op.get("operation")
            if (
                not isinstance(op_name, str)
                or op_name not in BATCH
                or {"preview", "command_id", "idempotency_key"} & op.keys()
            ):
                raise ValueError(f"Invalid batch operation {index}")
            sub, sel = BATCH[op_name]
            params = {k: v for k, v in op.items() if k != "operation"}
            if sel:
                if "action" in params:
                    raise ValueError("Unexpected nested action")
                params["action"] = sel
            validate_arguments(catalog, sub, params)
    if name == "start_job":
        job = args["command_type"]
        params = dict(args.get("params", {}))
        if {"command_id", "idempotency_key", "preview"} & params.keys() or params.get("return_mode") == "image":
            raise ValueError("Unsupported job metadata, preview or native image")
        if job == "sensors.capture_image":
            if "output_type" in params:
                raise ValueError("capture_image has no output_type")
            params["output_type"] = "rgb"
        validate_arguments(catalog, JOB_TOOLS[job], params)


def _created(name: str, a: dict) -> str | None:
    if name in {"create_object", "create_robot", "create_lidar", "create_camera", "clone_object"}:
        return a.get("target_path", a.get("prim_path"))
    if name == "material_definition" and a["action"] == "create":
        return a.get("prim_path")
    return None


def check_plan(catalog: dict[str, Tool], steps: list[dict]) -> tuple[list[Step], list[dict]]:
    """Check every step, collecting errors before exposing even the first operation."""
    errors = []
    checked = []
    invalid = set()
    seen_keys = set()
    creates = {}
    for i, step in enumerate(steps, 1):
        name, a = step["name"], step["arguments"]
        try:
            validate_arguments(catalog, name, a)
            if name == "runtime_control" and i != len(steps):
                raise ValueError("Restart must be last. Verify the new Kit process before planning more operations.")
            key = a.get("idempotency_key")
            if key is not None and key in seen_keys:
                raise ValueError("Reused idempotency_key")
            seen_keys.add(key)
            created = _created(name, a)
            if created:
                if created in creates:
                    raise ValueError("Duplicate creation path in this plan")
                creates[created] = i
            checked.append(Step(name, selected(catalog[name], a), fingerprint(name, a), requires_plan(name, a)))
        except (ValueError, TypeError, OverflowError) as exc:
            invalid.add(i)
            message = str(exc) if isinstance(exc, ValueError) else "Invalid field type"
            errors.append(
                {
                    "step": i,
                    "reason": exc.code if isinstance(exc, ClientPreflightRejected) else "PLAN_CONSTRAINT",
                    "message": message[:240],
                }
            )
    deleted = set()
    kinds = {}
    bodies = {}
    mass_fields = {}
    timeline = None
    for i, step in enumerate(steps, 1):
        if i in invalid:
            continue
        name, a = step["name"], step["arguments"]
        guarded = requires_plan(name, a)
        if name == "control_timeline":
            timeline = a["action"]
        if name in ("open_stage", "new_stage", "clear_scene") and not a.get("preview", name != "clear_scene"):
            if len(steps) > 1:
                errors.append({"step": i, "message": "Stage replacement or clearing must be planned separately"})
        physics_material = (
            name == "material_definition"
            and a.get("material_type") == "physics"
            or name == "material_binding"
            and (
                a.get("material_purpose") == "physics"
                or (a.get("material_purpose", "auto") == "auto" and kinds.get(a.get("material_path")) == "physics")
            )
        )
        if guarded and (name in STOPPED or physics_material) and timeline in {"play", "pause"}:
            errors.append({"step": i, "message": "A stopped timeline is required after play or pause"})
        if (
            name == "control_mobile_base_velocity"
            and a["action"] == "set"
            and timeline in {"pause", "stop"}
            and any(a.get(field, 0) for field in ("forward_mps", "lateral_mps", "yaw_radps"))
        ):
            errors.append({"step": i, "message": "Nonzero base velocity requires playback"})
        path = _created(name, a)
        if path:
            deleted.discard(path)
            if name == "material_definition":
                kinds[path] = a.get("material_type", "pbr")
            elif name == "create_object":
                kinds[path] = a.get("object_type", "Cube").lower()
                bodies[path] = "dynamic" if a.get("physics_enabled") else "static"
        if name == "physics_body_config" and a["action"] == "configure":
            target = a["prim_path"]
            if "body_type" in a:
                bodies[target] = a["body_type"]
                if a["body_type"] == "static":
                    mass_fields.pop(target, None)
            fields = {"mass_kg", "density_kg_m3"} & a.keys()
            if fields and bodies.get(target) == "static":
                errors.append({"step": i, "message": "Set dynamic or kinematic before assigning mass or density"})
            if fields:
                if (
                    target in mass_fields
                    and fields != mass_fields[target]
                    and not {"body_type", "collider_enabled"} <= a.keys()
                ):
                    errors.append(
                        {"step": i, "message": "Switching mass/density requires explicit body and collider settings"}
                    )
                mass_fields[target] = fields
        for field in (
            "target_prim_path",
            "prim_path",
            "material_path",
            "body0",
            "body1",
            "source_path",
            "camera_prim_path",
            "lidar_prim_path",
        ):
            ref = a.get(field)
            if not ref:
                continue
            if any(ref == p or ref.startswith(p + "/") for p in deleted) or creates.get(ref, 0) > i:
                errors.append({"step": i, "message": f"{field} refers to a deleted or not-yet-created target"})
        if name in {"delete_object", "delete_sensor"}:
            deleted.add(a["prim_path"])
        if (
            name == "material_binding"
            and a.get("material_purpose") == "physics"
            and a.get("material_path") in kinds
            and kinds[a["material_path"]] != "physics"
        ):
            errors.append({"step": i, "message": "Physics binding requires a physics material"})
        if name == "physics_body_config" and "approximation" in a and a["prim_path"] in kinds:
            errors.append({"step": i, "message": "Mesh approximation is unavailable on created primitives"})
    errors.sort(key=lambda e: e["step"])
    return ([] if errors else checked), errors
