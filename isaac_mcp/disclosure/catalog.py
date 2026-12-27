"""One primary group for each canonical tool. Derive all migration aliases from the real map."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

from isaac_mcp.tool_profiles import CONSOLIDATED_REPLACEMENTS

# Classify by user intent. Never infer safety or grouping from a verb prefix.
GROUPS = {
    "core": (
        "Connection, scene and timeline inspection",
        "get_capabilities get_runtime_status get_scene_info get_simulation_state query_prim",
    ),
    "stage": (
        "Stage files, environments, layers and USD composition",
        "clear_scene list_environments load_environment new_stage open_stage save_stage_as get_stage_composition "
        "edit_sublayer edit_composition_arc set_variant_selection apply_stage_batch semantic_labels typed_attribute",
    ),
    "geometry": (
        "Create, transform, clone and delete primitives",
        "create_object delete_object transform_object clone_object",
    ),
    "physics": (
        "Bodies, collisions, constraints, solver and physical state",
        "create_physics_scene set_physics_params get_physics_params get_physics_state physics_body_config collision_group physics_joint",
    ),
    "materials": ("Visual and physics materials and bindings", "material_definition material_binding"),
    "lighting": ("Create and adjust lights", "light_config"),
    "timeline": ("Playback and simulation stepping", "control_timeline step_simulation"),
    "assets": (
        "Import, search, generate and spawn assets",
        "list_nvidia_assets spawn_nvidia_asset import_urdf load_usd search_usd generate_3d",
    ),
    "robot": (
        "Robot library, instances, joints, drives and controllers",
        "robot_library create_robot get_robot_info get_joint_state set_joint_command set_joint_drive_config get_joint_config "
        "list_controller_profiles control_gripper control_mobile_base_velocity",
    ),
    "motion": (
        "Kinematics, trajectory planning and execution",
        "compute_ik plan_joint_trajectory execute_trajectory motion_job",
    ),
    "sensors": (
        "Camera, lidar, sensor removal and capture",
        "create_camera capture_camera_output get_camera_calibration create_lidar get_lidar_config get_lidar_point_cloud delete_sensor",
    ),
    "artifacts": (
        "Inspect, read and remove output artifacts",
        "get_artifact_info read_artifact delete_artifact cleanup_artifacts",
    ),
    "graphs": (
        "Action Graph nodes, connections, evaluation and ScriptNode sources",
        "create_action_graph edit_action_graph delete_action_graph set_action_graph_enabled get_action_graph_status "
        "evaluate_action_graph query_action_graph action_graph_connection script_node_source",
    ),
    "ros2": (
        "ROS 2 status, publishers and workflows",
        "get_ros2_status list_ros2_workflows delete_ros2_workflow create_ros2_publisher",
    ),
    "sdg": (
        "Replicator and synthetic data jobs",
        "get_replicator_status create_sdg_job start_sdg_job get_sdg_manifest delete_sdg_job sdg_job_control",
    ),
    "humans": (
        "People, behavior, navigation and NavMesh",
        "spawn_human delete_human set_human_behavior get_navmesh_status bake_navmesh query_human set_human_action",
    ),
    "jobs": ("Managed background jobs", "start_job list_jobs job_control"),
    "diagnostics": (
        "Runtime restart, logs and script policy audit",
        "runtime_control get_isaac_logs get_script_policy get_script_audit_log",
    ),
    "scripts": ("Trusted Python execution under extension policy", "execute_script reload_script"),
}
MEMBERS = {group: tuple(names.split()) for group, (_, names) in GROUPS.items()}
CORE = MEMBERS["core"]
PRIMARY = {name: group for group, names in MEMBERS.items() for name in names}
ALIASES = {alias: name for name, aliases in CONSOLIDATED_REPLACEMENTS.items() for alias in aliases}

# Only these operations may run without a plan. Sensor warm-up, artifact reads
# that may expire data, script execution, and background work require a plan.
READS = frozenset(
    (
        """
    get_capabilities get_runtime_status get_scene_info get_simulation_state query_prim
    list_controller_profiles list_environments get_stage_composition
    get_replicator_status get_sdg_manifest get_ros2_status list_ros2_workflows get_navmesh_status
    list_jobs get_robot_info get_joint_state get_camera_calibration get_lidar_config list_nvidia_assets
    get_physics_params get_physics_state get_joint_config get_script_policy get_script_audit_log
    get_action_graph_status query_action_graph query_human
"""
    ).split()
)
READ_ACTIONS = {
    name: "get"
    for name in (
        "semantic_labels typed_attribute physics_body_config collision_group physics_joint motion_job "
        "material_definition material_binding sdg_job_control job_control"
    ).split()
}
READ_ACTIONS["robot_library"] = "list"


def requires_plan(name: str, args: Mapping[str, Any]) -> bool:
    if name in READS:
        return False
    if name == "get_isaac_logs":
        return bool(args.get("clear", False))
    if name in READ_ACTIONS:
        return args.get("action", "list" if name == "robot_library" else None) != READ_ACTIONS[name]
    return True


def verify_catalog(names: set[str]) -> None:
    duplicates = [key for key, count in Counter(n for ns in MEMBERS.values() for n in ns).items() if count != 1]
    diff = names.symmetric_difference(PRIMARY)
    if diff or duplicates or set(ALIASES) & names or set(ALIASES.values()) - names:
        raise RuntimeError(f"Invalid disclosure catalog. Mismatches {sorted(diff)}, duplicate assignments {duplicates}")
