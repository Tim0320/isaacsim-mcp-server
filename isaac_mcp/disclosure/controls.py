"""Stable local control surface. These controls never dispatch extension commands."""

from mcp.types import Tool

from isaac_mcp.tool_semantics import annotations_for

from .catalog import MEMBERS


def closed(properties: dict, *required: str) -> dict:
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


NAME = {"type": "string", "minLength": 1, "maxLength": 96, "description": "Canonical tool name from discovery."}
GROUP = {"type": "string", "enum": list(MEMBERS), "description": "Group to enumerate."}
SELECT = {
    "type": "object",
    "maxProperties": 4,
    "additionalProperties": {"type": "string", "maxLength": 80},
    "description": "Operation or subtype filters advertised for this tool.",
}
TARGET = closed({"name": NAME, "selectors": SELECT}, "name")
STEP = closed(
    {
        "name": NAME,
        "arguments": {"type": "object", "description": "Exact flat arguments to send, including selectors."},
    },
    "name",
    "arguments",
)
CONTROLS = {
    tool.name: tool
    for tool in (
        Tool(
            name="discover_tools",
            description="Search by query for groups and example calls. Browse by group or inspect by name. Use schema=output for results.",
            inputSchema=closed(
                {
                    "query": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 128,
                        "description": "English or Chinese keywords. Optional group filter.",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 10,
                        "description": "Search hits (default 3).",
                    },
                    "group": GROUP,
                    "name": NAME,
                    "selectors": SELECT,
                    "schema": {
                        "type": "string",
                        "enum": ["input", "output", "both"],
                        "description": "Named tool only. Request output for the response schema.",
                    },
                }
            ),
        ),
        Tool(
            name="load_tools",
            description="After discovery replace non-core tools before planning. Clears the pending plan. Empty resets to core. Refresh tools/list.",
            inputSchema=closed(
                {
                    "groups": {
                        "type": "array",
                        "items": GROUP,
                        "uniqueItems": True,
                        "maxItems": len(MEMBERS),
                        "description": "Expose every tool in these groups.",
                    },
                    "tools": {
                        "type": "array",
                        "items": TARGET,
                        "maxItems": 100,
                        "description": "Individual views to add or narrow by selector.",
                    },
                    "output_schemas": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1, "maxLength": 96},
                        "uniqueItems": True,
                        "maxItems": 128,
                        "description": "Visible names to include output schemas for.",
                    },
                }
            ),
        ),
        Tool(
            name="preflight_plan",
            description="Replace and validate the plan locally before writes, previews or captures. Check data.valid, then send exact calls in order. No dispatch or rollback.",
            inputSchema=closed(
                {
                    "steps": {
                        "type": "array",
                        "items": STEP,
                        "minItems": 1,
                        "maxItems": 100,
                        "description": "Complete ordered calls to validate without dispatch.",
                    }
                },
                "steps",
            ),
        ),
    )
}
for _name, _tool in CONTROLS.items():
    _tool.annotations = annotations_for(_name)
