"""Progressive-only guidance for the definitions users can actually see.

The group summary or the selected operation is sent, never both. Keep examples
and tutorials out of tools/list. A narrowed operation must retain its own safety
conditions even when the client never requested the parent group.
"""

from __future__ import annotations

_GROUPS = {
    "runtime_control": "Restart Isaac Sim while stopped. End the current session without automatically reopening the saved stage. Check get_capabilities for a new PID and stage_available before continuing.",
    "get_capabilities": "Check live versions and backend support, even during startup. Use full for limits and commands, get_runtime_status for process health.",
    "get_scene_info": "Read stage path, asset root and prim count. For one Prim use query_prim. For layers use get_stage_composition.",
    "get_simulation_state": "Read timeline state, time and physics dt in seconds before or after stepping. For process health use get_runtime_status. Step without play.",
    "clear_scene": "Clear the scene, retaining the default light. Set keep_environment or keep_physics to preserve those prims. For one object use delete_object.",
    "create_object": "Create geometry or an Xform node. Use size in meters OR scale multipliers, never both. Geometry gets collision. physics_enabled adds a rigid body. Check data.prim_path and measured bounds when available. Use clone_object to copy.",
    "delete_object": "Remove the target Prim and its subtree. Inspect it first with query_prim. Prefer delete_sensor for Camera or LiDAR teardown. Verify absence afterwards.",
    "transform_object": "Move, rotate or rescale an existing Prim directly. Supply at least one transform component. Read the pose with query_prim. Use joint commands for driven motion.",
    "clone_object": "Duplicate source_path at a new target_path. Check the destination is unused first. Inspect the copy with query_prim before modifying it.",
    "list_environments": "Find environment names on the asset server without loading them. Pass a match to load_environment to add it to the current stage.",
    "get_stage_composition": "Inspect layer order, references, payloads, variants, semantics and metadata before or after composition edits. For a stage summary use get_scene_info.",
    "edit_composition_arc": "Preview by default. Add a reference or payload from asset_path, clear all arcs of one type on a Prim, or load/unload an existing payload. Stop the timeline first.",
    "set_variant_selection": "On a stopped timeline preview a known USD variant to check readback.available and the current selection. Set preview=false to switch. Verify the result with get_stage_composition.",
    "apply_stage_batch": "Preview up to 100 ordered USD edits while stopped. Prefer a dedicated tool for one edit. To apply, preflight then send the exact batch with preview=false. Check data.operations and readback.rolled_back on failure.",
    "semantic_labels": "Read a Prim's semantic taxonomies or preview changes to one taxonomy. Set needs taxonomy and labels. Inspect existing values before overwriting.",
    "create_physics_scene": "Create a physics scene and add missing ground. Check floors and get_physics_params first. To change existing gravity, time step or GPU dynamics use set_physics_params.",
    "set_physics_params": "While stopped, change only the supplied gravity, time_step or gpu_enabled settings. Use 1 / integer Hz. Check readback. On failure inspect rollback_succeeded. If partial, query get_physics_params before retrying.",
    "physics_body_config": "Read body and collider settings or configure one or more while stopped. No preview. Omitted settings persist. Verify readback. Use mass_kg OR density_kg_m3. To switch, explicitly include body_type and collider_enabled.",
    "collision_group": "Read or create USD collision filters between groups of existing colliders. Create writes membership and filtering relationships while stopped. Use physics_body_config for a single collider.",
    "physics_joint": "Inspect or create a USD constraint between bodies or to the world. Create needs body1 and joint_type. Use get_joint_state for measured articulation motion.",
    "material_definition": "Read a material by material_path or create PBR appearance (default) or physics contact properties. To attach it use material_binding.",
    "material_binding": "Inspect or replace a Prim's material binding. Apply defaults to auto and needs an existing material. Stop before physics edits. Get defaults to physics, so request visual to verify PBR. Use material_definition to create materials.",
    "light_config": "Create a USD light (default intensity 1000) or modify intensity or color at an existing prim_path. Verify the light with query_prim.",
    "control_timeline": "Run continuously, pause to retain time or stop to reset to spawn state. Check get_simulation_state. Use step_simulation for exact frame counts.",
    "step_simulation": "Advance num_steps physics frames while paused or stopped. Playing is rejected. Initialization can move bodies before counting. Use observe_prims or observe_joints to compare post-step prim_states or joint_states across calls.",
    "import_urdf": "Import robot links and joints from a URDF file into the current scene. Verify the resulting path with get_robot_info. For a USD asset use load_usd.",
    "load_usd": "Add a USD URL or file to the current stage. Inspect the resulting prim_path with query_prim. To replace the stage use open_stage. For URDF use import_urdf.",
    "search_usd": "Search NVIDIA assets and immediately load the best match into the current scene. Inspect the returned URL and Prim. To browse the curated catalog without loading use list_nvidia_assets.",
    "generate_3d": "Send text_prompt or image_url to Beaver3D for generation and scene loading. Check provider readiness and verify the resulting Prim separately. Use load_usd for an existing asset.",
    "robot_library": "List cached asset server models in data.robots to choose a robot_type for create_robot. Refresh rescans assets and replaces the cache, returning robot_count. Use query_prim for scene instances.",
    "get_robot_info": "Inspect joint names in DOF order, types, limits and units after robot creation. Unbounded limits use signed Infinity strings. Check before numeric comparisons. For measured motion use get_joint_state.",
    "set_joint_command": "Command positions, velocities or one update of effort. Renew effort each update. Use names OR indices and one value per selected joint in order. Invalid selections apply nothing. Verify with get_joint_state.",
    "set_joint_drive_config": "Tune drives on a stopped timeline. Change at least one gain, limit or drive type. Use finite nonnegative SI values, per radian for revolute gains. Verify with get_joint_config. Apply failures trigger rollback. For gripper motion use control_gripper.",
    "control_gripper": "Command a profiled gripper to open, close or set_width in meters. Choose presets with list_controller_profiles. Check measured opening separately. For gains use set_joint_drive_config.",
    "control_mobile_base_velocity": "Drive the mobile base at prim_path using its wheel profile. Set needs forward_mps. Nonzero commands require playback. Stop zeros wheel targets. Verify actual motion separately.",
    "motion_job": "Track or cancel the motion job from execute_trajectory. Cancellation holds the last command. For cross-domain job lookup use job_control.",
    "capture_camera_output": "Capture RTX depth by default. Choose metadata, bounded inline data, a file or RGB image. Omit output_path for a managed handle. Custom paths are unmanaged. Image mode requires explicit output_type=rgb.",
    "create_lidar": "Create a range sensor with min_range_m below max_range_m. Check get_lidar_config before requesting a point cloud. A new sensor may have no frame yet.",
    "get_lidar_config": "Read effective LiDAR FOV, resolution, rate, range and USD settings. For frame data or readiness use get_lidar_point_cloud.",
    "get_lidar_point_cloud": "Read a LiDAR frame and point_count. Choose metadata, inline NPZ or artifact (default). Artifact writes a file. Omit output_path for a managed handle. Explicit paths return null handles. On LIDAR_FRAME_NOT_READY check sensor readiness before retrying.",
    "delete_sensor": "Use for Camera and LiDAR instead of generic deletion. Release sensor resources, remove the Prim and verify it remains absent.",
    "delete_artifact": "Permanently delete one managed artifact by opaque handle. Stop using the handle after deletion. Use cleanup_artifacts to reclaim expired items.",
    "create_action_graph": "Build a new OmniGraph with nodes, values and connections. Use a trusted inline_script or script_file for ScriptNodes under the script policy. Inspect wiring with query_action_graph. Edit existing graphs separately.",
    "edit_action_graph": "Update attr/value entries or add source/target pairs to an existing graph while stopped. For one edge use action_graph_connection. Verify counts with query_action_graph. On edit failure check readback.rolled_back.",
    "evaluate_action_graph": "Request evaluation of an existing graph. This can execute node code. For inspection only or to check errors afterwards use get_action_graph_status.",
    "query_action_graph": "List graph paths below a root or get nodes and wiring by graph_path. Request script source only when authorized. Check execution errors with get_action_graph_status.",
    "action_graph_connection": "Preview connecting or disconnecting a single edge on an existing graph. Supply source and target attributes. Use create_action_graph for a new graph.",
    "script_node_source": "Preview ScriptNode configuration or reload. Configure requires the selected source (default inline). Reload without a replacement reuses existing source. Check script policy first.",
    "get_ros2_status": "Check ROS 2 bridge prerequisites, nodes, domain and workflow count. A ready bridge does not prove delivery. Verify with a matching subscriber.",
    "list_ros2_workflows": "Find MCP-owned ROS 2 publisher graphs below a USD root before removal. Use query_action_graph to list other graphs.",
    "create_ros2_publisher": "Create a ROS 2 publisher graph while stopped. Preview by default, then set preview=false to write. Except for clock, specify the source and graph_path. Test with a subscriber during playback.",
    "get_replicator_status": "Check Replicator availability and writer activity before scheduling SDG. Resolve prerequisites first. For one job use sdg_job_control.",
    "create_sdg_job": "Preview or configure a bounded manual-trigger BasicWriter job with typed transform or light randomizers. Creation does not start capture. Pass the job ID to start_sdg_job.",
    "sdg_job_control": "Check SDG progress or preview/request Replicator cancellation here. Wait for cleanup at a safe point. Use get_sdg_manifest for completed outputs.",
    "spawn_human": "Spawn SimReady humans in the current paused or stopped stage. Requires IRA and NavMesh. Patrol needs nonempty XYZ patrol_points. Baking may take 2000 updates. Check created_prim_paths and partial NavMesh changes before retrying.",
    "query_human": "List human paths and behavior summaries, or inspect one character by human_path before changing its behavior.",
    "set_human_behavior": "Update at least one navigation or avoidance setting for a human. Preview is the default. Send preview=false to apply and verify with query_human. For a single movement, gaze or idle task use set_human_action.",
    "set_human_action": "Preview one task. For target or look_at supply one position or target Prim. Only look_at accepts duration_seconds. Idle accepts at most one facing target. Send preview=false to issue. For settings use set_human_behavior.",
    "start_job": "Run an eligible asset or sensor command asynchronously. Select command_type to inspect params. Use job_control with the returned ID. For motion or SDG use execute_trajectory or start_sdg_job.",
    "list_jobs": "List retained managed jobs with count and capacity. To inspect a motion or SDG job by ID use job_control instead.",
    "job_control": "Read a managed, motion or SDG job by ID. Cancel only managed or motion jobs here. For SDG cancellation use sdg_job_control with preview.",
    "get_script_policy": "Check restrictions before execute_script or reload_script without exposing source or credentials. For prior decisions use get_script_audit_log.",
    "execute_script": "Run trusted Python only when no named tool covers the operation. Check get_script_policy. Execution is audited, bounded and cooperatively timed. Background work needs dual opt-in. Stop timeline before controlling an articulation driven by a graph to avoid silent loss of control. For controllers use reload_script.",
    "reload_script": "Check get_script_policy before reloading trusted Python. Adds the parent to sys.path. Recompiles referencing ScriptNodes first. Otherwise imports or reloads module_name if supplied, or runs the file. For one node use script_node_source.",
}

_ACTIONS = {
    ("query_prim", "get"): "Inspect one existing Prim by absolute path. To find paths use list.",
    ("query_prim", "list"): "List a subtree with an optional type filter. Use get for one returned path.",
    ("edit_sublayer", "add"): "Preview or insert a root sublayer at an index on a stopped timeline. Check layer order.",
    (
        "edit_sublayer",
        "remove",
    ): "Preview or detach a root sublayer by path on a stopped timeline. Check remaining layer order.",
    (
        "edit_composition_arc",
        "clear",
    ): "Preview removal of ALL arcs of the selected type on this Prim. Use unload instead to retain a payload arc. Stop the timeline first.",
    (
        "edit_composition_arc",
        "load",
    ): "Preview loading an existing payload on a stopped timeline. Use add to author a new arc. Check the loaded state after applying.",
    (
        "edit_composition_arc",
        "unload",
    ): "Preview unloading the payload while retaining its arc. Stop the timeline first. Use clear only to remove all arcs of that type.",
    (
        "semantic_labels",
        "get",
    ): "Inspect semantic annotations on one existing Prim before overwriting or after set. Read data.labels for taxonomy records. An empty list means no authored labels. Use capture_camera_output for segmentation pixels.",
    (
        "semantic_labels",
        "set",
    ): "Preview labels for one taxonomy on a stopped timeline. Check overwrite before applying and use get to verify that taxonomy.",
    (
        "typed_attribute",
        "get",
    ): "Inspect a named USD attribute on one Prim before a typed edit. Read its value, type_name and authored state. For a Prim overview use query_prim.",
    (
        "typed_attribute",
        "set",
    ): "Preview an explicitly typed USD value on a stopped timeline. Existing attributes must keep their type. Use get to verify.",
    (
        "physics_body_config",
        "get",
    ): "Read authored body, collider and mass settings in data before or after configuration. For measured velocities use get_physics_state.",
    (
        "physics_body_config",
        "configure",
    ): "Write supplied settings on a stopped timeline. No preview. Preserve omitted body and collider settings. Choose mass_kg OR density_kg_m3. To switch, also pass body_type and collider_enabled.",
    (
        "physics_joint",
        "get",
    ): "Read constraint bodies, frames, axis, limits and units. Use get_joint_state for measured motion.",
    (
        "collision_group",
        "get",
    ): "Inspect the USD collision group at group_path. Read data.collider_paths for members and filtered_group_paths for filters before changing relationships or testing contacts. For body settings use physics_body_config.",
    (
        "collision_group",
        "create",
    ): "Create a USD collision group at a new group_path while stopped. Supply existing collider_paths as members and filtered_group_paths for pair filtering. Check inversion and merge settings. Verify membership with get.",
    (
        "material_definition",
        "get",
    ): "Read parameters of a material by path. For an object's effective material first use material_binding with get.",
    (
        "material_binding",
        "apply",
    ): "Apply material_path to target_prim_path, replacing the binding for that purpose. Auto selects physics for contact materials and visual for PBR. Stop before physics edits. Verify via get with the same purpose.",
    (
        "material_binding",
        "get",
    ): "Read the effective binding on a Prim. Defaults to physics. Choose visual for PBR, then use material_definition to inspect the material.",
    (
        "light_config",
        "create",
    ): "Add a USD light at a new path. Default intensity is 1000. Use modify for an existing light. Inspect the resulting path with query_prim.",
    (
        "light_config",
        "modify",
    ): "Update an existing light in place. Supply intensity, color or both. Other properties stay unchanged. Check with query_prim.",
    (
        "control_timeline",
        "play",
    ): "Start or resume continuous playback. Use step_simulation for a fixed frame count. Verify with get_simulation_state.",
    (
        "control_timeline",
        "pause",
    ): "Pause continuous simulation without resetting time or poses. Use before step_simulation for controlled steps. Check get_simulation_state before resuming with play. Use stop to reset.",
    (
        "control_timeline",
        "stop",
    ): "Stop and reset to spawn state. Use pause to preserve time. Check get_simulation_state before further edits.",
    (
        "robot_library",
        "list",
    ): "List cached robot models to choose a robot_type for create_robot. Use refresh to rescan.",
    (
        "robot_library",
        "refresh",
    ): "Rescan assets when robot models change. This updates the discovery cache. Call list to check available models.",
    (
        "control_gripper",
        "set_width",
    ): "Command an opening in meters using a profile from list_controller_profiles. Check measured joints separately from the commanded width.",
    (
        "control_mobile_base_velocity",
        "set",
    ): "Drive the profiled base in m/s and rad/s during playback. Select via list_controller_profiles. Verify measured motion and use stop to zero wheel targets.",
    (
        "control_mobile_base_velocity",
        "stop",
    ): "Zero the profiled wheel targets. Verify measured joint and chassis velocities before assuming the base has stopped.",
    (
        "motion_job",
        "get",
    ): "Check progress or terminal state using the job ID returned by execute_trajectory. For other job types use job_control.",
    (
        "motion_job",
        "cancel",
    ): "Request motion cancellation and hold the last commanded position. Poll get for the terminal state and check actual motion separately.",
    (
        "query_action_graph",
        "list",
    ): "Find graph paths under a USD root. Check include_disabled when looking for inactive graphs. Use get for wiring.",
    (
        "query_action_graph",
        "get",
    ): "Inspect nodes and wiring. Request source only when authorized. For evaluation errors use get_action_graph_status.",
    (
        "action_graph_connection",
        "connect",
    ): "Preview one output-to-input edge between existing nodes on the same graph. For new graphs use create_action_graph. Check wiring with query_action_graph.",
    (
        "action_graph_connection",
        "disconnect",
    ): "Preview removal of a single edge by exact endpoints. This preserves its nodes. Verify wiring with query_action_graph.",
    (
        "sdg_job_control",
        "get",
    ): "Read Replicator progress and cleanup by job ID. Use get_sdg_manifest for completed outputs.",
    (
        "sdg_job_control",
        "cancel",
    ): "Preview cancellation of an SDG job. To request it send preview=false. Check get for terminal state and cleanup at a safe point.",
    (
        "query_human",
        "list",
    ): "Find character paths and behavior summaries under a root. Check include_external before choosing an owned human for editing.",
    (
        "query_human",
        "get",
    ): "Inspect one simulated human by human_path from query_human list. Check ownership and behavior_agent_ready before commanding it. When available, data.human.runtime shows the current agent state.",
    (
        "set_human_action",
        "target",
    ): "Direct one human to a NavMesh destination. Default preview validates the plan. Set preview=false to issue a movement task to target_position or target_prim_path. Use query_human to check arrival.",
    (
        "set_human_action",
        "look_at",
    ): "Set one human's gaze toward target_position or target_prim_path without moving the character. Default preview checks the plan. Set preview=false to issue the gaze task. Zero duration holds indefinitely.",
    (
        "set_human_action",
        "idle",
    ): "Cancel a human's current action and enter Idle. Default preview validates only. Set preview=false to apply. Optionally choose one facing position or Prim and verify with query_human.",
    (
        "job_control",
        "get",
    ): "Read managed, motion or SDG progress and terminal state by ID without restarting work. For SDG outputs use get_sdg_manifest.",
    (
        "job_control",
        "cancel",
    ): "Cancel a managed or motion job. Check terminal status with get. Use sdg_job_control to preview or cancel Replicator work.",
}

_PUBLISH = {
    "clock": "Publish simulation time during playback. Check reset_on_stop before restarting the timeline.",
    "tf": "Publish transforms for target_prims relative to the selected parent. Check frame IDs and static mode.",
    "joint_state": "Publish joint states from one articulation at target_prim. Check names and timestamps.",
    "camera": "Publish a camera stream from camera_prim_path. Check the render product, frame ID and time source.",
    "lidar": "Publish LiDAR data from lidar_prim_path. Check the render product, frame ID and time source.",
}

_CAMERA = {
    "depth": "Capture depth for range analysis. Check units before interpreting values.",
    "distance_to_image_plane": "Capture distance to the camera's image plane for projection-based depth analysis.",
    "normals": "Capture per-pixel normals from an RTX camera for orientation analysis. Capture may initialize an annotator. Check frame readiness and coordinate space.",
    "motion_vectors": "Capture motion vectors for inter-frame motion analysis. Check frame timing.",
    "rgb": "Capture RGB pixels for visual inspection. For intrinsics use get_camera_calibration.",
    "semantic_segmentation": "Capture per-pixel semantic classes. Use instance segmentation to separate objects of one class.",
    "instance_segmentation": "Capture object instances separately within a semantic class. Check the ID mapping.",
    "instance_id_segmentation": "Capture per-pixel instance IDs for object association. Check the ID mapping before matching Prims.",
}


def _capture(name: str, selectors: dict[str, str]) -> str:
    mode = selectors.get("return_mode")
    kind = selectors.get("output_type")
    if name == "get_lidar_point_cloud":
        purpose = "Read one LiDAR frame. Creation does not guarantee data. On LIDAR_FRAME_NOT_READY check simulation and sensor readiness before a bounded retry."
    else:
        purpose = _CAMERA.get(kind, "Capture an RTX camera frame.")
    delivery = {
        "metadata": "Use metadata for frame checks only. Request an artifact for the actual data.",
        "artifact": "Omit output_path for a managed handle usable with read_artifact. An explicit path writes an unmanaged file and returns a null handle.",
        "inline": "Use bounded inline JSON for small payloads. Check inline_max_bytes or choose artifact for larger frames.",
        "image": "Send output_type=rgb explicitly for a separate PNG ImageContent block. Use artifact if the client cannot display it.",
    }
    if mode:
        return purpose + " " + delivery[mode]
    choices = (
        "Default artifact is managed unless output_path is set. Use metadata to inspect or inline for small frames."
    )
    if kind == "rgb":
        choices += " Use image for PNG display."
    return purpose + " " + choices


def operation_help(name: str, original: str, selectors: dict[str, str]) -> str:
    """Resolve only the visible action. Keep unknown cases on the original safe summary."""
    if not selectors:
        return _GROUPS.get(name, original)
    action = selectors.get("action")
    if name in ("capture_camera_output", "get_lidar_point_cloud"):
        return _capture(name, selectors)
    if name == "create_ros2_publisher":
        return (
            "Create a ROS 2 publisher graph on a stopped timeline. Preview validates only by default. Set preview=false to write the graph. "
            + _PUBLISH[selectors["publisher_type"]]
            + " Verify with a matching subscriber during playback."
        )
    if name == "control_gripper" and action in ("open", "close"):
        return f"Command the {action} preset from list_controller_profiles. Use set_width for a specific opening. Verify measured fingers separately from target readback."
    if name == "set_joint_command":
        mode = selectors["mode"]
        duration = (
            "Effort lasts one simulation update. Renew each update for continuous effort. " if mode == "effort" else ""
        )
        return f"Apply {mode} targets in selected joint order. {duration}Send one value per selected joint. Use names OR indices. Verify measured joints with get_joint_state."
    if name == "start_job":
        command = selectors["command_type"]
        return f"Schedule {command} as background work. Inspect params first. Track the returned ID with job_control. No nested preview or native image."
    if name == "script_node_source":
        if action == "reload":
            return "Preview a reload of existing ScriptNode code. To replace source specify mode with its matching source. Check script policy before applying."
        return "Preview ScriptNode configuration under the script policy. Supply source matching the selected mode. For existing source use reload."
    if name == "edit_composition_arc" and action == "add":
        arc = selectors.get("arc_type")
        what = {"reference": "a reference to external content", "payload": "a loadable payload"}.get(
            arc, "a reference or loadable payload"
        )
        return f"Preview adding {what} on a stopped timeline. Use asset_path for the source and prim_path for the receiver. Use load for an existing payload. Verify with get_stage_composition."
    if name == "material_definition" and action == "create":
        kind = selectors.get("material_type")
        purpose = {
            "pbr": "Create a PBR material for visual appearance.",
            "physics": "Create a contact material at an unused path on a stopped timeline. Keep dynamic_friction <= static_friction.",
        }.get(kind, "Create a PBR (default) or physics material. Stop the timeline for physics.")
        return purpose + " Bind the returned path separately with material_binding."
    if name == "physics_joint" and action == "create":
        kind = selectors.get("joint_type")
        limits = {
            "fixed": "Fixed joints have no axis or limits.",
            "revolute": "Supply ordered angular limits together.",
            "prismatic": "Supply ordered linear limits together.",
        }.get(kind, "For movable joints supply both limits or neither.")
        return f"On a stopped timeline connect bodies or anchor body1 to the world. Use local frames and nonzero quaternions. {limits} Verify with get."
    return _ACTIONS.get((name, action), original.splitlines()[0])
