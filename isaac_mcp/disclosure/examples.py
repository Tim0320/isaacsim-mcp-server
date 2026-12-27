"""Build illustrative MCP calls from the selected operation, without touching Kit."""

from __future__ import annotations

from copy import deepcopy

from mcp.types import Tool

from .catalog import CORE, PRIMARY, requires_plan
from .plan import PATHS
from .schemas import choices, project

# Illustrations only. Never take an identifier, script, path or value from search text.
_SAMPLES = {
    "save": True,
    "path": "D:/Example/scene.usda",
    "scratch_root": "D:/Example",
    "layer_path": "layer.usda",
    "asset_path": "asset.usda",
    "urdf_path": "D:/Example/robot.urdf",
    "usd_url": "D:/Example/model.usd",
    "file_path": "D:/Example/example.py",
    "script_file": "D:/Example/example.py",
    "code": "print('example')",
    "inline_script": "def compute(db): return True",
    "annotations": ["rgb"],
    "profile": "<controller_profile>",
    "frame_count": 1,
    "operations": [
        {"operation": "set_semantics", "prim_path": "/World/Example", "taxonomy": "class", "labels": ["box"]}
    ],
    "labels": ["box"],
    "taxonomy": "class",
    "type_name": "string",
    "attribute": "userProperties:example",
    "value": "example",
    "target_position": [0.5, 0, 0.5],
    "goal_joint_positions": [0.0],
    "width_m": 0.02,
    "forward_mps": 0.1,
    "enabled": True,
    "values": [0.0],
    "collider_paths": ["/World/Example"],
    "target_prims": ["/World/Example"],
    "target_path": "/World/ExampleCopy",
    "material_path": "/World/Looks/Example",
    "joint_path": "/World/ExampleJoint",
    "graph_path": "/World/ExampleGraph",
    "node_path": "/World/ExampleGraph/ScriptNode",
    "source_attr": "Source.outputs:value",
    "target_attr": "Target.inputs:value",
    "camera_prim_path": "/World/Camera",
    "lidar_prim_path": "/World/Lidar",
    "position": [0, 0, 1],
    "rotation": [0, 0, 90],
    "scale": [1, 1, 1],
    "gravity": [0, 0, -9.81],
    "stiffness": 100.0,
    "damping": 1.0,
    "connections": [["Source.outputs:value", "Target.inputs:value"]],
    "color": [1, 1, 1],
    "body_type": "dynamic",
    "intensity": 1000.0,
    "text_prompt": "a wooden crate",
}


def _sample(key: str, field: dict):
    if "const" in field:
        return field["const"]
    if "enum" in field:
        return field["enum"][0]
    if key == "params":
        return {k: _sample(k, field["properties"][k]) for k in field["required"]}
    if key in _SAMPLES:
        return deepcopy(_SAMPLES[key])
    return "/World/Example" if key in PATHS else f"<{key}>"


def _arguments(catalog: dict[str, Tool], name: str, selectors: dict, words: frozenset[str]) -> dict:
    args = dict(selectors)
    tool = catalog[name]
    if name == "edit_composition_arc" and args.get("action") in {"load", "unload"}:
        args["arc_type"] = "payload"
    # A broad search may have multiple valid operations. Prefer inspection
    # when available, and expose the other choices separately from the example.
    for key, options in choices(tool).items():
        if key in args or key not in tool.inputSchema.get("required", ()):
            continue
        args[key] = next((v for v in ("list", "get") if v in options), options[0])
    if name == "script_node_source" and args.get("action") == "configure":
        args.setdefault("mode", "inline")
    if name == "capture_camera_output" and args.get("return_mode") == "image":
        args.setdefault("output_type", "rgb")
    schema = project(tool, args, catalog=catalog).inputSchema
    props = schema["properties"]
    for key in schema["required"]:
        if key not in args:
            args[key] = _sample(key, props[key])
    if "anyOf" in schema and not any(set(opt["required"]) <= args.keys() for opt in schema["anyOf"]):
        alternatives = [opt["required"][0] for opt in schema["anyOf"]]
        key = next((k for k in alternatives if k in words), alternatives[0])
        args[key] = _sample(key, props[key])
    if name == "runtime_control":
        args["save_path"] = None
    elif name == "capture_camera_output":
        args.setdefault("output_type", "rgb")
        args.setdefault("return_mode", "image" if args["output_type"] == "rgb" else "artifact")
        args["prim_path"] = props["prim_path"]["default"]
    elif name == "set_human_action" and args["action"] in {"target", "look_at"}:
        args["target_position"] = [1, 0, 0]
    elif name == "create_object":
        args["object_type"] = next(
            (v for v in ("Sphere", "Cylinder", "Capsule", "Plane", "Cone", "Xform") if v.lower() in words), "Cube"
        )
    elif name == "physics_body_config" and args["action"] == "configure":
        if "mass" in words:
            args["mass_kg"] = 5.0
        elif "density" in words:
            args["density_kg_m3"] = 1000.0
        if "collider" in words or "collision" in words:
            args["collider_enabled"] = True
    elif name == "material_definition" and args["action"] == "create" and args.get("material_type") == "physics":
        if "restitution" in words:
            args["restitution"] = 0.5
        if "friction" in words:
            args.update(static_friction=0.6, dynamic_friction=0.5)
    elif name == "edit_action_graph" and "values" in args:
        args["values"] = [{"attr": "Example.inputs:value", "value": 1}]
    if "preview" in props:
        args["preview"] = True
    return args


def example_for(catalog: dict[str, Tool], name: str, selectors: dict, words: frozenset[str]) -> dict:
    args = _arguments(catalog, name, selectors, words)
    call = {"name": name, "arguments": args}
    match = {"group": PRIMARY[name], "name": name, "selectors": selectors}
    alternatives = {
        k: v
        for k, v in choices(catalog[name]).items()
        if k not in selectors and len(v) > 1 and k in {"action", "publisher_type", "mode", "command_type"}
    }
    if alternatives:
        match["choices"] = alternatives
    if requires_plan(name, args):
        match["prepare"] = {"name": "preflight_plan", "arguments": {"steps": [call]}}
    elif name not in CORE:
        target = {"name": name, "selectors": selectors}
        match["prepare"] = {"name": "load_tools", "arguments": {"tools": [target]}}
    match["example"] = call
    return match
