# MIT License
# Copyright (c) 2023-2025 omni-mcp
# Copyright (c) 2026 whats2000

"""Stable response envelopes shared by every MCP tool."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

SCHEMA_VERSION = "1.0"
STATUSES = {"success", "error", "partial", "unsupported", "timeout", "cancelled"}
_CONTROL_FIELDS = {
    "schema_version",
    "status",
    "code",
    "message",
    "data",
    "warnings",
    "command_id",
    "timing",
    "artifacts",
    "readback",
}
_DEFAULT_CODES = {
    "success": "OK",
    "error": "COMMAND_FAILED",
    "partial": "PARTIAL_SUCCESS",
    "unsupported": "UNSUPPORTED",
    "timeout": "TIMEOUT",
    "cancelled": "CANCELLED",
}


@dataclass(frozen=True)
class NativeImageResponse:
    """Carry one validated image through the common MCP response wrapper."""

    response: Mapping[str, Any]
    data_base64: str
    mime_type: str


def new_command_id() -> str:
    """Return an opaque correlation ID suitable for logs and retries."""
    return str(uuid.uuid4())


def is_envelope(value: Any) -> bool:
    return isinstance(value, Mapping) and all(
        key in value
        for key in (
            "schema_version",
            "status",
            "code",
            "message",
            "data",
            "warnings",
            "command_id",
            "timing",
            "artifacts",
            "readback",
        )
    )


def _legacy_status(payload: Mapping[str, Any]) -> str:
    status = str(payload.get("status", "success")).lower()
    if status not in STATUSES:
        return "error"
    if status != "error" or is_envelope(payload):
        return status

    message = str(payload.get("message", "")).lower()
    unsupported = payload.get("unsupported")
    if unsupported:
        return "partial" if payload.get("applied") else "unsupported"
    if "not supported" in message or "unsupported" in message:
        return "unsupported"
    if "timeout" in message or "timed out" in message:
        return "timeout"
    if "cancelled" in message or "canceled" in message:
        return "cancelled"
    return "error"


def normalize_response(
    value: Any,
    *,
    command_id: Optional[str] = None,
    timing: Optional[Mapping[str, Any]] = None,
    default_code: Optional[str] = None,
    default_message: Optional[str] = None,
) -> Dict[str, Any]:
    """Convert current envelopes and legacy tool results to schema 1.0."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = {"status": "success", "data": {"value": value}}
    if not isinstance(value, Mapping):
        value = {"status": "success", "data": value}

    raw_status = str(value.get("status", "success"))
    if raw_status.lower() not in STATUSES:
        value = {
            **value,
            "status": "error",
            "code": "INVALID_RESPONSE_STATUS",
            "message": "Invalid downstream status. Verify state before retrying.",
            "data": {"original_status": raw_status, "original_code": value.get("code"), "payload": value.get("data")},
        }
    status = _legacy_status(value)
    data = value.get("data")
    if data is None:
        data = {key: item for key, item in value.items() if key not in _CONTROL_FIELDS and key != "recovery"}

    merged_timing = dict(value.get("timing") or {})
    if timing:
        merged_timing.update(timing)

    message = value.get("message")
    if not message:
        message = default_message or ("Command completed" if status == "success" else "Command did not complete")

    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "code": str(value.get("code") or default_code or _DEFAULT_CODES[status]),
        "message": str(message),
        "data": data,
        "warnings": list(value.get("warnings") or []),
        "command_id": str(value.get("command_id") or command_id or new_command_id()),
        "timing": merged_timing,
        "artifacts": list(value.get("artifacts") or []),
        "readback": value.get("readback"),
        **(
            {"recovery": dict(value["recovery"])}
            if status != "success" and isinstance(value.get("recovery"), Mapping)
            else {}
        ),
    }


def parse_envelope_text(text: str) -> dict[str, Any]:
    """Validate the text block from a legacy or current MCP server in live verifiers."""
    value = json.loads(text)
    if not isinstance(value, dict) or value.get("status") not in STATUSES:
        raise ValueError("Invalid MCP status")
    fields = set(value)
    if "recovery" in fields:
        if value["status"] == "success" or not isinstance(value["recovery"], dict):
            raise ValueError("Unexpected recovery field")
        fields.remove("recovery")
    if fields != _CONTROL_FIELDS:
        raise ValueError(f"Unexpected MCP envelope fields: {sorted(fields ^ _CONTROL_FIELDS)}")
    return value


def dumps_response(value: Any, **kwargs: Any) -> str:
    """Serialize a normalized envelope for MCP text responses."""
    return json.dumps(normalize_response(value, **kwargs), indent=2, sort_keys=True)
