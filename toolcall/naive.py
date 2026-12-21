"""Naive implementations that reproduce the reported failures.

These are deliberately wrong. They exist so the bug can be demonstrated and
regressed: the test suite asserts that each one fails and that the guard does not.
Do not use them in a real agent loop.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from .chunks import ToolCallChunk


def naive_execute_stream(chunks: list[ToolCallChunk], tool: Callable[..., Any]) -> Any:
    """BUG #35514: executes on the first chunk that carries a name, with whatever
    arguments have arrived so far. ``args=""`` becomes ``{}``."""
    for chunk in chunks:
        if chunk.name:
            args = json.loads(chunk.args) if chunk.args else {}
            return tool(**args)
    return None


def naive_run(tool: Callable[..., Any], args: dict[str, Any]) -> Any:
    """BUG #24042: a tool exception propagates and kills the caller."""
    return tool(**args)


def naive_coerce(args: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """BUG #36603: turns a numeric string into an integer instead of reporting a
    deterministic type error."""
    out = dict(args)
    for key, prop in (schema.get("properties") or {}).items():
        if key in out and prop.get("type") == "integer":
            value = out[key]
            if isinstance(value, str) and value.strip().lstrip("-").isdigit():
                out[key] = int(value)
    return out


def naive_handle_no_tool(calls: list[dict[str, Any]], tool: Callable[..., Any]) -> dict[str, Any]:
    """BUG #36349: no tool call is reported as success."""
    if not calls:
        return {"ok": True, "tool": None, "result": None}
    return tool(**calls[0]["args"])
