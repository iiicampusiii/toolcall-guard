"""Conservative JSON argument repair.

Only transformations that cannot change the meaning of the payload are applied:

* strip a markdown code fence around the JSON,
* strip a UTF-8 BOM,
* remove trailing commas before ``}`` or ``]``.

Everything else — single quotes, unquoted keys, comments, NaN/Infinity and C0 control
characters (U+0000-U+001F) inside strings — is refused; DEL and C1 are JSON-legal and
are not. The repairs already applied and the parser message are reported. Guessing at
those would turn a bad call into a silently different call.
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


class RepairError(ValueError):
    def __init__(self, message: str, repairs: list[str]):
        super().__init__(message)
        self.repairs = repairs


def prepare_json(text: str) -> tuple[str, list[str]]:
    """Return repaired text and the repairs applied. Valid JSON is returned unchanged."""
    repairs: list[str] = []
    value = text

    if value.startswith("\ufeff"):
        value = value[1:]
        repairs.append("stripped_bom")

    match = _FENCE.match(value)
    if match:
        value = match.group(1)
        repairs.append("stripped_markdown_fence")

    # Valid JSON must never be repaired: a comma inside a string is data, not syntax.
    try:
        json.loads(value, parse_constant=_reject_constant)
        return value, repairs
    except (json.JSONDecodeError, ValueError):
        pass

    value, changed = _remove_trailing_commas(value)
    if changed:
        repairs.append("removed_trailing_commas")

    return value, repairs


def repair_json(text: str) -> tuple[Any, list[str]]:
    """Return ``(value, repairs)``. Raises :class:`RepairError` if not repairable."""
    if not isinstance(text, str):
        raise RepairError("argument text is not a string", [])

    repaired, repairs = prepare_json(text)
    if not repaired.strip():
        raise RepairError("empty argument text", repairs)

    try:
        return json.loads(repaired, parse_constant=_reject_constant), repairs
    except (json.JSONDecodeError, ValueError) as exc:
        raise RepairError(f"invalid JSON: {exc}", repairs) from exc


def _remove_trailing_commas(text: str) -> tuple[str, bool]:
    """Remove commas that sit immediately before } or ] outside of strings."""
    out: list[str] = []
    index = 0
    length = len(text)
    in_string = False
    escaped = False
    changed = False

    while index < length:
        char = text[index]
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if char == ",":
            lookahead = index + 1
            while lookahead < length and text[lookahead] in " \t\r\n":
                lookahead += 1
            if lookahead < length and text[lookahead] in "}]":
                changed = True
                index += 1
                continue
        out.append(char)
        index += 1

    return "".join(out), changed


def _reject_constant(value: str) -> Any:
    raise ValueError(f"non-standard JSON constant: {value}")
