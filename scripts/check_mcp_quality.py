"""Check registered MCP contracts and context size. Optional --live is read-only."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator, SchemaError
from mcp.server.fastmcp import FastMCP

from isaac_mcp.disclosure.catalog import ALIASES, CORE, MEMBERS, PRIMARY, READ_ACTIONS
from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.disclosure.plan import check_plan
from isaac_mcp.disclosure.schemas import SELECTORS, project, variants
from isaac_mcp.output_contract import ToolOutput, output_schema
from isaac_mcp.tool_limits import LIMITS
from isaac_mcp.tool_semantics import CALL_FIELDS
from isaac_mcp.tools import register_all_tools
from scripts.generate_disclosure_inventory import offline, size

# Compact UTF-8 bytes for on-demand listings. Allow some headroom over the
# measured 5,991 startup, 13,738 largest group and 3,638 largest view.
BUDGETS = {"startup": 6500, "group": 15000, "view": 4000}
HINTS = {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"}
UNITS = {
    "mass_kg": r"\bkg\b",
    "density_kg_m3": r"kg/m³",
    "rotation": "degrees",
    "resolution": "pixel",
    "time_step": "second",
    "timeout_ms": "millisecond",
    "duration_seconds": "second",
    "local_rotation0": r"\[w, x, y, z\]",
    "local_rotation1": r"\[w, x, y, z\]",
    "restitution": r"\[0, 1\]",
}


def check_tool(tool, label, errors):
    def fail(issue):
        errors.append(f"{label}: {issue}")

    output = tool.outputSchema if tool.outputSchema is not None else output_schema(tool.name)
    for schema in (tool.inputSchema, output):
        if not schema or schema.get("type") != "object" or schema.get("additionalProperties") is not False:
            fail("missing or open schema")
            return
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            fail(f"invalid JSON Schema: {exc.message}")
            return
    if not (tool.description or "").strip() or "Returns: JSON" in tool.description:
        fail("missing or repetitive description")
    hints = tool.annotations.model_dump(exclude_none=True) if tool.annotations else {}
    if set(hints) != HINTS or any(type(v) is not bool for v in hints.values()):
        fail("incomplete hints")
    elif hints["readOnlyHint"] and hints["destructiveHint"]:
        fail("contradictory hints")
    if (
        set(output.get("required", ())) != set(ToolOutput.model_fields) - {"recovery"}
        or set(output.get("properties", {})) != set(ToolOutput.model_fields)
        or output["properties"].get("recovery") != {"type": "object"}
    ):
        fail("response contract drift")
    fields = tool.inputSchema.get("properties", {})
    if set(tool.inputSchema.get("required", [])) - fields.keys():
        fail("missing required input")
    for key, field in fields.items():
        description = field.get("description", "").strip()
        if not description:
            fail(f"missing help for {key}")
        if key in CALL_FIELDS and description != CALL_FIELDS[key]:
            fail(f"noncanonical help for {key}")
        if key in UNITS and not re.search(UNITS[key], description, re.I):
            fail(f"check units for {key}")
    if "action" in fields:
        actions = fields["action"].get("enum")
        if not actions:
            actions = SELECTORS.get(tool.name, {}).get("action", [])
            documented = set(re.findall(r"[a-z][a-z0-9_]*", fields["action"].get("description", "")))
            if not set(actions) <= documented:
                fail("missing case-insensitive action choices")
        if not actions or any(not re.fullmatch(r"[a-z][a-z0-9_]*", op) for op in actions):
            fail("action must enumerate lower snake case names")
    for pair in ({"action", "operation"}, {"action", "op"}, {"command_id", "request_id"}, {"mass", "mass_kg"}):
        if pair <= fields.keys():
            fail(f"ambiguous synonyms {sorted(pair)}")


def check_budgets(startup, groups, views, errors):
    for kind, entries in (("startup", {"progressive": startup}), ("group", groups), ("view", views)):
        for name, count in entries.items():
            if count > BUDGETS[kind]:
                errors.append(f"{kind} {name}: {count} > {BUDGETS[kind]} bytes")


def boundary_cases():
    for key, limits in (("count", "job_count"), ("domain_id", "domain_id")):
        low, high = LIMITS[limits]
        for value, expected in (
            (low - 1, False),
            (low, True),
            (high, True),
            (high + 1, False),
            (True, False),
            ("1", False),
        ):
            yield key, value, expected
    for value in LIMITS["qos_profiles"]:
        yield "qos_profile", value, True
    yield "qos_profile", "invalid-profile", False


def boundary_results(catalog):
    for key, value, expected in boundary_cases():
        name = "list_jobs" if key == "count" else "create_ros2_publisher"
        selectors = {} if key == "count" else {"publisher_type": "clock"}
        args = {key: value, **selectors}
        if selectors:
            args["preview"] = True
        view = project(catalog[name], selectors, catalog=catalog)
        valid = Draft202012Validator(view.inputSchema).is_valid(args)
        _, errors = check_plan(catalog, [{"name": name, "arguments": args}])
        yield {"field": key, "value": value, "expected": expected, "schema": valid, "preflight": not errors}


async def audit():
    profiles = {}
    errors = []
    totals = {}
    for profile in ("progressive", "legacy", "consolidated", "full"):
        with patch.dict(os.environ, {"ISAAC_MCP_TOOL_PROFILE": profile, "ISAAC_MCP_OUTPUT_SCHEMA": "on_demand"}):
            server = FastMCP("quality")
            register_all_tools(server, offline)
            tools = await server.list_tools()
        profiles[profile] = {t.name: t for t in tools}
        totals[profile] = {
            "count": len(tools),
            "bytes": size(tools),
            "fields": sum(len(t.inputSchema["properties"]) for t in tools),
        }
        for tool in tools:
            if tool.outputSchema is not None:
                errors.append(f"{profile}/{tool.name}: unsolicited output schema")
            (resource,) = await server.read_resource(f"isaacsim://tools/{tool.name}/output-schema")
            if json.loads(resource.content) != output_schema(tool.name):
                errors.append(f"{profile}/{tool.name}: schema resource mismatch")
            check_tool(tool, f"{profile}/{tool.name}", errors)
    catalog = profiles["consolidated"]
    if set(catalog) != set(PRIMARY) or set(profiles["full"]) != set(PRIMARY) | set(ALIASES):
        errors.append("canonical or compatibility tool coverage drift")
    if set(profiles["progressive"]) != set(CORE) | set(CONTROLS):
        errors.append("unexpected startup tools")
    groups = {group: size([project(catalog[n], {}) for n in names]) for group, names in MEMBERS.items()}
    views = {}
    summaries = {}
    descriptions = []
    for name, tool in catalog.items():
        summaries[name] = set(re.findall(r"[a-z0-9_]+", (tool.description or "").partition("\n")[0].lower()))
        for field in tool.inputSchema["properties"].values():
            descriptions.append(field.get("description", ""))
        for sel in variants(tool):
            label = name + " " + json.dumps(sel, sort_keys=True, separators=(",", ":"))
            view = project(tool, sel, catalog=catalog)
            check_tool(view, label, errors)
            if name in READ_ACTIONS and (
                not view.annotations or view.annotations.readOnlyHint != (sel.get("action") == READ_ACTIONS[name])
            ):
                errors.append(f"{label}: incorrect read/write hint")
            for key, value in sel.items():
                if view.inputSchema["properties"][key].get("enum") != [value]:
                    errors.append(f"{label}: selector not constrained")
            views[label] = size([view])
    # Aliases and different projections of one tool intentionally overlap.
    # Lexical matches are review candidates, not proof of identical behavior.
    similar = []
    for a, b in combinations(summaries, 2):
        left, right = summaries[a], summaries[b]
        score = len(left & right) / max(1, len(left | right))
        if score >= 0.60:
            similar.append({"tools": [a, b], "token_overlap": round(score, 3)})
        if (catalog[a].description or "").strip() == (catalog[b].description or "").strip():
            errors.append(f"identical canonical descriptions: {a} and {b}")
    cases = list(boundary_results(catalog))
    for case in cases:
        if not case["schema"] == case["preflight"] == case["expected"]:
            errors.append(f"validation mismatch: {case}")
    check_budgets(totals["progressive"]["bytes"], groups, views, errors)
    repeated = sum((count - 1) * len(key.encode()) for key, count in Counter(descriptions).items())
    total = sum(len(text.encode()) for text in descriptions)
    return {
        "profiles": totals,
        "budgets": BUDGETS,
        "group_bytes": groups,
        "view_bytes": views,
        "repeated_parameter_help_bytes": repeated,
        "parameter_help_bytes": total,
        "repeated_fraction": round(repeated / max(1, total), 4),
        "review_candidates": similar,
        "boundary_cases": cases,
        "errors": errors,
        "live": "not_run",
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true", help="Run the read-only progressive verifier via stdio.")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    report = await audit()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if args.live and not report["errors"]:
            from scripts.verify_disclosure_mcp import main as verify

            evidence = args.out.with_name(args.out.stem + "-live.json")
            report["live"] = "failed"
            await verify(args.port, evidence)
            report["live"] = evidence.name
    finally:
        args.out.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"view_bytes", "group_bytes", "boundary_cases"}}))
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
