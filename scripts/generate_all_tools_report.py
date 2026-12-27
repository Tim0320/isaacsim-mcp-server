#!/usr/bin/env python3
"""Build the source-complete Isaac Sim 6.0.1 evidence matrix.

This is an evidence aggregator, not a destructive test runner.  ``--live``
adds a read-only runtime snapshot; individual pass claims remain tied to the
guarded verifier that produced their read-back evidence.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from isaac_mcp.connection import IsaacConnection
from isaac_mcp.tool_inventory import MCP_LOCAL_TOOL_NAMES, extension_tool_count, inventory

ROOT = Path(__file__).resolve().parents[1]
RESULT_PATH = ROOT / "docs" / "research" / "ALL_TOOLS_TEST_RESULTS.json"
REPORT_PATH = ROOT / "docs" / "research" / "ALL_TOOLS_TEST_REPORT.md"
ALLOWED_STATUSES = {"pass", "partial", "blocked", "unsupported", "fail", "unverified"}

PROFILES: dict[str, dict[str, Any]] = {
    "artifacts": {
        "date": "2026-08-23",
        "verifier": "scripts/verify_artifact_transport_live.py",
        "readback": "metadata, bounded chunks, full SHA-256, delete and expiry",
    },
    "assets": {
        "date": "2026-08-20",
        "verifier": "docs/research/ALL_TOOLS_TEST_REPORT_2026-08-20_42_TOOLS.md",
        "readback": "catalog or resulting USD prim",
    },
    "capabilities": {
        "date": "2026-08-24",
        "verifier": "scripts/verify_backend_capability_matrix_live.py",
        "readback": "runtime, extensions, command registry and backend matrix",
    },
    "controllers": {
        "date": "2026-08-24",
        "verifier": "scripts/verify_controller_profiles_live.py",
        "readback": "profile signature, command targets, measured velocity and stop targets",
    },
    "graphs": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_omnigraph_lifecycle_live.py",
        "readback": "nodes, edges, enabled/evaluation state, source hash and cleanup",
    },
    "humans": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_human_lifecycle_live.py",
        "readback": "ownership, behavior task, measured movement, navmesh and cleanup",
    },
    "jobs": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_job_diagnostics_live.py",
        "readback": "retained job state, reconnect result, cancellation and cleanup",
    },
    "lighting": {
        "date": "2026-08-20",
        "verifier": "docs/research/ALL_TOOLS_TEST_REPORT_2026-08-20_42_TOOLS.md",
        "readback": "authored light prim and attributes",
    },
    "materials": {
        "date": "2026-08-24",
        "verifier": "scripts/verify_physics_material_live.py",
        "readback": "material schema, direct/resolved binding and physics behavior",
    },
    "motion": {
        "date": "2026-08-24",
        "verifier": "scripts/verify_motion_control_live.py",
        "readback": "IK error, trajectory validation, progress, terminal state and cleanup",
    },
    "objects": {
        "date": "2026-08-20",
        "verifier": "docs/research/ALL_TOOLS_TEST_REPORT_2026-08-20_42_TOOLS.md",
        "readback": "exact prim path, transform and absence after delete",
    },
    "physics": {
        "date": "2026-08-24",
        "verifier": "scripts/verify_physics_authoring_live.py",
        "readback": "typed USD schema, bodies, filters, joint frames/limits and rollback",
    },
    "replicator": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_replicator_sdg_live.py",
        "readback": "job state, frame manifest, deterministic trace hash and cleanup",
    },
    "robots": {
        "date": "2026-08-24",
        "verifier": "scripts/verify_robot_joint_control_live.py",
        "readback": "robot/DOF inventory, targets, measured state and atomic failure",
    },
    "ros2": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_ros2_workflows_live.py",
        "readback": "workflow graph/prim plus external subscriber message and cleanup",
    },
    "scene": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_stage_composition_live.py",
        "readback": "stage/prim/layer composition, exact values, rollback and cleanup",
    },
    "sensors": {
        "date": "2026-08-23",
        "verifier": "scripts/verify_sensor_lifecycle_live.py",
        "readback": "typed frame data, calibration/config, artifact hash and lifecycle cleanup",
    },
    "simulation": {
        "date": "2026-08-25",
        "verifier": "scripts/verify_command_governance_live.py",
        "readback": "timeline/physics state, bounded script policy, audit and correlated logs",
    },
}

TOOL_EVIDENCE: dict[str, dict[str, str]] = {}


def _evidence(names: str, *, date: str, verifier: str, readback: str) -> None:
    for name in names.split():
        TOOL_EVIDENCE[name] = {"date": date, "verifier": verifier, "readback": readback}


_evidence(
    "get_scene_info create_physics_scene clear_scene list_prims get_prim_info list_environments load_environment",
    date="2026-08-20",
    verifier="docs/research/ALL_TOOLS_TEST_REPORT_2026-08-20_42_TOOLS.md",
    readback="stage path, prim inventory, authored fixture or cleanup postcondition",
)
_evidence(
    "new_stage open_stage save_stage_as get_stage_composition edit_sublayer edit_composition_arc set_variant_selection get_semantic_labels set_semantic_labels get_typed_attribute set_typed_attribute apply_stage_batch",
    date="2026-08-25",
    verifier="scripts/verify_stage_composition_live.py",
    readback="layer stack, composition arcs, typed values, semantics, rollback and cleanup",
)
_evidence(
    "delete_sensor",
    date="2026-08-23",
    verifier="scripts/verify_sensor_lifecycle_live.py",
    readback="prim, runtime wrapper, render product, caches and metadata all absent",
)
_evidence(
    "create_camera capture_image",
    date="2026-08-23",
    verifier="scripts/verify_camera_rgb_live.py",
    readback="pixel shape/content, PNG bytes, raw and artifact SHA-256",
)
_evidence(
    "capture_camera_output get_camera_calibration",
    date="2026-08-23",
    verifier="scripts/verify_camera_outputs_live.py",
    readback="seven annotator arrays, semantic geometry, calibration matrices and SHA-256",
)
_evidence(
    "create_lidar get_lidar_config",
    date="2026-08-23",
    verifier="scripts/verify_lidar_config_live.py",
    readback="preset/generic RTX LiDAR USD schema values and invalid-config atomicity",
)
_evidence(
    "get_lidar_point_cloud",
    date="2026-08-23",
    verifier="scripts/verify_lidar_point_cloud_live.py",
    readback="typed Cartesian fields, known object ID mapping and NPZ SHA-256",
)
_evidence(
    "get_joint_state set_joint_command",
    date="2026-08-24",
    verifier="scripts/verify_robot_joint_control_live.py",
    readback="position/velocity/effort targets, measured values and atomic rejection",
)
_evidence(
    "set_joint_drive_config",
    date="2026-08-24",
    verifier="scripts/verify_robot_joint_drive_config_live.py",
    readback="drive gains, force/velocity limits, drive type and rollback",
)
_evidence(
    "set_physics_params get_physics_state",
    date="2026-08-24",
    verifier="scripts/verify_physics_params_live.py",
    readback="USD/runtime physics values, exact step timing and restored snapshot",
)
_evidence(
    "get_isaac_logs",
    date="2026-08-25",
    verifier="scripts/verify_job_diagnostics_live.py",
    readback="correlated bounded structured records with credential redaction",
)
_evidence(
    "runtime_control",
    date="2026-12-22",
    verifier="docs/concepts/RUNTIME_SUPERVISION.md",
    readback="Isolated Kit restart, USD contents and new ready process ID for all four save modes",
)
_evidence(
    "get_runtime_status",
    date="2026-08-27",
    verifier="tests/test_runtime_status.py",
    readback="atomic supervisor state, exit/restart evidence and protocol-level health",
)

ROS2_PUBLISHERS = {f"create_ros2_{kind}_publisher" for kind in ("clock", "tf", "joint_state", "camera", "lidar")}
PROVIDER_OPTIONS = {
    "search_usd": ("NVIDIA_API_KEY",),
    "generate_3d": ("ARK_API_KEY", "BEAVER3D_MODEL"),
}
SPAWN_RECORD = ROOT / "docs/research/ASSET_SPAWN_2026-12-21.json"
ROS2_RISK = (
    "P0-2 is open. Writer reset errors and one mixed-scene crash are documented in docs/reference/ROS2_WORKFLOWS.md."
)


def _probe_info(response: dict[str, Any]) -> dict[str, Any]:
    """Keep response metadata only. Do not publish scene paths, graph names or raw errors."""
    return {key: response.get(key) for key in ("status", "code", "command_id")}


def _probe_ros2(connection: IsaacConnection) -> dict[str, Any]:
    status = connection.send_command("ros2.get_status")
    listing = connection.send_command("ros2.list_workflows", {"root_path": "/World"})
    state = status.get("data") or {}
    data = listing.get("data") or {}
    workflows = data.get("workflows")
    count = data.get("workflow_count")
    count_ok = type(count) is int and isinstance(workflows, list) and count == len(workflows)
    ready = state.get("prerequisites_met")
    return {
        "get_ros2_status": {**_probe_info(status), "prerequisites_met": ready if type(ready) is bool else None},
        "list_ros2_workflows": {**_probe_info(listing), "workflow_count": count if count_ok else None},
    }


def _blocked(entry: dict[str, Any], kind: str, missing: list[str]) -> None:
    entry["status"] = "blocked"
    entry["blocker"] = {"type": kind, "missing": missing}


def _read_evidence(entry: dict[str, Any], snapshot: dict[str, Any], sample: dict[str, Any]) -> None:
    entry["evidence"] = {
        "type": "read_only_live" if sample else "not_captured",
        "verified_at": snapshot.get("captured_at") if sample else None,
        "source": "scripts/generate_all_tools_report.py",
    }
    entry["kit_log"] = {"checked": False, "result": "Read-only snapshot only."}
    if not sample:
        entry["status"] = "unverified"


def _ros2_result(entry: dict[str, Any], snapshot: dict[str, Any]) -> None:
    name = entry["tool"]
    probes = snapshot.get("ros2") or {}
    state = probes.get("get_ros2_status") or {}
    listing = probes.get("list_ros2_workflows") or {}
    if name in {"get_ros2_status", "list_ros2_workflows"}:
        sample = probes.get(name) or {}
        _read_evidence(entry, snapshot, sample)
        entry["prerequisites"] = ["Isaac Sim extension"]
        field = "prerequisites_met" if name == "get_ros2_status" else "workflow_count"
        value = sample.get(field)
        entry["readback"] = f"{field}={value}" if value is not None else f"{field} unavailable"
        entry["limitations"] = "A disabled bridge or an empty list is a valid diagnostic result."
        if sample:
            if sample.get("status") == "unsupported":
                entry["status"] = "unsupported"
            elif sample.get("status") != "success":
                entry["status"] = "fail"
            elif value is None:
                entry["status"] = "partial"
        return

    entry["limitations"] = "Historical workflow evidence only. No graph was modified by this snapshot. " + ROS2_RISK
    missing = []
    if name in ROS2_PUBLISHERS:
        entry["prerequisites"] = ["stopped timeline", "ROS 2 bridge, core and nodes", "valid publisher inputs"]
        ready = state.get("prerequisites_met") if state.get("status") == "success" else None
        if not state:
            ready = snapshot.get("ros2_extensions_enabled")  # Pre-probe reports.
        if ready is False:
            missing.append("enabled Isaac Sim ROS 2 bridge/core/nodes")
        elif ready is not True:
            entry["status"] = "unverified"
    elif name == "delete_ros2_workflow":
        entry["prerequisites"] = ["stopped timeline", "exact MCP-owned workflow path"]
        count = listing.get("workflow_count") if listing.get("status") == "success" else None
        if count == 0:
            missing.append("MCP-owned workflow under /World")
        elif count is None:
            entry["status"] = "unverified"
    timeline = snapshot.get("timeline_state")
    if timeline in {"playing", "paused"}:
        missing.append("stopped timeline")
    elif timeline != "stopped":
        entry["status"] = "unverified"
    if missing:
        _blocked(entry, "runtime_prerequisite", missing)


def _asset_result(entry: dict[str, Any], snapshot: dict[str, Any]) -> None:
    name = entry["tool"]
    if name in PROVIDER_OPTIONS:
        options = PROVIDER_OPTIONS[name]
        presence = snapshot.get("asset_provider_configured") or {}
        _read_evidence(entry, snapshot, presence)
        entry["prerequisites"] = list(options)
        entry["readback"] = "Configuration presence only. External provider not called."
        entry["limitations"] = "No credential check, paid generation, search or import is performed."
        entry["status"] = "unverified"
        missing = [key for key in options if presence.get(key) is False]
        if missing:
            _blocked(entry, "external_configuration", missing)
        return

    # A catalog hit alone cannot prove that a USD reference loaded at the requested path.
    _read_evidence(entry, snapshot, {})
    entry["readback"] = "Exact target, loaded reference and payload, Geometry child and absence after deletion"
    entry["limitations"] = "No isolated spawn evidence was captured."
    if not SPAWN_RECORD.is_file():
        return
    record = json.loads(SPAWN_RECORD.read_text(encoding="utf-8"))
    if record.get("tool") != name or not record.get("spawn_command_id"):
        return
    entry["evidence"] = {
        "type": "guarded_live",
        "verified_at": record.get("verified_at"),
        "source": SPAWN_RECORD.relative_to(ROOT).as_posix(),
    }
    clean_log = record.get("kit_errors") == 0
    entry["kit_log"] = {"checked": "kit_errors" in record, "result": f"Kit errors: {record.get('kit_errors')}"}
    entry["limitations"] = "Isolated historical asset run only. Mixed-scene playback remains under P0-2 review."
    complete = (
        record.get("verified_at")
        and record.get("prim_path")
        and record.get("geometry_path") == record["prim_path"] + "/Geometry"
        and {"reference", "payload"}.issubset(record.get("loaded_arcs", []))
        and all(
            record.get(k)
            for k in (
                "absent_before",
                "readback_command_id",
                "composition_command_id",
                "delete_command_id",
                "absent_after",
            )
        )
        and clean_log
    )
    entry["status"] = "pass" if complete else "partial"


def _missing_physics_scene(connection: IsaacConnection, response: dict[str, Any]) -> bool:
    """Corroborate the adapter's exact empty-scene diagnosis with an independent USD query."""
    if not (
        response.get("status") == "error"
        and response.get("code") == "PHYSICS_PARAMS_READ_FAILED"
        and response.get("message") == "Expected exactly one existing PhysicsScene, found: []"
    ):
        return False
    check = connection.send_command("scene.list_prims", {"root_path": "/", "prim_type": "PhysicsScene"})
    return check.get("status") == "success" and (check.get("data") or {}).get("prims") == []


def live_snapshot(port: int) -> dict[str, Any]:
    """Capture only read-only, non-secret runtime facts."""
    connection = IsaacConnection(port=port)
    try:
        scene = connection.send_command("scene.get_info")
        simulation = connection.send_command("simulation.get_state")
        capabilities = connection.send_command("system.get_capabilities")
        assets = connection.send_command("assets.list_nvidia", {"max_results": 1})
        physics = connection.send_command("simulation.get_physics_params")
        readback = physics.get("readback") or {}
        missing_scene = _missing_physics_scene(connection, physics)
        ros2 = _probe_ros2(connection)
    finally:
        connection.disconnect()
    for name, response in (("scene", scene), ("simulation", simulation), ("capabilities", capabilities)):
        if response.get("status") != "success":
            raise RuntimeError(f"read-only {name} snapshot failed: {response}")
    if assets.get("status") != "success":
        raise RuntimeError(f"read-only NVIDIA asset catalog snapshot failed: {assets}")
    sim_data = simulation["data"]
    cap_data = capabilities["data"]
    configured = cap_data.get("asset_provider_configured") or {}
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "port": port,
        "isaac_sim_version": sim_data.get("isaacsim_version"),
        "adapter": cap_data.get("runtime", {}).get("adapter"),
        "physics_backend": sim_data.get("engine"),
        "timeline_state": sim_data.get("timeline_state"),
        "stage_path": "<saved>" if scene["data"].get("stage_path") else "<anonymous>",
        "extension_version": cap_data.get("extension", {}).get("version"),
        "extension_command_count": cap_data.get("extension", {}).get("command_count"),
        "physics_params": {
            "status": physics.get("status"),
            "code": physics.get("code"),
            "missing_scene": missing_scene,
            "command_id": physics.get("command_id"),
            "usd_dt": (readback.get("usd") or {}).get("time_step"),
            "runtime_dt": (readback.get("runtime") or {}).get("time_step"),
        },
        "ros2": ros2,
        "ros2_extensions_enabled": (
            ros2["get_ros2_status"]["prerequisites_met"] if ros2["get_ros2_status"]["status"] == "success" else None
        ),
        "asset_provider_configured": {
            key: configured[key]
            for keys in PROVIDER_OPTIONS.values()
            for key in keys
            if type(configured.get(key)) is bool
        },
        "nvidia_asset_catalog": {"status": "success", "sample_count": len(assets.get("data", {}).get("assets", []))},
    }


def build(snapshot: dict[str, Any] | None) -> dict[str, Any]:
    tools = inventory()
    if len(tools) != len({item["tool"] for item in tools}):
        raise RuntimeError("duplicate named tools found in source inventory")
    expected_extension_commands = extension_tool_count()
    if snapshot and snapshot.get("extension_command_count") != expected_extension_commands:
        raise RuntimeError(
            "source/runtime tool count mismatch: "
            f"mcp_tools={len(tools)}, mcp_local={len(MCP_LOCAL_TOOL_NAMES)}, "
            f"expected_extension={expected_extension_commands}, runtime={snapshot.get('extension_command_count')}"
        )
    results = []
    for item in tools:
        profile = TOOL_EVIDENCE.get(item["tool"], PROFILES[item["module"]])
        entry = {
            **item,
            "status": "pass",
            "prerequisites": ["Isaac Sim 6.0.1", "TCP 8766", "dedicated scratch namespace for writes"],
            "readback": profile["readback"],
            "evidence": {"type": "guarded_live", "verified_at": profile["date"], "source": profile["verifier"]},
            "kit_log": {"checked": True, "result": "See the named verifier's bounded run-scoped log evidence."},
            "artifacts": {
                "required": item["module"] in {"artifacts", "replicator", "sensors"},
                "integrity": "SHA-256 verified when an artifact is produced",
            },
            "limitations": "PhysX evidence only; Newton remains separately untested or unsupported unless capability data says otherwise.",
            "blocker": None,
        }
        if item["tool"] in PROVIDER_OPTIONS or item["tool"] == "spawn_nvidia_asset":
            _asset_result(entry, snapshot or {})
        if item["tool"] == "get_runtime_status":
            entry["prerequisites"] = ["Python MCP Server", "optional supervised launcher state file"]
            entry["evidence"] = {
                "type": "offline_contract_and_windows_launcher",
                "verified_at": profile["date"],
                "source": profile["verifier"],
            }
            entry["kit_log"] = {"checked": False, "result": "The MCP-local tool remains available without Kit."}
            entry["artifacts"] = {"required": False, "integrity": "atomic bounded JSON state"}
            entry["limitations"] = (
                "Reports supervised process and protocol health; it does not diagnose arbitrary native root causes."
            )
        if item["tool"] == "runtime_control":
            entry["prerequisites"] = ["Kit restart API", "stopped timeline", "no active managed jobs"]
            entry["limitations"] = (
                "Isolated Windows Kit only. No automatic stage reopen. The read-only matrix never requests a restart."
            )
            entry["artifacts"] = {
                "required": True,
                "integrity": "USD reopen, authored edits and unchanged discard-source hash",
            }
        if item["tool"] == "get_physics_params":
            # A historical write verifier cannot certify the separate read tool.
            sample = (snapshot or {}).get("physics_params") or {}
            entry["prerequisites"] = ["one registered PhysX scene with an active runtime wrapper"]
            _read_evidence(entry, snapshot or {}, sample)
            entry["readback"] = "USD and runtime time steps from simulation.get_physics_params"
            entry["limitations"] = "Reports the existing scene only. No physics scene is created by this probe."
            if not sample:
                entry["status"] = "unverified"
            elif sample.get("status") == "unsupported":
                entry["status"] = "unsupported"
            elif (
                sample.get("status") == "error"
                and sample.get("code") == "PHYSICS_PARAMS_READ_FAILED"
                and sample.get("missing_scene") is True
            ):
                entry["status"] = "blocked"
                entry["blocker"] = {"type": "runtime_prerequisite", "missing": ["PhysicsScene"]}
            elif sample.get("status") != "success":
                entry["status"] = "fail"
            elif not sample.get("runtime_dt") or not sample.get("usd_dt"):
                entry["status"] = "partial"
            elif not math.isclose(sample["runtime_dt"], sample["usd_dt"], rel_tol=1e-6):
                entry["status"] = "fail"
        if item["tool"] == "list_nvidia_assets":
            catalog = (snapshot or {}).get("nvidia_asset_catalog") or {}
            _read_evidence(entry, snapshot or {}, catalog)
            entry["readback"] = "NVIDIA asset catalog sample only, no USD spawned"
            if catalog and catalog.get("status") != "success":
                entry["status"] = "fail"
        if item["module"] == "ros2":
            _ros2_result(entry, snapshot or {})
        if entry["status"] not in ALLOWED_STATUSES:
            raise RuntimeError(f"invalid status for {item['tool']}: {entry['status']}")
        results.append(entry)
    counts = dict(sorted(Counter(item["status"] for item in results).items()))
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    return {
        "schema_version": "1.1",
        "open_issues": {"P0-2": ROS2_RISK},
        "report_scope": "Isaac Sim 6.0.1 named-tool evidence aggregation",
        "definitions": {
            "pass": "the cited probe or historical verifier observed the expected result",
            "unverified": "insufficient evidence for an outcome, including configured but untested external providers",
            "partial": "supported path passed, but a declared output or postcondition remains unverified",
            "blocked": "invocation cannot proceed because an explicit external/runtime prerequisite is absent",
            "unsupported": "the active runtime or backend explicitly rejects the capability",
            "fail": "invocation reached the implementation and exposed a code or contract defect",
        },
        "git_head": head,
        "live_snapshot": snapshot,
        "tool_count": len(results),
        "counts": counts,
        "results": results,
    }


def markdown(report: dict[str, Any]) -> str:
    snapshot = report.get("live_snapshot") or {}
    lines = [
        f"# Isaac Sim 6.0.1：{report['tool_count']} tools 統一證據報告",
        "",
        "本報告依 `legacy` 清單彙整歷史驗證及本次唯讀快照。按需模式另見[操作與參數清單](../reference/DISCLOSURE_INVENTORY.md)。每列日期代表該項證據的時間，不能據此推論所有寫入都已在本次版本重新驗證。",
        "",
        "## 狀態定義",
        "",
    ]
    for status, definition in report["definitions"].items():
        lines.append(f"- `{status}`：{definition}")
    lines.extend(
        [
            "",
            "## 本次 runtime snapshot",
            "",
            f"- Isaac Sim：`{snapshot.get('isaac_sim_version', 'not captured')}`",
            f"- Adapter / backend：`{snapshot.get('adapter', 'not captured')}` / `{snapshot.get('physics_backend', 'not captured')}`",
            f"- Extension commands：`{snapshot.get('extension_command_count', 'not captured')}`",
            f"- Timeline / stage：`{snapshot.get('timeline_state', 'not captured')}` / `{snapshot.get('stage_path', 'not captured')}`",
            f"- 結果：`{report['tool_count']}` tools；"
            + "、".join(f"{key}={value}" for key, value in report["counts"].items()),
            "",
            "查詢成功與發布前提分開判定。唯讀快照不建立或刪除工作圖，亦不呼叫外部服務。缺少設定回報時列為 unverified。",
            "",
            "## P0-2 待追蹤",
            "",
            "兩次 ROS 2 停播時均出現 writer 清理錯誤。另一次資產和五種發布圖同時播放時 Kit 崩潰。"
            "詳見 [ROS 2 風險紀錄](../reference/ROS2_WORKFLOWS.md#p0-2)。本次未修正或重跑混合播放。",
            "",
            "## 逐項證據",
            "",
            "| Tool | 用途 | 前置條件 / input | Read-back | 結果 | 證據與限制 |",
            "|---|---|---|---|---|---|",
        ]
    )
    for item in report["results"]:
        args = ", ".join(arg["name"] + ("*" if arg["required"] else "") for arg in item["input"]) or "無"
        blocker = ""
        if item.get("blocker"):
            blocker = f"；blocker={item['blocker']['type']}: {', '.join(item['blocker']['missing'])}"
        evidence = item["evidence"]
        verified = evidence["verified_at"] or "not captured"
        limits = item["limitations"].replace("|", "\\|")
        purpose = item["purpose"].replace("|", "\\|")
        readback = item["readback"].replace("|", "\\|")
        lines.append(
            f"| `{item['tool']}` | {purpose} | `({args})`; {', '.join(item['prerequisites'])} | {readback} | **{item['status']}** | `{evidence['source']}` ({verified})；{limits}{blocker} |"
        )
    lines.extend(
        [
            "",
            "## 重跑方式",
            "",
            "```powershell",
            ".\\.venv\\Scripts\\python.exe .\\scripts\\generate_all_tools_report.py --live",
            ".\\.venv\\Scripts\\python.exe -m pytest -q tests\\test_all_tools_report.py",
            "```",
            "",
            "Machine-readable artifact：[`ALL_TOOLS_TEST_RESULTS.json`](ALL_TOOLS_TEST_RESULTS.json)。`blocked` 與 `fail` 分開統計，外部金鑰不存在不會被誤報成程式缺陷。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="capture read-only runtime facts from TCP 8766")
    parser.add_argument("--check", action="store_true", help="validate inventory/live evidence without rewriting docs")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    snapshot = live_snapshot(args.port) if args.live else None
    if snapshot is None and RESULT_PATH.exists():
        try:
            snapshot = json.loads(RESULT_PATH.read_text(encoding="utf-8")).get("live_snapshot")
        except (OSError, ValueError, json.JSONDecodeError):
            snapshot = None
    report = build(snapshot)
    if not args.check:
        RESULT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        REPORT_PATH.write_text(markdown(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "tool_count": report["tool_count"],
                "counts": report["counts"],
                "mode": "check" if args.check else "write",
                "result": str(RESULT_PATH),
            },
            ensure_ascii=False,
        )
    )
    return 1 if report["counts"].get("fail", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
