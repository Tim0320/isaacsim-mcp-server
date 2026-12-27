"""Per-MCP-session discovery. No alternate dispatcher for raw commands or code."""

from __future__ import annotations

import json
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any
from weakref import WeakKeyDictionary

import anyio
from jsonschema import Draft202012Validator
from mcp.types import CallToolResult, TextContent, Tool

from isaac_mcp.client_preflight import validate_tool_call
from isaac_mcp.output_contract import output_schema
from isaac_mcp.recovery import add_recovery
from isaac_mcp.responses import normalize_response

from .catalog import CORE, GROUPS, MEMBERS, requires_plan, verify_catalog
from .controls import CONTROLS
from .plan import Step, check_plan, encode, fingerprint, validate_arguments
from .schemas import choices, project
from .search import SearchIndex

active_count: ContextVar[int | None] = ContextVar("active_count", default=None)
PLAN_TTL = 900
MAX_BYTES = 1024 * 1024


@dataclass
class Session:
    selected: dict[str, dict[str, str]] = field(default_factory=dict)
    outputs: frozenset[str] = frozenset()
    pending: list[Step] = field(default_factory=list)
    expires: float = 0
    lock: anyio.Lock = field(default_factory=anyio.Lock)

    def visible(self) -> dict[str, dict]:
        names = {key: {} for key in CORE}
        names.update(self.selected)
        if self.pending:
            step = self.pending[0]
            names[step.name] = step.selectors
        return names


def _reply(data: dict, code: str = "OK", message: str = "", cid: str | None = None) -> CallToolResult:
    failed = code != "OK"
    body = normalize_response(
        {
            "status": "error" if failed else "success",
            "code": code,
            "message": message or "Local operation completed",
            "data": {**data, "dispatched": False},
        },
        command_id=cid,
    )
    add_recovery(body)
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return CallToolResult(
        content=[TextContent(type="text", text=text)], structuredContent={**body, "result": text}, isError=failed
    )


def _accepted(result: Any) -> bool:
    if isinstance(result, CallToolResult):
        if result.isError:
            return False
        output = result.structuredContent
    elif isinstance(result, tuple):
        output = result[1]
    else:
        output = None
    if not isinstance(output, dict):
        return False
    body = output if "status" in output else json.loads(output.get("result", "{}"))
    return body.get("status") == "success" or (
        body.get("status") == "cancelled" and body.get("code") in {"JOB_CANCELLED", "MOTION_CANCELLED"}
    )


class Router:
    def __init__(self, app, *, inline: bool = False):
        self.inline = inline
        self.low = app._mcp_server
        self.invoke = app.call_tool
        self.sessions = WeakKeyDictionary()
        # Used only by direct Python calls outside a transport.
        self.direct = Session()
        self.catalog = {
            t.name: Tool(
                name=t.name,
                description=t.description,
                inputSchema=t.parameters,
                outputSchema=t.output_schema,
                annotations=t.annotations,
                title=t.title,
                icons=t.icons,
                _meta=t.meta,
            )
            for t in app._tool_manager.list_tools()
        }
        verify_catalog(set(self.catalog))
        self.search = SearchIndex(self.catalog)
        # A connectivity check should not send the complete registry by default.
        caps = self.catalog["get_capabilities"].model_copy(deep=True)
        caps.inputSchema["properties"]["detail"]["default"] = "summary"
        self.catalog[caps.name] = caps

    def session(self):
        try:
            client = self.low.request_context.session
        except LookupError:
            return None, self.direct
        if client not in self.sessions:
            self.sessions[client] = Session()
        return client, self.sessions[client]

    async def list_tools(self) -> list[Tool]:
        _, state = self.session()
        tools = [
            project(self.catalog[name], selectors, catalog=self.catalog) for name, selectors in state.visible().items()
        ] + [t.model_copy(deep=True) for t in CONTROLS.values()]
        for tool in tools:
            if tool.outputSchema is None and (self.inline or tool.name in state.outputs):
                tool.outputSchema = output_schema(tool.name)
        return tools

    def discover(self, a: dict) -> CallToolResult:
        if "query" in a:
            if a.keys() - {"query", "group", "limit"}:
                raise ValueError("Search accepts only query, group and limit. Inspect a result separately by name.")
            results, message = self.search.find(a["query"], a.get("group"), int(a.get("limit", 3)))
            return _reply(results, message=message)
        if "limit" in a:
            raise ValueError("limit requires query")
        if not a:
            return _reply(
                {"groups": [{"group": k, "summary": v[0], "count": len(MEMBERS[k])} for k, v in GROUPS.items()]}
            )
        if set(a) == {"group"}:
            return _reply({"tools": [{"name": n, "selectors": choices(self.catalog[n])} for n in MEMBERS[a["group"]]]})
        name = a.get("name")
        if "group" in a or (name not in self.catalog and name not in CONTROLS):
            raise ValueError("Use query for keywords, group for members or name for a canonical tool.")
        selectors = a.get("selectors", {})
        if name in CONTROLS:
            if selectors:
                raise ValueError("Local controls have no selectors")
            view = CONTROLS[name]
        else:
            view = project(self.catalog[name], selectors, catalog=self.catalog)
        mode = a.get("schema", "both" if self.inline else "input")
        data = {"name": name}
        if mode != "output":
            data.update(
                view.model_dump(
                    mode="json", by_alias=True, exclude_none=True, include={"description", "inputSchema", "annotations"}
                )
            )
        if mode != "input":
            data["outputSchema"] = output_schema(name)
        return _reply(data)

    def load(self, s: Session, a: dict) -> CallToolResult:
        selected = {name: {} for group in a.get("groups", []) for name in MEMBERS[group] if name not in CORE}
        seen = set()
        for item in a.get("tools", []):
            name = item["name"]
            if name not in self.catalog or name in seen:
                raise ValueError("Expected distinct canonical tool names")
            selectors = item.get("selectors", {})
            project(self.catalog[name], selectors, catalog=self.catalog)
            selected[name] = dict(selectors)
            seen.add(name)
        outputs = frozenset(a.get("output_schemas", []))
        if outputs.difference(CORE, CONTROLS, selected):
            raise ValueError("output_schemas requires names visible in the replacement selection")
        s.selected = selected
        s.outputs = frozenset() if self.inline else outputs
        return _reply(
            {"loaded": list(selected), "public_tool_count": len(s.visible()) + len(CONTROLS), "plan_cleared": True}
        )

    def local(self, s: Session, name: str, args: dict) -> CallToolResult:
        if name != "discover_tools":
            s.pending.clear()
        if len(encode(args)) > MAX_BYTES:
            raise ValueError("Local request exceeds 1 MiB")
        error = next(Draft202012Validator(CONTROLS[name].inputSchema).iter_errors(args), None)
        if error:
            location = ".".join(map(str, error.absolute_path)) or "arguments"
            raise ValueError(f"{location}: invalid {error.validator}")
        if name == "discover_tools":
            return self.discover(args)
        if name == "load_tools":
            return self.load(s, args)
        checked, errors = check_plan(self.catalog, args["steps"])
        if errors:
            return _reply(
                {"valid": False, "errors": errors, "checked": len(args["steps"])},
                "PLAN_INVALID",
                "Correct all steps before submitting a new plan",
            )
        s.pending = checked
        s.expires = time.monotonic() + PLAN_TTL
        return _reply(
            {
                "valid": True,
                "checked": len(checked),
                "next": checked[0].name,
                "guarded_steps": [i for i, step in enumerate(checked, 1) if step.guarded],
                "ttl_seconds": PLAN_TTL,
                "scope": "static",
                "runtime_checked": False,
                "atomic": False,
            }
        )

    async def route(self, s: Session, name: str, args: dict) -> Any:
        if name in CONTROLS:
            return self.local(s, name, args)
        cid = args.get("command_id") if isinstance(args.get("command_id"), str) else None
        if s.pending and time.monotonic() >= s.expires:
            s.pending.clear()
            return _reply({}, "PLAN_EXPIRED", "Preflight again after verifying state", cid)
        visible = s.visible()
        if name not in visible:
            s.pending.clear()
            return _reply({}, "TOOL_NOT_LOADED", "Load the named tool or preflight an ordered plan", cid)
        validate_tool_call(name, args, project(self.catalog[name], visible[name], catalog=self.catalog).inputSchema)
        validate_arguments(self.catalog, name, args)
        if s.pending:
            if s.pending[0].fingerprint != fingerprint(name, args):
                s.pending.clear()
                return _reply({}, "PLAN_MISMATCH", "Step differs from the preflighted plan. Preflight again.", cid)
        elif requires_plan(name, args):
            return _reply({}, "PLAN_REQUIRED", "Submit preflight_plan before this operation", cid)
        token = active_count.set(len(visible) + len(CONTROLS))
        try:
            try:
                effective = {"detail": "summary", **args} if name == "get_capabilities" else args
                result = await self.invoke(name, effective)
                if s.pending:
                    if _accepted(result):
                        s.pending.pop(0)
                    else:
                        s.pending.clear()
            except (ValueError, TypeError, OverflowError, RecursionError) as exc:
                # Only pre-dispatch errors may report dispatched=false.
                raise RuntimeError("Tool result unavailable. Verify state before retrying.") from exc
            return result
        finally:
            active_count.reset(token)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        client, state = self.session()
        async with state.lock:
            before = (state.visible(), state.outputs)
            try:
                try:
                    return await self.route(state, name, arguments)
                except (ValueError, TypeError, OverflowError, RecursionError) as exc:
                    state.pending.clear()
                    reason = str(exc)[:240] if isinstance(exc, ValueError) else "Invalid argument type or nesting"
                    cid = arguments.get("command_id")
                    return _reply({}, "INVALID_ARGUMENT", reason, cid if isinstance(cid, str) else None)
            except BaseException:
                # Do not leave a permit usable after cancellation or an uncertain send.
                state.pending.clear()
                raise
            finally:
                if client is not None and before != (state.visible(), state.outputs):
                    await client.send_tool_list_changed()


def install(app, *, inline: bool = False) -> None:
    """Bind the same gate to Python, stdio and stateful Streamable HTTP calls."""
    if getattr(app, "_tool_manager", None) is None:
        raise TypeError("progressive requires FastMCP")
    router = Router(app, inline=inline)
    low = app._mcp_server
    app.list_tools = router.list_tools
    app.call_tool = router.call_tool
    low.list_tools()(router.list_tools)
    # The SDK's definition cache is server-wide. Never use it for session input
    # validation. Router validates the effective schema before FastMCP does.
    low.call_tool(validate_input=False)(router.call_tool)
    original = low.get_capabilities

    def capabilities(*args, **kwargs):
        caps = original(*args, **kwargs)
        caps.tools.listChanged = True
        return caps

    low.get_capabilities = capabilities
