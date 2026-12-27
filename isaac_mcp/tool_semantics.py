"""MCP client guidance. Hints describe every allowed call in a view, never authorize one."""

from mcp.types import ToolAnnotations

from .disclosure.catalog import ALIASES, READ_ACTIONS, READS

# The legacy aliases have a fixed operation even when their parent is mixed.
_READ_ALIASES = frozenset(
    """
    get_semantic_labels get_typed_attribute get_physics_body get_collision_group
    get_physics_joint list_available_robots get_motion_status get_material
    get_material_binding get_sdg_job_status get_job_status
""".split()
)
# Network/asset resolution, arbitrary code or graph evaluation, files outside the
# managed store, and communication with other ROS nodes cross the local boundary.
_OPEN_WORLD = frozenset(
    """
    runtime_control load_environment open_stage save_stage_as edit_sublayer edit_composition_arc
    set_variant_selection apply_stage_batch list_nvidia_assets spawn_nvidia_asset
    import_urdf load_usd search_usd generate_3d robot_library create_robot
    compute_ik plan_joint_trajectory create_lidar get_lidar_point_cloud capture_camera_output
    create_action_graph edit_action_graph set_action_graph_enabled evaluate_action_graph
    action_graph_connection script_node_source create_ros2_publisher
    create_sdg_job start_sdg_job spawn_human start_job execute_script reload_script
    control_timeline step_simulation
""".split()
)
# Only creations restricted to new destinations can promise additive effects.
_ADDITIVE = frozenset("create_sdg_job create_collision_group create_physics_joint".split())


def annotations_for(name: str, selectors: dict | None = None) -> ToolAnnotations:
    canonical = ALIASES.get(name, name)
    selectors = selectors or {}
    action = selectors.get("action")
    # Match command_governance.attach_command_metadata for point clouds.
    local_cloud = canonical == "get_lidar_point_cloud" and selectors.get("return_mode") in {"metadata", "inline"}
    read_only = (
        canonical in READS
        or local_cloud
        or name in _READ_ALIASES
        or name == "discover_tools"
        or (canonical in READ_ACTIONS and action == READ_ACTIONS[canonical])
    )
    # USD Shade Material.Define may reuse an existing PBR prim. The physics
    # branch explicitly refuses an existing destination.
    additive = name in _ADDITIVE or (
        action == "create"
        and (
            canonical in {"collision_group", "physics_joint"}
            or (canonical == "material_definition" and selectors.get("material_type") == "physics")
        )
    )
    return ToolAnnotations(
        readOnlyHint=read_only,
        destructiveHint=not (read_only or additive),
        idempotentHint=read_only or name == "load_tools",
        openWorldHint=canonical in _OPEN_WORLD and not local_cloud,
    )


# Supply the same vocabulary to compatibility wrappers missing Args sections.
_FIELDS = {
    "save": "True saves the USD before restart. False discards unsaved edits.",
    "prim_path": "Absolute USD path of the target prim.",
    "root_path": "Absolute USD subtree root to search for publisher graphs.",
    "variant_set": "Existing USD variant set on this prim.",
    "selection": "Exact variant name in the selected set.",
    "attribute": "USD attribute name on this prim, including any namespace.",
    "type_name": "USD value type. An existing attribute must keep its type.",
    "value": "JSON value matching the declared USD type.",
    "custom": "Mark a newly authored USD attribute as custom.",
    "overwrite": "Allow replacing the value of an existing attribute.",
    "preview": "True validates the change without applying it. False requests execution.",
    "job_id": "Opaque job ID from creation or start. Keep the original job family.",
    "graph_path": "Absolute USD path of the Action Graph.",
    "topic_name": "ROS 2 topic name resolved in the node namespace.",
    "node_namespace": "ROS 2 namespace for relative topic names.",
    "domain_id": "DDS domain ID. Match the subscriber's domain.",
    "qos_profile": "ROS 2 QoS profile compatible with the subscriber.",
    "reset_on_stop": "Reset published simulation time when the timeline stops.",
    "target_prims": "Absolute USD paths of the frames to publish as TF.",
    "parent_prim": "Optional USD reference frame for the published transforms.",
    "static_publisher": "Publish fixed transforms using the static TF publisher.",
    "target_prim": "USD articulation root whose joint states will be published.",
    "camera_prim_path": "USD path of the existing Camera prim.",
    "render_product_path": "USD render product associated with the sensor.",
    "frame_id": "ROS 2 frame ID in the message header.",
    "camera_type": "Camera stream to publish on the selected topic.",
    "use_system_time": "Use system time instead of simulation time for message stamps.",
    "lidar_prim_path": "USD path of the existing lidar sensor.",
    "lidar_type": "Lidar stream to publish on the selected topic.",
    "source_attr": "Source node output attribute path in this graph.",
    "target_attr": "Destination node input attribute path in this graph.",
    "node_path": "USD path of the ScriptNode in this graph.",
    "mode": "Select inline Python or a script file.",
    "inline_script": "Python source for inline mode. Omit in file mode.",
    "script_file": "Local Python file for file mode. Omit in inline mode.",
}
CALL_FIELDS = {
    "command_id": "Trace ID.",
    "idempotency_key": "Retry key if supported.",
}
_COMMON = {
    "gravity": "Gravity vector [x, y, z] in m/s².",
    "mass_kg": "Positive mass in kg. Omit density_kg_m3.",
    "density_kg_m3": "Positive density in kg/m³. Omit mass_kg.",
    "restitution": "Unitless coefficient in [0, 1], from inelastic to elastic.",
    "static_friction": "Nonnegative, unitless. Must be at least dynamic_friction.",
    "dynamic_friction": "Nonnegative, unitless. Must not exceed static_friction.",
    "position_tolerance": "Maximum end-effector position error in meters.",
    "orientation_tolerance": "Maximum angular error in radians.",
    "seed_joint_positions": "Initial joint positions in model order, radians or meters.",
    "goal_joint_positions": "Goal in model joint order, radians or meters.",
    "start_joint_positions": "Start in model joint order, radians or meters.",
    "timeout_s": "Cooperative deadline in seconds, capped by extension policy.",
}
_UNITS = {"position": "rad or m", "velocity": "rad/s or m/s", "effort": "N·m or N"}


def annotate_inputs(name: str, schema: dict, selectors: dict | None = None) -> None:
    props = schema["properties"]
    for key, field in props.items():
        if key in _COMMON:
            field["description"] = _COMMON[key]
        elif not field.get("description") and key in _FIELDS:
            field["description"] = _FIELDS[key]
    if name == "set_joint_command":
        units = _UNITS.get((selectors or {}).get("mode"), "position rad or m, velocity rad/s or m/s, effort N·m or N")
        props["values"]["description"] = (
            f"One value per selected joint in order. Revolute then prismatic units are {units}."
        )
    if name == "set_joint_positions":
        props["joint_positions"]["description"] = (
            "One position per selected joint, in radians for revolute and meters for prismatic."
        )
    if name == "compute_ik":
        props["target_position"]["description"] = "End-effector target [x, y, z] in meters."
    if name == "light_config" and "rotation" in props:
        props["rotation"]["description"] = "XYZ Euler rotation in degrees."
    if "resolution" in props and "pixel" not in props["resolution"]["description"].lower():
        props["resolution"]["description"] = "Pixels. " + props["resolution"]["description"]
    for key in ("position", "target_position", "facing_position", "navmesh_volume_center", "patrol_points"):
        if key in props and name != "compute_ik":
            field = props[key]
            if "meter" not in field["description"].lower() and "stage units" not in field["description"].lower():
                field["description"] += " In stage units."
    if selectors and "action" in selectors:
        props["action"]["description"] = "Send this action with the call."


# Retain existing detail and safety notes when specializing the summary.
_SUMMARIES = {
    "create_camera": "Set up a camera for RGB or typed image capture. Verify resolution with get_camera_calibration.",
    "create_lidar": "Create a lidar for range sensing and point clouds. Inspect get_lidar_config before capture.",
    "collision_group": "Inspect or create a collision filter group. Creation writes collider_paths and filtering relationships.",
    "physics_joint": "Read a constraint or connect bodies. Creation requires body1 and joint_type and changes the stage.",
    "edit_sublayer": "Preview, insert or detach a root sublayer on a stopped timeline. Check the returned layer order.",
    "get_sdg_manifest": "Fetch a terminal SDG job's manifest and artifact handles. For live progress use the SDG job status.",
    "cancel_job": "Request cancellation by managed or motion job ID. Use cancel_sdg_job with preview for Replicator.",
    "modify_light": "Change supplied settings on an existing light. Use create_light for a new prim.",
    "create_collision_group": "Create a USD collision group from collider paths. Check membership and filter readback.",
    "connect_action_graph": "Preview or wire one node output to an input in the same graph.",
    "disconnect_action_graph": "Preview or remove one connection without deleting its nodes.",
    "evaluate_action_graph": "Request graph evaluation, which can run node code. Inspect get_action_graph_status for errors.",
    "delete_human": "Remove one MCP-owned human. Defaults to preview. Check delete_empty_group before removing the last member.",
    "set_human_behavior": "Configure ongoing navigation and avoidance behavior. Use an individual human action for a single destination.",
    "set_human_target": "Send a human to one reachable NavMesh destination by position or prim path.",
    "set_human_look_at": "Aim a human's gaze at one position or prim. A duration of zero holds the gaze indefinitely.",
    "set_human_idle": "Cancel the active action and request Idle, optionally facing one target.",
    "get_navmesh_status": "Inspect navigation mesh availability and bake status before assigning human destinations.",
    "get_replicator_status": "Check Replicator availability before creating an SDG job. Inspect individual jobs by ID.",
    "start_sdg_job": "Preview or asynchronously start a configured SDG job. Check job status before requesting its manifest.",
    "delete_sdg_job": "Preview or remove a terminal SDG job. Check delete_artifacts before deleting retained outputs.",
    "create_ros2_tf_publisher": "Preview or create a TF graph for a list of prim paths. Verify delivery with a matching ROS 2 subscriber.",
    "create_ros2_joint_state_publisher": "Preview or create a joint state graph for one articulation. Verify delivery with a matching ROS 2 subscriber.",
    "get_scene_info": "Read the active stage path, asset root and prim count. Use prim queries for individual objects.",
    "get_camera_calibration": "Read a camera's intrinsics, extrinsics, projection, resolution and units without capturing pixels.",
    "list_jobs": "List retained managed jobs with count and capacity. Query motion and SDG jobs separately by ID.",
    "execute_trajectory": "Start a planned trajectory by trajectory_id. Poll the returned motion job ID to confirm completion.",
    "get_action_graph_status": "Read enabled state, evaluation status and errors for one graph. Inspect graph topology separately.",
    "get_script_audit_log": "Read bounded script policy events and source hashes. Use get_isaac_logs for runtime output.",
    "cleanup_artifacts": "Permanently remove expired managed artifacts and report reclaimed capacity. Keep unexpired handles.",
    "get_ros2_status": "Inspect bridge, nodes, domain, distro and workflow count. Confirm delivery with a ROS 2 subscriber.",
    "play_simulation": "Start or resume continuous timeline playback. Use step_simulation for a fixed frame count.",
    "pause_simulation": "Pause playback at the current simulation time. Resume with play_simulation.",
    "get_motion_status": "Read progress and terminal status by motion job ID returned by execute_trajectory.",
    "get_physics_joint": "Read constraint bodies, frames, axis, limits and units. Use get_joint_state for measured motion.",
    "get_human": "Inspect one human by absolute prim path. Use list_humans to find paths.",
    "get_sdg_job_status": "Read Replicator progress, lifecycle and cleanup by job ID. Use get_sdg_manifest for completed outputs.",
}


def describe(name: str, original: str, selectors: dict | None = None) -> str:
    if selectors:
        from .disclosure.guidance import operation_help

        return operation_help(name, original, selectors)
    if name == "get_capabilities":
        return "Check live versions, backend support and limits, even during stage startup."
    if name == "get_runtime_status":
        return "Inspect local supervisor health, restarts and redacted crash logs even when the extension is offline."
    if name == "get_simulation_state":
        return "Read timeline state, time and physics dt. step_simulation works without playback."
    if name in _SUMMARIES:
        _, separator, detail = original.partition("\n")
        return _SUMMARIES[name] + separator + detail
    return original
