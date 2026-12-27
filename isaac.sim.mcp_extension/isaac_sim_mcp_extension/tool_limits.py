"""Static argument limits shipped with Kit and packaged into the standalone MCP server."""

import json
from pathlib import Path

LIMITS = json.loads((Path(__file__).resolve().parents[1] / "config" / "tool_limits.json").read_text(encoding="utf-8"))
