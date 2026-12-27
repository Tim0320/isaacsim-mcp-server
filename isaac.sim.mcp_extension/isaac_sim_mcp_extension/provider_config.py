"""Read only asset provider options, without changing Kit's process environment."""

import os
from pathlib import Path

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
_OPTIONS = ("NVIDIA_API_KEY", "ARK_API_KEY", "BEAVER3D_MODEL")


def provider_settings() -> dict[str, str]:
    """Prefer nonempty process values. Parse literal KEY=value lines, never shell syntax."""
    values = {name: os.getenv(name, "").strip() for name in _OPTIONS}
    if all(values.values()):
        return values
    try:
        lines = _ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return values
    for line in lines:
        key, sep, raw = line.partition("=")
        key = key.strip()
        if not sep or key not in values or values[key]:
            continue
        value = raw.strip()
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                continue
            value = value[1:-1].strip()
        if value and not any(c.isspace() for c in value):
            values[key] = value
    return values


def provider_presence() -> dict[str, bool]:
    """Report configuration presence only. No credentials or provider requests."""
    return {name: bool(value) for name, value in provider_settings().items()}
