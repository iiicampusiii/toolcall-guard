"""High-level helpers: validate, run and stream with the guard in the path."""

from __future__ import annotations

import json
from typing import Any, Callable, Sequence

from .chunks import CallAssembler, IncompleteToolCall, ToolCall, ToolCallChunk
from .observe import require_tool_call, run_tool
from .repair import RepairError, repair_json


def run_call(call: dict[str, Any], tools: dict[str, Callable[..., Any]],
             schema: dict | None = None) -> dict[str, Any]:
    """Execute one ``{"name": ..., "args": {...}}`` call and return an observation."""
    name = call.get("name")
    if not isinstance(name, str):
        return {
            "ok": False,
            "tool": name,
            "error": {
                "code": "invalid_tool_call",
                "message": "tool call name must be a string",
                "recoverable": True,
                "hint": "Send an object with a string name and an object of arguments.",
            },
        }
    if name not in tools:
        return {
            "ok": False,
            "tool": name,
            "error": {
                "code": "unknown_tool",
                "message": f"tool {name!r} is not available",
                "recoverable": True,
                "hint": "Call only tools the model was given.",
            },
        }
    if "args" not in call or call["args"] is None:
        return {
            "ok": False,
            "tool": name,
            "error": {
                "code": "invalid_arguments",
                "message": "call has no object argument",
                "recoverable": True,
                "hint": "The tool call must carry a JSON object of arguments.",
            },
        }
    args = call["args"]
    if not isinstance(args, dict):
        return {
            "ok": False,
            "tool": name,
            "error": {
                "code": "invalid_arguments",
                "message": f"arguments must be a JSON object, got {type(args).__name__}",
                "recoverable": True,
                "hint": "Send arguments as an object, not a scalar or an array.",
            },
        }
    return run_tool(name, args, tools[name], schema)


def _coerce_chunk(chunk: dict[str, Any]) -> ToolCallChunk:
    """Build a ToolCallChunk from a dict, rejecting unknown keys or wrong types."""
    if not isinstance(chunk, dict):
        raise ValueError("each chunk must be a ToolCallChunk or a JSON object")
    unknown = set(chunk) - {"call_id", "name", "args", "index"}
    if unknown:
        raise ValueError(f"chunk has unknown keys: {sorted(unknown)}")
    missing = {"call_id", "name", "args", "index"} - set(chunk)
    if missing:
        raise ValueError(f"chunk is missing keys: {sorted(missing)}")
    call_id = chunk["call_id"]
    name = chunk["name"]
    args = chunk["args"]
    position = chunk["index"]
    if not isinstance(call_id, str):
        raise ValueError("chunk call_id must be a string")
    if name is not None and not isinstance(name, str):
        raise ValueError("chunk name must be a string or null")
    if not isinstance(args, str):
        raise ValueError("chunk args must be a string")
    if not isinstance(position, int) or isinstance(position, bool):
        raise ValueError("chunk index must be an integer")
    return ToolCallChunk(call_id=call_id, name=name, args=args, index=position)


def run_stream(chunks: Sequence[ToolCallChunk | dict[str, Any]],
              tools: dict[str, Callable[..., Any]],
              schema: dict | None = None) -> list[dict[str, Any]]:
    """Reassemble a stream, then run only complete calls.

    Incomplete calls become observations with code ``incomplete_tool_call``; they are
    never executed with partial arguments. A dict chunk with unknown keys, missing
    keys, or wrong types raises ValueError; the CLI turns that into exit 2.
    """
    assembler = CallAssembler()
    for chunk in chunks:
        if isinstance(chunk, dict):
            chunk = _coerce_chunk(chunk)
        assembler.feed(chunk)

    try:
        calls = assembler.finish()
    except IncompleteToolCall as exc:
        observations = [
            {
                "ok": False,
                "tool": name or None,
                "error": {
                    "code": "incomplete_tool_call",
                    "message": f"tool call {cid} was not complete ({reason})",
                    "recoverable": True,
                    "hint": "Wait for the rest of the stream or request the call again. Do not execute with partial arguments.",
                },
            }
            for cid, name, _text, reason in exc.incomplete
        ]
        observations.extend(_run_complete(exc.complete, tools, schema))
        return observations

    if not calls:
        return [
            {
                "ok": False,
                "tool": None,
                "error": {
                    "code": "no_tool_call",
                    "message": "the stream produced no complete tool call",
                    "recoverable": True,
                    "hint": "Wait for a tool call or allow a direct answer. Do not treat an empty stream as success.",
                },
            }
        ]

    return _run_complete(calls, tools, schema)


def _run_complete(calls: list[ToolCall], tools: dict[str, Callable[..., Any]],
                  schema: dict | None = None) -> list[dict[str, Any]]:
    observations: list[dict[str, Any]] = []
    for call in calls:
        repairs = list(call.repairs)
        try:
            args = json.loads(call.args)
        except (json.JSONDecodeError, ValueError):
            try:
                args, extra = repair_json(call.args)
                repairs.extend(extra)
            except RepairError:
                observations.append(
                    {
                        "ok": False,
                        "tool": call.name,
                        "error": {
                            "code": "invalid_arguments",
                            "message": "tool call arguments are not valid JSON",
                            "recoverable": True,
                            "hint": "Ask for valid JSON arguments; do not execute with unparsed text.",
                        },
                    }
                )
                continue
        observation = run_call({"name": call.name, "args": args}, tools, schema)
        if repairs:
            observation["repairs"] = repairs
        observations.append(observation)
    return observations


def check_calls(calls: list[dict[str, Any]], tool_names: list[str]) -> dict[str, Any]:
    """Explicit missing/ambiguous/unknown tool detection (no silent success)."""
    return require_tool_call(calls, tool_names)
