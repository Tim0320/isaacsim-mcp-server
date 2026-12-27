"""Restart the current Kit process without depending on an external launcher."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from .jobs import list_jobs


def _destination(root, save_path: str | None) -> tuple[Path, str]:
    source = Path(root.realPath) if root.realPath else None
    if save_path is None:
        if root.anonymous:
            directory = Path.home() / "Documents" / "IsaacSim-MCP" / "Restarts"
            return directory / f"stage-{uuid.uuid4().hex}.usda", "generated"
        if source is None:
            raise ValueError("No local source file. Specify an absolute save_path.")
        target = source
    else:
        target = Path(save_path)
    if (
        not target.is_absolute()
        or str(target).startswith(("//", "\\\\"))
        or target.suffix.lower() not in {".usd", ".usda", ".usdc"}
        or ":" in str(target)[len(target.drive) :]
    ):
        raise ValueError("Expected an absolute local .usd, .usda or .usdc file.")
    target = target.resolve()
    if source is not None and target == source.resolve():
        if not target.is_file():
            raise ValueError("The original file is missing. Specify a new save_path.")
        return target, "in_place"
    if target.exists():
        raise FileExistsError("The save-as destination already exists. Choose a new path.")
    return target, "save_as"


def _verify(path: Path) -> None:
    # Bypass the layer registry so a cached, dirty source cannot mask a failed save.
    from pxr import Sdf

    if not path.is_file() or not path.stat().st_size or not Sdf.Layer.OpenAsAnonymous(str(path)):
        raise RuntimeError(f"Cannot reopen the saved USD layer at {path}")


def _export_new(layer, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{uuid.uuid4().hex}.tmp{path.suffix}")
    try:
        if not layer.Export(str(temp)):
            raise RuntimeError(f"USD export failed for {path}")
        _verify(temp)
        # Publish atomically without replacing a file created by a concurrent writer.
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _save(stage, path: Path, mode: str, data: dict) -> None:
    root, session = stage.GetRootLayer(), stage.GetSessionLayer()
    if any(layer.dirty and layer != root and layer != session for layer in stage.GetUsedLayers()):
        raise RuntimeError("Save outstanding edits to other USD layers before restarting.")
    # Session opinions do not belong in the source layer. Preserve them separately.
    if session and session.dirty and not session.empty:
        extra = path.with_name(f"{path.stem}.session-{uuid.uuid4().hex}.usda")
        _export_new(session, extra)
        data["session_path"] = str(extra)
    if mode == "in_place":
        if root.dirty and (not root.Save() or root.dirty):
            raise RuntimeError("The current USD layer could not be saved.")
        _verify(path)
    else:
        _export_new(root, path)
    data["saved"] = True


class RestartHandler:
    """Registered once per extension lifetime. All calls run on the Kit main loop."""

    def __init__(self, adapter):
        self.adapter = adapter
        self.pending = False

    def __call__(self, save: bool, save_path: str | None = None) -> dict:
        data = {"previous_pid": os.getpid(), "restart_requested": False, "saved": False, "save_path": None}

        def fail(code, message):
            return {"status": "error", "code": code, "message": message, "data": data}

        if type(save) is not bool or (save_path is not None and (not save or not isinstance(save_path, str))):
            return fail("INVALID_ARGUMENT", "A save boolean is required. Only save=true accepts a path.")
        if self.pending:
            return fail("RESTART_PENDING", "A restart is already pending. Check get_capabilities.")
        if self.adapter.get_simulation_state().get("timeline_state") != "stopped":
            return fail("TIMELINE_STATE_CONFLICT", "Stop the timeline before restarting Isaac Sim.")
        if list_jobs(include_terminal=False)["data"]["count"]:
            return fail("ACTIVE_JOBS", "Wait for managed jobs to finish or cancel them before restarting.")
        import omni.kit.app

        app = omni.kit.app.get_app()
        if not callable(getattr(app, "restart", None)):
            return fail("RESTART_UNAVAILABLE", "This Kit runtime does not expose application restart.")
        if save:
            try:
                stage = self.adapter.get_stage()
                path, mode = _destination(stage.GetRootLayer(), save_path)
                data.update(save_path=str(path), save_mode=mode)
                _save(stage, path, mode, data)
            except FileExistsError as exc:
                return fail("TARGET_EXISTS", str(exc))
            except Exception as exc:
                return fail("SAVE_STAGE_FAILED", str(exc))
        else:
            data["save_mode"] = "discard"
        self.pending = True
        try:
            app.restart(args=[], overwrite_args=False, uncancellable=True)
        except Exception as exc:
            self.pending = False
            return fail("RESTART_FAILED", str(exc))
        data["restart_requested"] = True
        return {
            "status": "success",
            "code": "RESTART_REQUESTED",
            "message": "Kit restart requested. Wait for a new runtime.pid and stage_available before continuing.",
            "data": data,
        }
