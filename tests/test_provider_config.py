"""Optional asset settings stay local to the Isaac Sim extension."""

import json
import os
from pathlib import Path

import pytest
from isaac_sim_mcp_extension import provider_config


@pytest.fixture
def config(tmp_path, monkeypatch):
    file = tmp_path / ".env"
    monkeypatch.setattr(provider_config, "_ENV_FILE", file)
    for name in ("NVIDIA_API_KEY", "ARK_API_KEY", "BEAVER3D_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return file


def test_only_asset_settings_are_loaded_without_touching_process_or_cwd(config, monkeypatch):
    cwd = config.parent / "elsewhere"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    (cwd / ".env").write_text("ARK_API_KEY=wrong-directory", encoding="utf8")
    assert not any(provider_config.provider_presence().values())
    config.write_text(
        "# Local settings\nNVIDIA_API_KEY = 'sample=value'\nARK_API_KEY=sample-ark\n"
        'BEAVER3D_MODEL="sample-id"\nARK_BASE_URL=ignored\nISAAC_MCP_PORT=ignored\n',
        encoding="utf-8-sig",
    )
    before = dict(os.environ)
    assert provider_config.provider_settings() == {
        "NVIDIA_API_KEY": "sample=value",
        "ARK_API_KEY": "sample-ark",
        "BEAVER3D_MODEL": "sample-id",
    }
    assert dict(os.environ) == before
    presence = provider_config.provider_presence()
    assert all(value is True for value in presence.values())
    assert "sample" not in json.dumps(presence)


def test_process_precedence_and_file_refresh(config, monkeypatch):
    monkeypatch.setenv("ARK_API_KEY", "process-value")
    config.write_text("ARK_API_KEY=file-value\nBEAVER3D_MODEL=first\n", encoding="utf8")
    assert provider_config.provider_settings()["ARK_API_KEY"] == "process-value"
    assert provider_config.provider_settings()["BEAVER3D_MODEL"] == "first"
    config.write_text("NVIDIA_API_KEY=\nBEAVER3D_MODEL='unterminated\n", encoding="utf8")
    assert provider_config.provider_presence() == {
        "NVIDIA_API_KEY": False,
        "ARK_API_KEY": True,
        "BEAVER3D_MODEL": False,
    }
    config.write_bytes(b"\xff")
    assert provider_config.provider_settings()["ARK_API_KEY"] == "process-value"


def test_tracked_template_leaves_provider_settings_empty():
    lines = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf8").splitlines()
    for key in ("NVIDIA_API_KEY", "ARK_API_KEY", "BEAVER3D_MODEL"):
        assert [line for line in lines if line.startswith(key + "=")] == [key + "="]
