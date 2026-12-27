"""Contract tests for the source-complete tool evidence artifact."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_all_tools_report.py"
RESULT = ROOT / "docs" / "research" / "ALL_TOOLS_TEST_RESULTS.json"


def _module():
    spec = importlib.util.spec_from_file_location("generate_all_tools_report", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_inventory_and_evidence_cover_every_source_named_tool():
    report = _module().build(None)
    source_names = {item["tool"] for item in _module().inventory()}
    assert report["tool_count"] == len(source_names)
    assert {item["tool"] for item in report["results"]} == source_names
    assert all(item["purpose"] and item["input"] is not None for item in report["results"])
    assert all(item["readback"] and item["evidence"]["source"] for item in report["results"])


def test_status_taxonomy_keeps_external_blockers_separate_from_failures():
    mod = _module()
    unknown = _rows(mod)
    for name in ("generate_3d", "search_usd", "get_physics_params", "get_ros2_status", "list_ros2_workflows"):
        assert unknown[name]["status"] == "unverified"
        assert unknown[name]["blocker"] is None
    options = {"NVIDIA_API_KEY": False, "ARK_API_KEY": True, "BEAVER3D_MODEL": False}
    missing = _rows(mod, asset_provider_configured=options)
    assert missing["search_usd"]["blocker"] == {"type": "external_configuration", "missing": ["NVIDIA_API_KEY"]}
    assert missing["generate_3d"]["blocker"]["missing"] == ["BEAVER3D_MODEL"]
    configured = _rows(mod, asset_provider_configured=dict.fromkeys(options, True))
    assert configured["generate_3d"]["status"] == configured["search_usd"]["status"] == "unverified"


def _rows(mod, **snapshot):
    report = mod.build({"extension_command_count": mod.extension_tool_count(), "captured_at": "test", **snapshot})
    assert "P0-2" in report["open_issues"]
    return {item["tool"]: item for item in report["results"]}


def test_ros2_diagnostics_and_owned_graphs_are_independent_of_publishers():
    mod = _module()
    connection = Mock()
    connection.send_command.side_effect = [
        {"status": "success", "data": {"prerequisites_met": False}},
        {"status": "success", "data": {"workflow_count": 0, "workflows": []}},
    ]
    probes = mod._probe_ros2(connection)
    assert [c.args[0] for c in connection.send_command.call_args_list] == ["ros2.get_status", "ros2.list_workflows"]
    rows = _rows(mod, ros2=probes, timeline_state="stopped")
    assert rows["get_ros2_status"]["status"] == rows["list_ros2_workflows"]["status"] == "pass"
    assert len(mod.ROS2_PUBLISHERS) == 5
    assert all(rows[n]["status"] == "blocked" for n in mod.ROS2_PUBLISHERS)
    assert rows["delete_ros2_workflow"]["blocker"]["missing"] == ["MCP-owned workflow under /World"]
    probes["list_ros2_workflows"]["workflow_count"] = 1
    assert _rows(mod, ros2=probes, timeline_state="stopped")["delete_ros2_workflow"]["blocker"] is None
    probes["get_ros2_status"]["prerequisites_met"] = True
    playing = _rows(mod, ros2=probes, timeline_state="playing")
    for name in mod.ROS2_PUBLISHERS | {"delete_ros2_workflow"}:
        assert playing[name]["blocker"]["missing"] == ["stopped timeline"]


def test_failed_or_incomplete_diagnostics_do_not_prove_absent_workflows():
    mod = _module()
    connection = Mock()
    connection.send_command.side_effect = [
        {"status": "error", "data": {"prerequisites_met": False}},
        {"status": "success", "data": {"workflow_count": 0, "workflows": [{"graph_path": "/World/Private"}]}},
    ]
    probes = mod._probe_ros2(connection)
    assert "/World/Private" not in json.dumps(probes)
    rows = _rows(mod, ros2=probes, timeline_state="stopped")
    assert rows["get_ros2_status"]["status"] == "fail"
    assert rows["list_ros2_workflows"]["status"] == "partial"
    assert rows["delete_ros2_workflow"]["status"] == "unverified"
    assert all(rows[n]["status"] == "unverified" for n in mod.ROS2_PUBLISHERS)


def test_spawn_needs_exact_path_composition_and_cleanup_evidence(tmp_path, monkeypatch):
    mod = _module()
    assert _rows(mod)["spawn_nvidia_asset"]["status"] == "pass"
    record = json.loads(mod.SPAWN_RECORD.read_text(encoding="utf8"))
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "SPAWN_RECORD", tmp_path / "asset.json")
    entry = {"tool": "spawn_nvidia_asset"}
    mod._asset_result(entry, {"nvidia_asset_catalog": {"status": "success"}})
    assert entry["status"] == "unverified"
    for field in ("geometry_path", "loaded_arcs", "absent_after", "kit_errors"):
        mod.SPAWN_RECORD.write_text(json.dumps({k: v for k, v in record.items() if k != field}), encoding="utf8")
        mod._asset_result(entry, {})
        assert entry["status"] == "partial"


def test_tracked_machine_artifact_has_no_missing_or_extra_tools():
    artifact = json.loads(RESULT.read_text(encoding="utf-8"))
    source_names = {item["tool"] for item in _module().inventory()}
    artifact_names = {item["tool"] for item in artifact["results"]}
    assert artifact["tool_count"] == len(source_names)
    assert artifact_names == source_names


def test_every_static_evidence_source_exists_in_the_repository():
    report = _module().build(None)
    for item in report["results"]:
        source = item["evidence"]["source"]
        assert (ROOT / source).exists(), f"missing evidence source for {item['tool']}: {source}"


def test_empty_scene_requires_independent_evidence_and_other_physics_errors_still_fail():
    mod = _module()
    connection = Mock()
    error = {
        "status": "error",
        "code": "PHYSICS_PARAMS_READ_FAILED",
        "message": "Expected exactly one existing PhysicsScene, found: []",
    }
    for result in (
        {"status": "error", "data": {"prims": []}},
        {"status": "success", "data": {}},
        {"status": "success", "data": {"prims": ["/World/PhysicsScene"]}},
    ):
        connection.send_command.return_value = result
        assert not mod._missing_physics_scene(connection, error)
    connection.send_command.return_value = {"status": "success", "data": {"prims": []}}
    assert mod._missing_physics_scene(connection, error)
    assert not mod._missing_physics_scene(connection, {**error, "message": "Runtime wrapper error"})

    def outcome(sample):
        report = mod.build(
            {"captured_at": "test", "extension_command_count": mod.extension_tool_count(), "physics_params": sample}
        )
        return next(item for item in report["results"] if item["tool"] == "get_physics_params")

    assert outcome(error)["status"] == "fail"
    assert outcome({**error, "missing_scene": True})["blocker"]["missing"] == ["PhysicsScene"]
    assert outcome({**error, "missing_scene": True, "code": "OTHER"})["status"] == "fail"
    assert outcome({"status": "success", "usd_dt": 0.012, "runtime_dt": 0.02})["status"] == "fail"
    assert outcome({"status": "success", "usd_dt": 0.01, "runtime_dt": 0.01})["status"] == "pass"
