"""Project action-specific schemas from registered FastMCP metadata without mutating it."""

from __future__ import annotations

from itertools import product
from typing import Any, Iterator

from mcp.types import Tool

from isaac_mcp.client_preflight import _BRANCH_FIELDS, CAMERA_OUTPUT_TYPES
from isaac_mcp.tool_limits import LIMITS
from isaac_mcp.tool_semantics import annotate_inputs, annotations_for

from .guidance import operation_help

# Additional selectors for tools whose existing public signature has no Literal.
JOB_TOOLS = {
    "assets.import_urdf": "import_urdf",
    "assets.load_usd": "load_usd",
    "assets.spawn_nvidia": "spawn_nvidia_asset",
    "sensors.capture_image": "capture_camera_output",
    "sensors.capture_camera_output": "capture_camera_output",
    "sensors.get_point_cloud": "get_lidar_point_cloud",
}
SELECTORS = {
    "edit_sublayer": {"action": ["add", "remove"]},
    "edit_composition_arc": {"action": ["add", "clear", "load", "unload"], "arc_type": ["reference", "payload"]},
    "set_joint_command": {"mode": ["position", "velocity", "effort"]},
    "material_definition": {"material_type": ["physics", "pbr"]},
    "physics_joint": {"joint_type": ["fixed", "prismatic", "revolute"]},
    "script_node_source": {"mode": ["inline", "file"]},
    "capture_camera_output": {
        "output_type": sorted(CAMERA_OUTPUT_TYPES),
        "return_mode": ["metadata", "artifact", "inline", "image"],
    },
    "get_lidar_point_cloud": {"return_mode": ["metadata", "artifact", "inline"]},
    "start_job": {"command_type": list(JOB_TOOLS)},
}
REQUIRED = {
    ("query_prim", "get"): "prim_path",
    ("semantic_labels", "set"): "taxonomy labels",
    ("typed_attribute", "set"): "type_name value",
    ("collision_group", "create"): "collider_paths",
    ("physics_joint", "create"): "joint_type body1",
    ("control_gripper", "set_width"): "width_m",
    ("control_mobile_base_velocity", "set"): "forward_mps",
    ("material_definition", "get"): "material_path",
    ("material_binding", "apply"): "material_path",
    ("light_config", "modify"): "prim_path",
    ("query_human", "get"): "human_path",
    ("query_action_graph", "get"): "graph_path",
    ("create_ros2_publisher", "tf"): "graph_path target_prims",
    ("create_ros2_publisher", "joint_state"): "graph_path target_prim",
    ("create_ros2_publisher", "camera"): "graph_path camera_prim_path",
    ("create_ros2_publisher", "lidar"): "graph_path lidar_prim_path",
    ("edit_composition_arc", "add"): "asset_path",
}
MATERIAL_FIELDS = {"physics": "static_friction dynamic_friction restitution", "pbr": "color roughness metallic"}
SPLITS = {
    "edit_sublayer": {"add": "index"},
    "edit_composition_arc": {"add": "asset_path target_prim_path"},
    **_BRANCH_FIELDS,
}
RANGES = {
    "mass_kg": {"exclusiveMinimum": 0},
    "density_kg_m3": {"exclusiveMinimum": 0},
    "static_friction": {"minimum": 0},
    "dynamic_friction": {"minimum": 0},
    "restitution": {"minimum": 0, "maximum": 1},
    "roughness": {"minimum": 0, "maximum": 1},
    "metallic": {"minimum": 0, "maximum": 1},
    "num_steps": {"minimum": 1},
    "size": {"exclusiveMinimum": 0},
    "operations": {"minItems": 1, "maxItems": 100},
    "collider_paths": {"minItems": 1},
    "labels": {"minItems": 1},
    "values": {"minItems": 1},
    "width_m": {"minimum": 0},
}
VECTORS = {
    "position": 3,
    "rotation": 3,
    "scale": 3,
    "color": 3,
    "resolution": 2,
    "local_position0": 3,
    "local_position1": 3,
    "local_rotation0": 4,
    "local_rotation1": 4,
    "target_position": 3,
    "target_orientation": 4,
    "facing_position": 3,
    "gravity": 3,
    "navmesh_volume_center": 3,
    "navmesh_volume_size": 3,
}
ENUMS = {
    "body_type": ["dynamic", "kinematic", "static"],
    "approximation": [
        "none",
        "convex_hull",
        "convex_decomposition",
        "mesh_simplification",
        "bounding_cube",
        "bounding_sphere",
    ],
    "axis": ["X", "Y", "Z"],
}


def choices(tool: Tool) -> dict[str, list[str]]:
    props = tool.inputSchema["properties"]
    options = {k: list(props[k]["enum"]) for k in ("action", "publisher_type") if k in props and "enum" in props[k]}
    return {**options, **SELECTORS.get(tool.name, {})}


def selected(tool: Tool, args: dict[str, Any]) -> dict[str, str]:
    """Resolve omitted defaults for validation and the next named operation only."""
    result = {}
    for key in choices(tool):
        value = args.get(key, tool.inputSchema["properties"][key].get("default"))
        if value is not None:
            result[key] = value
    if tool.name in ("physics_joint", "material_definition") and result.get("action") != "create":
        result.pop("joint_type", None)
        result.pop("material_type", None)
    if tool.name == "script_node_source" and result.get("action") == "configure":
        result.setdefault("mode", "inline")
    return result


def _reduce(props: dict, rules: dict[str, str], value: str | None) -> None:
    if value is None:
        return
    fields = set(" ".join(rules.values()).split())
    for key in fields.difference(rules.get(value, "").split()):
        props.pop(key, None)


BATCH = {
    "edit_sublayer": ("edit_sublayer", None),
    "edit_composition_arc": ("edit_composition_arc", None),
    "set_variant": ("set_variant_selection", None),
    "set_semantics": ("semantic_labels", "set"),
    "set_attribute": ("typed_attribute", "set"),
}
CHANGES = {
    "set_joint_drive_config": "stiffness damping max_force max_velocity drive_type",
    "transform_object": "position rotation scale",
    "set_physics_params": "gravity time_step gpu_enabled",
    "set_human_behavior": "enabled speed_mps navigation_areas obstacle_avoidance_enabled auto_avoidance_enabled",
    "generate_3d": "text_prompt image_url",
}
BATCH_FIELDS = {
    "edit_sublayer": "action layer_path",
    "edit_composition_arc": "action arc_type prim_path",
    "set_variant_selection": "prim_path variant_set selection",
    "semantic_labels": "prim_path taxonomy labels",
    "typed_attribute": "prim_path attribute type_name value",
}


def _forbid_together(*keys: str) -> dict:
    return {"not": {"required": list(keys)}}


def _project_job(props: dict, required: set[str], command: str, catalog: dict[str, Tool] | None) -> None:
    """Reuse the actual child interface. A background call never embeds another control envelope."""
    target = JOB_TOOLS[command]
    if catalog is None:
        # Standalone projections have no sibling definitions. Retain the minimum asset fields.
        key = {"import_urdf": "urdf_path", "load_usd": "usd_url", "spawn_nvidia_asset": "asset_key"}.get(target)
        if key:
            props["params"].update(required=[key], properties={key: {"type": "string", "minLength": 1}})
            required.add("params")
        return
    child = project(catalog[target], {}).inputSchema
    fields = child["properties"]
    for k in ("command_id", "idempotency_key", "preview"):
        fields.pop(k, None)
    if command == "sensors.capture_image":
        fields.pop("output_type")
    if "return_mode" in fields:
        child.pop("if", None)
        child.pop("then", None)
        fields["return_mode"]["enum"] = ["metadata", "artifact", "inline"]
        fields["return_mode"]["description"] = "Use metadata, a managed artifact or bounded inline data."
    if child["required"]:
        required.add("params")
    child["description"] = f"Arguments for {command}. Keep request IDs at job level."
    props["params"] = child


def _project_batch(items: dict) -> None:
    """Publish the operation discriminator and essential keys without expanding five full tool schemas."""
    cases = []
    for operation, (child, action) in BATCH.items():
        fields = BATCH_FIELDS[child].split()
        case = {"properties": {"operation": {"const": operation}}, "required": fields}
        if action:
            case.update(_forbid_together("action"))
        if child == "edit_composition_arc":
            case.update({"if": {"properties": {"action": {"const": "add"}}}, "then": {"required": ["asset_path"]}})
        cases.append(case)
    items.update(
        type="object",
        required=["operation"],
        oneOf=cases,
        **{"not": {"anyOf": [{"required": [k]} for k in ("preview", "command_id", "idempotency_key")]}},
    )


def _project_script(schema: dict, action: str, mode: str | None) -> None:
    """Reload may keep the existing source. Replacing it requires an explicit matching mode."""
    if mode:
        return
    if action == "configure":
        schema["oneOf"] = [
            {
                "properties": {"mode": {"const": "inline"}},
                "required": ["inline_script"],
                **_forbid_together("script_file"),
            },
            {
                "properties": {"mode": {"const": "file"}},
                "required": ["mode", "script_file"],
                **_forbid_together("inline_script"),
            },
        ]
    elif action == "reload":
        schema["allOf"] = [
            {"if": {"required": [field]}, "then": {"required": ["mode"], "properties": {"mode": {"const": kind}}}}
            for kind, field in (("inline", "inline_script"), ("file", "script_file"))
        ]


def _project_conditions(
    name: str, selectors: dict[str, str], schema: dict, required: set[str], catalog: dict[str, Tool] | None
) -> None:
    props = schema["properties"]
    action = selectors.get("action")
    changes = CHANGES.get(name)
    if name == "light_config" and action == "modify":
        changes = "intensity color"
    if changes:
        schema["anyOf"] = [{"required": [key]} for key in changes.split()]
    if name in ("set_joint_command", "set_joint_drive_config", "get_joint_state"):
        schema.update(_forbid_together("joint_names", "joint_indices"))
        for key in ("joint_names", "joint_indices"):
            props[key].update(minItems=1, uniqueItems=True)
        props["joint_indices"]["items"]["minimum"] = 0
    if name == "physics_body_config" and action == "configure":
        schema["allOf"] = [
            {
                "if": {"required": ["body_type"], "properties": {"body_type": {"const": "static"}}},
                "then": {"not": {"anyOf": [{"required": ["mass_kg"]}, {"required": ["density_kg_m3"]}]}},
            },
            {
                "if": {"required": ["collider_enabled"], "properties": {"collider_enabled": {"const": False}}},
                "then": _forbid_together("approximation"),
            },
        ]
    if name == "create_action_graph":
        schema["allOf"] = [_forbid_together("inline_script", "script_file")] + [
            _forbid_together(source, graph)
            for source in ("inline_script", "script_file")
            for graph in ("nodes", "connections")
        ]
    if name == "physics_joint" and "lower_limit" in props:
        schema["dependentRequired"] = {"lower_limit": ["upper_limit"], "upper_limit": ["lower_limit"]}
    if name == "physics_joint" and "local_rotation0" in props:
        for key in ("local_rotation0", "local_rotation1"):
            props[key]["not"] = {"const": [0, 0, 0, 0]}
    if name == "start_job" and "command_type" in selectors:
        _project_job(props, required, selectors["command_type"], catalog)
    if name == "apply_stage_batch":
        _project_batch(props["operations"]["items"])
    if name == "script_node_source":
        _project_script(schema, action, selectors.get("mode"))
    if name == "set_human_action" and action == "idle":
        schema.update(_forbid_together("facing_prim_path", "facing_position"))
    if name == "job_control" and action == "cancel":
        props["job_id"]["not"] = {"pattern": "^sdg-"}
    if name in ("capture_camera_output", "get_lidar_point_cloud"):
        for key, desc in (("output_type", "Capture channel."), ("return_mode", "Delivery format.")):
            if key in props:
                props[key]["description"] = desc
        if "output_path" in props:
            props["output_path"]["description"] = "Artifact only. An explicit path is unmanaged and has no handle."
        if (
            name == "capture_camera_output"
            and "image" in props["return_mode"]["enum"]
            and "return_mode" not in selectors
        ):
            schema["if"] = {"required": ["return_mode"], "properties": {"return_mode": {"const": "image"}}}
            schema["then"] = {"required": ["output_type"], "properties": {"output_type": {"const": "rgb"}}}
    if name == "create_object":
        props["size"]["description"] = "Absolute size in meters. Omit scale."
        props["scale"]["description"] = (
            "XYZ multipliers of native dimensions (2 m for most primitives, 1 m for Plane). Omit size."
        )
    if name == "create_lidar":
        props["min_range_m"]["description"] = "Minimum range in meters, strictly below max_range_m."
        props["max_range_m"]["description"] = "Maximum range in meters, strictly above min_range_m."
    if name == "material_binding" and action == "apply":
        props["material_purpose"]["description"] = "Auto infers physics or visual from the material schema."
    if name == "start_job":
        props["command_type"]["description"] = "Select a command to inspect its params."
    if name == "set_joint_command":
        props["mode"]["description"] = "Control mode for this update."


def project(tool: Tool, selectors: dict[str, str], *, catalog: dict[str, Tool] | None = None) -> Tool:
    """Return a fresh, closed schema and reject incompatible selector combinations."""
    name = tool.name
    options = choices(tool)
    for key, value in selectors.items():
        if not isinstance(value, str) or value not in options.get(key, ()):
            raise ValueError(f"{name}: invalid selector {key}")
    result = tool.model_copy(deep=True)
    schema = result.inputSchema
    props = schema["properties"]
    action = selectors.get("action", selectors.get("publisher_type"))
    required = set(schema.get("required", []))
    required.update(REQUIRED.get((name, action), "").split())
    _reduce(props, SPLITS.get(name, {}), action)
    if name == "material_definition":
        if "material_type" in selectors and action != "create":
            raise ValueError("material_type requires action=create")
        _reduce(props, MATERIAL_FIELDS, selectors.get("material_type"))
    if name == "physics_joint":
        if "joint_type" in selectors and action != "create":
            raise ValueError("joint_type requires action=create")
        if selectors.get("joint_type") == "fixed":
            for key in ("axis", "lower_limit", "upper_limit"):
                props.pop(key)
    if name == "script_node_source":
        mode = selectors.get("mode")
        if action == "configure":
            props["mode"]["default"] = "inline"
        if mode:
            _reduce(props, {"inline": "inline_script", "file": "script_file"}, mode)
            if action == "configure":
                required.add("inline_script" if mode == "inline" else "script_file")
    if name == "edit_composition_arc" and action in {"load", "unload"}:
        if selectors.get("arc_type", "payload") != "payload":
            raise ValueError("load and unload require a payload")
        options["arc_type"] = ["payload"]
    if name in ("capture_camera_output", "get_lidar_point_cloud"):
        mode = selectors.get("return_mode")
        if mode and mode != "artifact":
            props.pop("output_path", None)
        if mode and mode not in {"inline", "image"}:
            props.pop("inline_max_bytes", None)
        elif mode in {"inline", "image"}:
            low, high = LIMITS["inline_max_bytes"]
            props["inline_max_bytes"].update(minimum=low, maximum=high)
        if name == "capture_camera_output":
            if mode == "image":
                if selectors.get("output_type", "rgb") != "rgb":
                    raise ValueError("image mode requires RGB")
                options["output_type"] = ["rgb"]
                props["output_type"].pop("default", None)
                required.add("output_type")
            if selectors.get("output_type", "rgb") != "rgb":
                options["return_mode"] = ["metadata", "artifact", "inline"]
    if name == "material_binding" and action:
        props["material_purpose"] = {
            "type": "string",
            "description": "Choose the visual or physics material binding.",
            "enum": ["physics", "visual"] + (["auto"] if action == "apply" else []),
            "default": "physics" if action == "get" else "auto",
        }
    if name == "set_human_action" and action in ("target", "look_at"):
        schema["oneOf"] = [{"required": [k]} for k in ("target_position", "target_prim_path")]
    if name == "physics_body_config" and action == "configure":
        schema["anyOf"] = [{"required": [k]} for k in SPLITS[name][action].split()]
        schema["not"] = {"required": ["mass_kg", "density_kg_m3"]}
    if name in ("new_stage", "open_stage", "save_stage_as"):
        required.update(("scratch_stage", "scratch_root"))
        props["scratch_stage"] = {
            "type": "boolean",
            "const": True,
            "description": "Confirm this is a task-owned scratch stage.",
        }
    if name == "create_object":
        props.pop("color", None)  # Handler does not author this setting.
        props["object_type"]["description"] = "Cube, Sphere, Cylinder, Cone, Capsule, Plane, or Xform."
        schema["not"] = {"required": ["size", "scale"]}
    if name == "search_usd":
        props.pop("position", None)
        props.pop("scale", None)
    for key, prop in props.items():
        # A null restart destination explicitly selects the default save location.
        if name == "runtime_control" and key == "save_path":
            continue
        # Other progressive parameters accept omission, not null placeholders.
        if "anyOf" in prop:
            branches = [v for v in prop["anyOf"] if v.get("type") != "null"]
            if len(branches) == 1:
                prop.pop("anyOf")
                prop.update(branches[0])
            else:
                prop["anyOf"] = branches
        if prop.get("default", False) is None:
            prop.pop("default")
        if key in RANGES and not (name == "edit_action_graph" and key == "values"):
            prop.update(RANGES[key])
        if key in VECTORS:
            prop.update(minItems=VECTORS[key], maxItems=VECTORS[key])
        if key in ENUMS:
            prop["enum"] = ENUMS[key]
        if key in options:
            prop["enum"] = list(options[key])
        if key in selectors:
            prop["enum"] = [selectors[key]]
            if prop.get("default") != selectors[key]:
                required.add(key)
                prop.pop("default", None)
        if key in required:
            prop.pop("default", None)
            if prop.get("type") == "string":
                prop["minLength"] = 1
    result.description = operation_help(name, tool.description or "", selectors)
    result.annotations = annotations_for(name, selectors)
    annotate_inputs(name, schema, selectors)
    _project_conditions(name, selectors, schema, required, catalog)
    if not required.issubset(props):
        raise ValueError("Incompatible selector combination")
    schema["required"] = sorted(required)
    return result


def variants(tool: Tool) -> Iterator[dict[str, str]]:
    """Enumerate every finite action and subtype, including modes without a subtype."""
    opts = choices(tool)
    if not opts:
        yield {}
        return
    for values in product(*(values + [None] for values in opts.values())):
        candidate = {k: v for k, v in zip(opts, values) if v is not None}
        if "action" in opts and "action" not in candidate:
            continue
        if not candidate:
            continue
        if "material_type" in candidate or "joint_type" in candidate:
            if candidate.get("action") != "create":
                continue
        if candidate.get("action") in ("load", "unload") and candidate.get("arc_type") == "reference":
            continue
        if candidate.get("return_mode") == "image" and candidate.get("output_type", "rgb") != "rgb":
            continue
        yield candidate
