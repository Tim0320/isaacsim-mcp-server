# MIT License
#
# Copyright (c) 2023-2025 omni-mcp
# Copyright (c) 2026 whats2000
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""MCP tool modules for Isaac Sim."""

from __future__ import annotations

import asyncio
import functools
import inspect
import json
import re
import time
from inspect import Parameter, Signature
from typing import TYPE_CHECKING, Annotated, Any, Callable, Optional, get_origin, get_type_hints

from mcp.server.fastmcp.utilities.func_metadata import FuncMetadata
from mcp.types import CallToolResult, ImageContent, TextContent
from pydantic import Field

from isaac_mcp.client_preflight import ClientPreflightRejected, validate_tool_call
from isaac_mcp.command_context import command_id_var, idempotency_key_var
from isaac_mcp.disclosure.schemas import SELECTORS
from isaac_mcp.output_contract import ToolOutput, inline_outputs, output_schema, register_schema_resource
from isaac_mcp.recovery import add_recovery
from isaac_mcp.responses import NativeImageResponse, normalize_response
from isaac_mcp.runtime_status import IsaacRuntimeUnavailableError
from isaac_mcp.tool_limits import apply_limits
from isaac_mcp.tool_profiles import ADDED_CONSOLIDATED_TOOLS, REPLACED_LEGACY_TOOLS, resolve_tool_profile
from isaac_mcp.tool_semantics import CALL_FIELDS, annotate_inputs, annotations_for, describe

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

    from isaac_mcp.connection import IsaacConnection


def register_all_tools(mcp: FastMCP, get_connection: Callable[[], IsaacConnection]) -> None:
    """Register all MCP tools from submodules.

    Args:
        mcp: FastMCP server instance.
        get_connection: Callable that returns an IsaacConnection.
    """
    from . import (
        artifacts,
        assets,
        capabilities,
        consolidated,
        controllers,
        graphs,
        humans,
        jobs,
        lighting,
        materials,
        motion,
        objects,
        physics,
        replicator,
        robots,
        ros2,
        scene,
        sensors,
        simulation,
    )

    schema_mcp = _ResponseSchemaMCP(mcp)
    profile = resolve_tool_profile()
    inline = inline_outputs()
    schema_mcp.tool_profile = profile
    runtime_aware_connection = _runtime_aware_connection_provider(get_connection)

    for module in [
        capabilities,
        controllers,
        artifacts,
        scene,
        objects,
        physics,
        replicator,
        ros2,
        humans,
        jobs,
        lighting,
        robots,
        motion,
        sensors,
        materials,
        assets,
        simulation,
        graphs,
        consolidated,
    ]:
        module.register_tools(schema_mcp, runtime_aware_connection)

    hidden = (
        ADDED_CONSOLIDATED_TOOLS
        if profile == "legacy"
        else REPLACED_LEGACY_TOOLS
        if profile in {"consolidated", "progressive"}
        else ()
    )
    for name in hidden:
        _remove_registered_tool(mcp, name)

    manager = getattr(mcp, "_tool_manager", None)
    if manager is not None:
        for tool in manager.list_tools():
            if tool.name not in schema_mcp._original_tools:
                continue
            tool.parameters["additionalProperties"] = False
            if tool.parameters.get("title") == f"{tool.name}Arguments":
                tool.parameters.pop("title")
            apply_limits(tool.name, tool.parameters)
            tool.annotations = annotations_for(tool.name)
            annotate_inputs(tool.name, tool.parameters)
            # Fixed profiles accept mixed case for these two USD layer commands.
            # Advertise their canonical spellings without narrowing that interface.
            if "action" in SELECTORS.get(tool.name, {}):
                options = ", ".join(SELECTORS[tool.name]["action"])
                tool.parameters["properties"]["action"]["description"] = f"Choose {options}."
            tool.description = describe(tool.name, tool.description or "")
            for key, prop in tool.parameters["properties"].items():
                if prop.get("title") == key.replace("_", " ").title():
                    prop.pop("title")
            if profile in {"consolidated", "progressive"}:
                tool.description = _canonical_help(tool.description or "")
                for prop in tool.parameters["properties"].values():
                    if "description" in prop:
                        prop["description"] = _canonical_help(prop["description"])
            # Retain the generated input model and validate the actual wire envelope.
            tool.fn_metadata = _StrictMetadata(
                **vars(tool.fn_metadata), tool_name=tool.name, input_schema=tool.parameters
            )
            tool.fn_metadata.output_model = ToolOutput
            tool.fn_metadata.output_schema = output_schema(tool.name) if inline else None
            tool.fn_metadata.wrap_output = False
            tool.__dict__.pop("output_schema", None)
        names = {tool.name for tool in manager.list_tools() if tool.name in schema_mcp._original_tools}
        if profile == "progressive":
            from isaac_mcp.disclosure.controls import CONTROLS

            names.update(CONTROLS)
        register_schema_resource(mcp, names)
    if profile == "progressive":
        from isaac_mcp.disclosure.server import install

        install(mcp, inline=inline)


_HELP_ALIASES = {
    "list_available_robots": "robot_library(action=list)",
    "set_joint_positions": "set_joint_command(mode=position)",
    "get_joint_positions": "get_joint_state",
    "get_prim_info": "query_prim(action=get)",
    "play_simulation": "control_timeline(action=play)",
    "stop_simulation": "control_timeline(action=stop)",
    "get_job_status": "job_control(action=get)",
    "cancel_job": "job_control(action=cancel)",
}
_HELP_NAME = re.compile(r"(?<![.\w])(" + "|".join(_HELP_ALIASES) + r")\b")


def _canonical_help(description: str) -> str:
    """Keep raw command IDs such as sensors.capture_image intact."""
    return _HELP_NAME.sub(lambda match: _HELP_ALIASES[match[0]], description)


class _StrictMetadata(FuncMetadata):
    """Validate the original wire object before FastMCP can discard or coerce fields."""

    tool_name: str
    input_schema: dict[str, Any]

    def convert_result(self, result: Any) -> Any:
        # FastMCP skips model validation when the advertised schema is absent.
        if isinstance(result, CallToolResult) and self.output_schema is None:
            ToolOutput.model_validate(result.structuredContent)
        return super().convert_result(result)

    def pre_parse_json(self, data: dict[str, Any]) -> dict[str, Any]:
        # In particular an optional path containing "null" must stay a string.
        return data

    async def call_fn_with_arg_validation(
        self,
        fn: Callable[..., Any],
        fn_is_async: bool,
        arguments_to_validate: dict[str, Any],
        arguments_to_pass_directly: dict[str, Any] | None,
    ) -> Any:
        try:
            validate_tool_call(self.tool_name, arguments_to_validate, self.input_schema)
        except ClientPreflightRejected as exc:
            cid = arguments_to_validate.get("command_id")
            return _serialize_tool_response(
                {
                    "status": "error",
                    "code": "INVALID_ARGUMENT",
                    "message": exc.message,
                    "data": {"reason": exc.code, "dispatched": False},
                },
                0.0,
                command_id=cid if isinstance(cid, str) else None,
                native_results=True,
            )
        return await super().call_fn_with_arg_validation(
            fn, fn_is_async, arguments_to_validate, arguments_to_pass_directly
        )


def _remove_registered_tool(mcp: FastMCP, name: str) -> None:
    """Remove a tool from real FastMCP or the lightweight contract-test fake."""
    manager = getattr(mcp, "_tool_manager", None)
    if manager is not None and hasattr(manager, "remove_tool"):
        manager.remove_tool(name)
        return
    tools = getattr(mcp, "tools", None)
    if isinstance(tools, dict):
        tools.pop(name, None)
        return
    raise TypeError(f"MCP implementation cannot remove profile-hidden tool {name!r}")


class _RuntimeAwareConnection:
    """Keep legacy tool-local catch blocks from discarding runtime diagnostics."""

    def __init__(self, connection: IsaacConnection | None, unavailable: IsaacRuntimeUnavailableError | None = None):
        self._connection = connection
        self._unavailable = unavailable

    def __getattr__(self, name: str) -> Any:
        if self._connection is not None:
            return getattr(self._connection, name)
        if name == "port" and self._unavailable is not None:
            return self._unavailable.status.get("port", 8766)
        raise AttributeError(name)

    def send_command(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        if self._unavailable is not None:
            return self._unavailable.to_response()
        if self._connection is None:  # pragma: no cover - guarded by provider construction
            raise RuntimeError("runtime-aware connection has no underlying connection")
        try:
            return self._connection.send_command(*args, **kwargs)
        except IsaacRuntimeUnavailableError as exc:
            return exc.to_response()


def _runtime_aware_connection_provider(
    get_connection: Callable[[], IsaacConnection],
) -> Callable[[], _RuntimeAwareConnection]:
    def provide() -> _RuntimeAwareConnection:
        try:
            return _RuntimeAwareConnection(get_connection())
        except IsaacRuntimeUnavailableError as exc:
            return _RuntimeAwareConnection(None, exc)

    return provide


def _serialize_tool_response(
    value: Any,
    elapsed_ms: float,
    *,
    command_id: str | None = None,
    native_results: bool = False,
    tool_name: str = "",
    arguments: dict[str, Any] | None = None,
) -> str | CallToolResult:
    """Serialize one tool outcome without losing its caller correlation ID.

    A downstream transport response is authoritative for its own ``command_id``.
    If it disagrees with the MCP caller, retain that value and make the mismatch
    visible instead of silently substituting the caller value.
    """
    native_image = value if isinstance(value, NativeImageResponse) else None
    response = native_image.response if native_image is not None else value
    envelope = normalize_response(
        response,
        command_id=command_id,
        timing={"mcp_tool_ms": round(elapsed_ms, 3)},
    )
    if command_id is not None and envelope["command_id"] != str(command_id):
        envelope["warnings"].append(
            "COMMAND_ID_MISMATCH: caller command_id "
            f"{command_id!r} differs from downstream command_id {envelope['command_id']!r}; "
            "the downstream value was preserved."
        )
    if native_results:
        add_recovery(envelope, tool_name, arguments)
    serialized = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    failed = envelope["status"] in {"error", "timeout", "unsupported"} or (
        envelope["status"] == "cancelled" and envelope["code"] not in {"JOB_CANCELLED", "MOTION_CANCELLED"}
    )
    if native_image is None and not native_results:
        return serialized
    blocks: list[TextContent | ImageContent] = [TextContent(type="text", text=serialized)]
    if native_image is not None:
        blocks.append(ImageContent(type="image", data=native_image.data_base64, mimeType=native_image.mime_type))
    return CallToolResult(content=blocks, structuredContent={**envelope, "result": serialized}, isError=failed)


def _argument_descriptions(function: Callable[..., Any]) -> dict[str, str]:
    """Extract Google-style Args without changing a function's validation."""
    descriptions: dict[str, str] = {}
    in_args = False
    current: str | None = None
    for line in inspect.cleandoc(function.__doc__ or "").splitlines():
        if line.strip() in {"Args:", "Parameters:"}:
            in_args = True
            continue
        if not in_args:
            continue
        if line and not line[0].isspace():
            break
        match = re.match(r"\s+(\w+)(?:\s*\([^)]*\))?:\s*(.*)", line)
        if match:
            current = match.group(1)
            descriptions[current] = match.group(2).strip()
        elif current and line.strip():
            descriptions[current] += " " + line.strip()
    return descriptions


def _wrap_tool(
    function: Callable[..., Any], *, native_results: bool = False, tool_name: str = ""
) -> Callable[..., Any]:
    def enter_command_context(kwargs: dict[str, Any]) -> tuple[Any, Any]:
        command_id = kwargs.pop("command_id", None)
        idempotency_key = kwargs.pop("idempotency_key", None)
        return command_id_var.set(command_id), idempotency_key_var.set(idempotency_key)

    def exit_command_context(tokens: tuple[Any, Any]) -> None:
        command_id_var.reset(tokens[0])
        idempotency_key_var.reset(tokens[1])

    if inspect.iscoroutinefunction(function):

        @functools.wraps(function)
        async def async_wrapped(*args: Any, **kwargs: Any) -> Any:
            started = time.perf_counter()
            command_id = kwargs.get("command_id")
            tokens = enter_command_context(kwargs)
            try:
                value = await function(*args, **kwargs)
            except asyncio.CancelledError:
                value = {"status": "cancelled", "code": "CANCELLED", "message": "Tool execution was cancelled"}
            except TimeoutError as exc:
                value = {"status": "timeout", "code": "TIMEOUT", "message": str(exc)}
            except IsaacRuntimeUnavailableError as exc:
                value = exc.to_response()
            except Exception as exc:
                value = {"status": "error", "code": "MCP_TOOL_ERROR", "message": str(exc)}
            finally:
                exit_command_context(tokens)
            return _serialize_tool_response(
                value,
                (time.perf_counter() - started) * 1000,
                command_id=command_id,
                native_results=native_results,
                tool_name=tool_name,
                arguments=kwargs,
            )

        wrapped = async_wrapped

    else:

        @functools.wraps(function)
        def sync_wrapped(*args: Any, **kwargs: Any) -> Any:
            started = time.perf_counter()
            command_id = kwargs.get("command_id")
            tokens = enter_command_context(kwargs)
            try:
                value = function(*args, **kwargs)
            except TimeoutError as exc:
                value = {"status": "timeout", "code": "TIMEOUT", "message": str(exc)}
            except IsaacRuntimeUnavailableError as exc:
                value = exc.to_response()
            except Exception as exc:
                value = {"status": "error", "code": "MCP_TOOL_ERROR", "message": str(exc)}
            finally:
                exit_command_context(tokens)
            return _serialize_tool_response(
                value,
                (time.perf_counter() - started) * 1000,
                command_id=command_id,
                native_results=native_results,
                tool_name=tool_name,
                arguments=kwargs,
            )

        wrapped = sync_wrapped

    original = inspect.signature(function)
    try:
        resolved_hints = get_type_hints(function, include_extras=True)
    except (NameError, TypeError):
        resolved_hints = {}
    descriptions = _argument_descriptions(function)
    parameters = []
    for parameter in original.parameters.values():
        annotation = resolved_hints.get(parameter.name, parameter.annotation)
        if (
            descriptions.get(parameter.name)
            and annotation is not Parameter.empty
            and get_origin(annotation) is not Annotated
        ):
            annotation = Annotated[annotation, Field(description=descriptions[parameter.name])]
        parameters.append(parameter.replace(annotation=annotation))
    insertion = len(parameters)
    for index, parameter in enumerate(parameters):
        if parameter.kind in (Parameter.VAR_KEYWORD,):
            insertion = index
            break
    metadata = [
        Parameter(
            "command_id",
            kind=Parameter.KEYWORD_ONLY,
            default=None,
            annotation=Annotated[Optional[str], Field(description=CALL_FIELDS["command_id"])],
        ),
        Parameter(
            "idempotency_key",
            kind=Parameter.KEYWORD_ONLY,
            default=None,
            annotation=Annotated[
                Optional[str],
                Field(description=CALL_FIELDS["idempotency_key"]),
            ],
        ),
    ]
    wrapped.__signature__ = Signature(
        parameters[:insertion] + metadata + parameters[insertion:],
        return_annotation=resolved_hints.get("return", str),
    )
    # Field descriptions already live in inputSchema. Keep trailing examples,
    # side effects and safety instructions even if they follow the Args block.
    doc = inspect.cleandoc(function.__doc__ or "")
    if descriptions:
        doc = re.sub(r"(?m)^(?:Args|Parameters):[ \t]*\n(?:[ \t]+[^\n]*\n?|\n)*", "", doc)
    wrapped.__doc__ = doc.rstrip()
    return wrapped


class _ResponseSchemaMCP:
    """Proxy FastMCP so every registered tool receives the same envelope."""

    def __init__(self, mcp: FastMCP) -> None:
        self._mcp = mcp
        self._original_tools: dict[str, Callable[..., Any]] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._mcp, name)

    def tool(self, *args: Any, **kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        register = self._mcp.tool(*args, **kwargs)

        def decorator(function: Callable[..., Any]) -> Callable[..., Any]:
            name = args[0] if args else kwargs.get("name") or function.__name__
            self._original_tools[str(name)] = function
            return register(
                _wrap_tool(function, native_results=hasattr(self._mcp, "_tool_manager"), tool_name=str(name))
            )

        return decorator

    def call_registered_tool(self, name: str, **kwargs: Any) -> Any:
        """Invoke an unwrapped tool implementation for consolidated dispatch."""
        try:
            function = self._original_tools[name]
        except KeyError as exc:
            raise KeyError(f"unknown registered tool {name!r}") from exc
        return function(**kwargs)
