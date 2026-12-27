"""Exercise the progressive profile over real MCP stdio. All Kit queries are read-only."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl

from isaac_mcp.disclosure.catalog import ALIASES, CORE, MEMBERS, PRIMARY
from isaac_mcp.disclosure.controls import CONTROLS
from isaac_mcp.disclosure.schemas import variants
from isaac_mcp.output_contract import output_schema
from isaac_mcp.tool_inventory import all_tool_names
from isaac_mcp.tool_limits import LIMITS

ROOT = Path(__file__).resolve().parents[1]


def settings(port: int) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-B", "-m", "isaac_mcp.server"],
        cwd=ROOT,
        env={
            "ISAAC_MCP_PORT": str(port),
            "ISAAC_MCP_HOST": "127.0.0.1",
            "ISAAC_MCP_TRANSPORT": "stdio",
            "ISAAC_MCP_TOOL_PROFILE": "progressive",
            "ISAAC_MCP_OUTPUT_SCHEMA": "on_demand",
            "PYTHONUTF8": "1",
        },
    )


async def call(client, name, args=None, expected="success"):
    result = await client.call_tool(name, args or {})
    b = json.loads(result.content[0].text)
    assert result.structuredContent == {**b, "result": result.content[0].text}, name
    if expected == "error":
        assert b["recovery"]["action"] and b["recovery"]["retryable"] is False
    else:
        assert "recovery" not in b, name
    Draft202012Validator(output_schema(name)).validate(result.structuredContent)
    if b["status"] != expected or result.isError != (expected == "error"):
        raise AssertionError((name, b.get("code"), b.get("message", "")[:150]))
    return b


async def listing(client):
    r = await client.list_tools()
    assert not r.nextCursor
    return {t.name: t for t in r.tools}


def size(tools):
    return len(
        json.dumps(
            [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools.values()],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
    )


async def verify_plans(client):
    """Only invoke local controls, including for the valid plan. No named writes."""

    def step(name, **fields):
        return {"name": name, "arguments": fields}

    target = "/World/PlanCheck"
    material = "/World/PlanMaterial"
    make = step("create_object", object_type="Cube", prim_path=target)
    body = step(
        "physics_body_config",
        action="configure",
        prim_path=target,
        body_type="dynamic",
        collider_enabled=True,
        mass_kg=5.0,
    )
    mat = step("material_definition", action="create", material_type="physics", prim_path=material, restitution=0.8)
    bind = step(
        "material_binding", action="apply", target_prim_path=target, material_path=material, material_purpose="physics"
    )
    steps = [make, body, mat, bind]
    approved = await call(client, "preflight_plan", {"steps": steps})
    assert approved["data"]["valid"] and not approved["data"]["dispatched"]
    assert approved["data"]["guarded_steps"] == [1, 2, 3, 4]
    assert "create_object" in await listing(client)
    tests = {
        "restitution": [make, body, step("material_definition", **{**mat["arguments"], "restitution": 2.0}), bind],
        "wrong_type": [make, step("material_definition", action="create", material_type="pbr", restitution=0.8)],
        "material_order": [make, body, bind, mat],
        "static_mass": [make, step("physics_body_config", action="configure", prim_path=target, mass_kg=5.0)],
        "stopped": [step("control_timeline", action="play"), body],
        "invalid_preview": [make, step("physics_body_config", **body["arguments"], preview=True)],
        "nested_preview": [make, step("apply_stage_batch", operations=[{"operation": "set_variant", "preview": True}])],
        "unknown_job": [make, step("start_job", command_type="scene.clear")],
        "invalid_job_fields": [
            make,
            step("start_job", command_type="assets.load_usd", params={"usd_url": "x.usd", "preview": True}),
        ],
        "duplicate_path": [make, make],
        "multiple_errors": [
            step("physics_body_config", action="get", prim_path=target, mass_kg=1.0),
            step(
                "material_definition",
                action="create",
                material_type="physics",
                static_friction=0.1,
                dynamic_friction=0.2,
            ),
        ],
    }
    evidence = {}
    for label, sequence in tests.items():
        rejected = await call(client, "preflight_plan", {"steps": sequence}, "error")
        assert rejected["code"] == "PLAN_INVALID" and not rejected["data"]["dispatched"]
        evidence[label] = [e["step"] for e in rejected["data"]["errors"]]
        assert "create_object" not in await listing(client)
    assert evidence["restitution"] == [3] and evidence["multiple_errors"] == [1, 2]
    return evidence


async def verify_recovery(client):
    """Prove local rejection, corrected preflight, a read and a downstream error."""
    low, high = LIMITS["job_count"]
    await call(client, "load_tools", {"tools": [{"name": "list_jobs"}]})
    jobs = (await listing(client))["list_jobs"]
    validator = Draft202012Validator(jobs.inputSchema)
    bad = {"count": high + 1}
    assert not validator.is_valid(bad)
    reject = await call(client, "list_jobs", bad, "error")
    assert reject["code"] == "INVALID_ARGUMENT" and reject["data"]["dispatched"] is False
    assert reject["recovery"]["category"] == "input"
    step = {"name": "list_jobs", "arguments": bad}
    invalid = await call(client, "preflight_plan", {"steps": [step]}, "error")
    assert invalid["code"] == "PLAN_INVALID" and invalid["recovery"]["suggested_tool"] == "preflight_plan"
    step["arguments"] = {"count": low}
    assert validator.is_valid(step["arguments"])
    valid = await call(client, "preflight_plan", {"steps": [step]})
    assert valid["data"]["valid"] and not valid["data"]["dispatched"]
    read = await call(client, "list_jobs", step["arguments"])
    assert 0 <= read["data"]["count"] <= low
    await call(client, "load_tools", {})
    missing = await call(
        client, "query_prim", {"action": "get", "prim_path": f"/World/MCP_Missing_{uuid.uuid4().hex}"}, "error"
    )
    assert missing["recovery"]["category"] == "target" and missing["data"].get("dispatched") is not False
    return [
        {"command_id": b["command_id"], "status": b["status"], "code": b["code"], "recovery": b.get("recovery")}
        for b in (reject, invalid, valid, read, missing)
    ]


async def verify(client, events):
    hello = await client.initialize()
    assert hello.capabilities.tools.listChanged
    base = await listing(client)
    assert set(base) == set(CORE) | set(CONTROLS)
    for t in base.values():
        assert t.annotations and all(v.get("description") for v in t.inputSchema["properties"].values())
        assert t.outputSchema is None
    result = {"initial_bytes": size(base), "initial_tools": sorted(base), "protocol": hello.protocolVersion}
    resources = {}
    for name in sorted(set(PRIMARY) | set(CONTROLS)):
        uri = AnyUrl(f"isaacsim://tools/{name}/output-schema")
        (content,) = (await client.read_resource(uri)).contents
        assert content.mimeType == "application/schema+json"
        resources[name] = json.loads(content.text)
        assert resources[name] == output_schema(name)
        Draft202012Validator.check_schema(resources[name])
    result["output_resources"] = len(resources)
    mark = len(events)
    await call(client, "load_tools", {"output_schemas": ["get_scene_info"]})
    pinned = await listing(client)
    assert {k for k, t in pinned.items() if t.outputSchema is not None} == {"get_scene_info"}
    assert pinned["get_scene_info"].outputSchema == resources["get_scene_info"]
    await call(client, "load_tools")
    assert await listing(client) == base
    assert len(events) - mark == 2
    result["schema_only_notifications"] = len(events) - mark
    caps = await call(client, "get_capabilities")
    assert caps["data"]["detail"] == "summary"
    assert caps["data"]["mcp_server"]["tool_profile"] == "progressive"
    assert caps["data"]["mcp_server"]["public_tool_count"] == len(base)
    result["runtime"] = caps["data"]["runtime"]
    result["extension"] = caps["data"]["extension"]
    result["commands"] = [caps["command_id"]]

    async def state():
        scene = await call(client, "get_scene_info")
        sim = await call(client, "get_simulation_state")
        result["commands"].extend([scene["command_id"], sim["command_id"]])
        return {
            "prims": scene["data"]["prim_count"],
            "timeline": sim["data"]["timeline_state"],
            "time": sim["data"]["current_time"],
        }

    result["before"] = await state()
    result["recovery_checks"] = await verify_recovery(client)
    result["invalid_plan_steps"] = await verify_plans(client)
    menu = (await call(client, "discover_tools"))["data"]["groups"]
    assert {item["group"] for item in menu} == set(MEMBERS)
    scanned = {}
    views = 0
    for group in MEMBERS:
        listed = (await call(client, "discover_tools", {"group": group}))["data"]["tools"]
        assert [t["name"] for t in listed] == list(MEMBERS[group])
        await call(client, "load_tools", {"groups": [group]})
        current = await listing(client)
        assert set(current) == set(base) | set(MEMBERS[group])
        for name in MEMBERS[group]:
            assert name not in scanned
            entry = {"group": group, "views": []}
            canonical = current[name]
            Draft202012Validator.check_schema(canonical.inputSchema)
            assert canonical.outputSchema is None
            for sel in variants(canonical):
                req = {"name": name, "selectors": sel}
                b = await call(client, "discover_tools", req)
                schema = b["data"]["inputSchema"]
                hints = b["data"]["annotations"]
                assert set(hints) == {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"}
                assert all(type(value) is bool for value in hints.values())
                assert all(v.get("description") for v in schema["properties"].values())
                assert "outputSchema" not in b["data"]
                out = await call(client, "discover_tools", {**req, "schema": "output"})
                assert out["data"] == {"name": name, "outputSchema": resources[name], "dispatched": False}
                Draft202012Validator.check_schema(schema)
                assert schema["additionalProperties"] is False
                assert set(schema.get("required", [])) <= schema["properties"].keys()
                for k, v in sel.items():
                    assert schema["properties"][k]["enum"] == [v]
                if sel:
                    await call(client, "load_tools", {"tools": [req]})
                public = (await listing(client))[name] if sel else canonical
                assert public.inputSchema == schema and public.outputSchema is None
                assert public.annotations.model_dump(exclude_none=True) == hints
                assert public.description == b["data"]["description"]
                entry["views"].append(
                    {
                        "selectors": sel,
                        "fields": list(schema["properties"]),
                        "required": schema.get("required", []),
                        "annotations": hints,
                        "description": public.description,
                    }
                )
                views += 1
            bad = await call(
                client, "preflight_plan", {"steps": [{"name": name, "arguments": {"preveiw": True}}]}, "error"
            )
            assert bad["code"] == "PLAN_INVALID" and bad["data"]["dispatched"] is False
            entry["unknown_field_blocked"] = True
            scanned[name] = entry
    assert set(scanned) == set(PRIMARY)
    for alias, target in ALIASES.items():
        denied = await call(client, "preflight_plan", {"steps": [{"name": alias, "arguments": {}}]}, "error")
        assert denied["code"] == "PLAN_INVALID" and not denied["data"]["dispatched"]
        scanned[alias] = {"alias_of": target, "group": PRIMARY[target], "blocked": True}
    assert set(scanned) == set(all_tool_names())
    await call(client, "load_tools", {})
    assert set(await listing(client)) == set(base)
    assert events
    result.update(
        groups=len(MEMBERS),
        canonical=len(PRIMARY),
        aliases=len(ALIASES),
        views=views,
        tools=scanned,
        notifications=len(events),
    )
    result["after"] = await state()
    assert result["before"]["prims"] == result["after"]["prims"]
    assert result["before"]["timeline"] == result["after"]["timeline"]
    if result["before"]["timeline"] == "stopped":
        assert result["before"]["time"] == result["after"]["time"]
    return result


async def main(port: int, out: Path):
    events = []

    async def on_message(msg):
        if getattr(getattr(msg, "root", None), "method", "") == "notifications/tools/list_changed":
            events.append(1)

    out.parent.mkdir(exist_ok=True, parents=True)
    with out.with_suffix(".log").open("w", encoding="utf8") as err:
        async with stdio_client(settings(port), errlog=err) as (r, w):
            async with ClientSession(r, w, message_handler=on_message) as client:
                report = await verify(client, events)
    out.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"tools", "commands"}}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(main(args.port, args.out))
