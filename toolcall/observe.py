"""Turn tool outcomes and tool-call problems into observations a model can read.

The failure this fixes: a tool exception ends the whole run, and a model that never
calls a tool gets a silent success. Here every outcome is a dict with ``ok`` and, on
failure, a structured ``error`` with a machine-readable ``code``.
"""

from __future__ import annotations

import inspect
import json
from typing import Any, Callable

from .validate import validate

MAX_MESSAGE = 2000


def _failure(tool: str | None, code: str, message: str, *, errors: list[str] | None = None,
             recoverable: bool = True, hint: str | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {
        "code": code,
        "message": message[:MAX_MESSAGE],
        "recoverable": recoverable,
    }
    if errors:
        error["errors"] = errors
    if hint:
        error["hint"] = hint
    return {"ok": False, "tool": tool, "error": error}


def run_tool(tool: str, args: dict[str, Any], func: Callable[..., Any],
             schema: dict | None = None) -> dict[str, Any]:
    """Validate, bind, execute. Never raises for tool or argument problems."""
    if not isinstance(args, dict):
        return _failure(
            tool,
            "invalid_arguments",
            f"arguments must be a JSON object, got {type(args).__name__}",
            hint="Send arguments as an object, not a scalar or an array.",
        )

    if schema is not None:
        try:
            errors = validate(args, schema)
        except Exception as exc:  # noqa: BLE001 — a malformed schema must not escape
            return _failure(
                tool,
                "invalid_arguments",
                f"schema could not be applied: {exc}",
                hint="Check the schema; it must be a valid object with supported keywords.",
            )
        if errors:
            return _failure(
                tool,
                "invalid_arguments",
                "arguments failed schema validation; the tool was not executed",
                errors=errors,
                hint="Fix the arguments and call again. Do not coerce values to make them pass.",
            )

    try:
        signature = inspect.signature(func)
        signature.bind(**args)
    except (TypeError, ValueError) as exc:
        return _failure(
            tool,
            "argument_binding",
            f"arguments do not match the tool signature: {exc}",
            recoverable=True,
            hint="Check the argument names and types against the tool definition.",
        )

    try:
        result = func(**args)
    except Exception as exc:  # noqa: BLE001 — the whole point is to contain this
        return _failure(
            tool,
            "tool_error",
            f"{type(exc).__name__}: {exc}",
            recoverable=True,
            hint="The tool raised an error. Read it and decide: retry, use another tool, or report it.",
        )

    return {"ok": True, "tool": tool, "args": args, "result": result, "truncated": False}


def _normalise_call(call: Any) -> dict[str, Any]:
    """Accept a mapping or a ToolCall-like object with ``name``/``args``."""
    name = getattr(call, "name", None)
    if name is not None and hasattr(call, "args"):
        args = call.args
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = None
        return {"name": name, "args": args}
    return call


def require_tool_call(calls: list[Any], tool_names: list[str]) -> dict[str, Any]:
    """Return the single valid call, or an explicit error for a missing/ambiguous call."""
    calls = [_normalise_call(call) for call in calls]
    if not isinstance(tool_names, (list, tuple)) or not all(isinstance(name, str) for name in tool_names):
        return _failure(
            None,
            "invalid_tool_call",
            "tool names must be a list of strings",
            hint="Pass a list or tuple of tool names.",
        )
    allowed = set(tool_names)

    for call in calls:
        if not isinstance(call, dict):
            return _failure(
                None,
                "invalid_tool_call",
                "each tool call must be a JSON object",
                hint="Send an object with a name and an object of arguments.",
            )
        if not isinstance(call.get("name"), str):
            return _failure(
                None,
                "invalid_tool_call",
                "tool call name must be a string",
                hint="Send an object with a string name and an object of arguments.",
            )

    if not calls:
        return _failure(
            None,
            "no_tool_call",
            "the model produced no tool call",
            hint="Ask for a tool call, or allow a direct answer. Do not treat this as success.",
        )

    if len(calls) != 1:
        names = ", ".join(str(call.get("name")) for call in calls)
        return _failure(
            None,
            "ambiguous_tool_call",
            f"expected exactly one tool call, got {len(calls)}: {names}",
            hint="Ask for exactly one tool call.",
        )

    call = calls[0]
    if not isinstance(call.get("args"), dict):
        return _failure(
            None,
            "invalid_arguments",
            "tool call arguments must be a JSON object",
            hint="The call must carry an object of arguments before it can be accepted.",
        )
    if call.get("name") not in allowed:
        return _failure(
            None,
            "unknown_tool",
            f"tool call not in the tool list: {call.get('name')}",
            hint="Call only tools the model was given.",
        )

    return {"ok": True, "call": call}


def dumps(observation: dict[str, Any]) -> str:
    return json.dumps(observation, ensure_ascii=False, default=str)
