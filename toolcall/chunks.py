"""Streamed tool-call reassembly.

The bug this fixes: a streamed tool call arrives in fragments, and the first fragment
often carries the name but no arguments (``args=""``). Parsing that as ``{}`` and
executing it runs the tool with an empty argument object before the real arguments
arrive. This module never emits a call early: arguments are accumulated per call id
and only handed back when the stream ends and the accumulated JSON parses.
"""

from __future__ import annotations

import json

from .repair import prepare_json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCallChunk:
    """One fragment of a streamed tool call.

    ``call_id`` may be empty when the provider only sends the id on the first chunk;
    fragments without an id are attached to the call they belong to (see ``feed``).
    """

    call_id: str = ""
    name: str | None = None
    args: str = ""
    index: int = 0


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    args: str
    fragment_count: int
    repairs: tuple[str, ...] = ()


class IncompleteToolCall(Exception):
    """Raised by ``CallAssembler.finish`` when at least one call is not complete.

    ``complete`` holds the calls that did finish; ``incomplete`` holds
    ``(call_id, name, text, reason)`` for the rest.
    """

    def __init__(self, complete: list[ToolCall], incomplete: list[tuple[str, str, str, str]]):
        self.complete = complete
        self.incomplete = incomplete
        super().__init__(f"{len(incomplete)} incomplete tool call(s)")


@dataclass
class _State:
    name: str | None = None
    fragments: list[str] = field(default_factory=list)


class CallAssembler:
    """Accumulates streamed tool-call fragments and closes them at end of stream.

    Usage::

        asm = CallAssembler()
        for chunk in chunks:
            asm.feed(chunk)
        calls = asm.finish()   # raises IncompleteToolCall if anything is missing
    """

    def __init__(self) -> None:
        self._states: dict[str, _State] = {}
        self._order: list[str] = []

    def feed(self, chunk: ToolCallChunk) -> None:
        if not isinstance(chunk, ToolCallChunk):
            raise TypeError("chunk must be a ToolCallChunk")

        if chunk.call_id:
            cid = chunk.call_id
            if cid not in self._states:
                self._states[cid] = _State()
                self._order.append(cid)
            state = self._states[cid]
            if chunk.name and not state.name:
                state.name = chunk.name
            if chunk.args:
                state.fragments.append(chunk.args)
            return

        # Fragment without an id. It is only unambiguous when one call is pending;
        # with several pending calls the provider must repeat the call id.
        if not self._states:
            raise ValueError("fragment without call_id and no pending call")
        if len(self._states) > 1:
            raise ValueError(
                "fragment without call_id while multiple calls are pending; pass the call_id"
            )
        cid = next(iter(self._states))
        state = self._states[cid]
        if chunk.name and not state.name:
            state.name = chunk.name
        if chunk.args:
            state.fragments.append(chunk.args)

    def pending(self) -> list[dict[str, Any]]:
        out = []
        for cid in self._order:
            state = self._states[cid]
            out.append(
                {
                    "call_id": cid,
                    "name": state.name,
                    "characters": sum(len(f) for f in state.fragments),
                    "fragments": len(state.fragments),
                }
            )
        return out

    def finish(self) -> list[ToolCall]:
        """Close every call. Returns complete calls; raises if any are incomplete.

        A call with an empty argument string is incomplete, never `{}`. That single
        rule is what stops the empty-`{}` execution.
        """
        complete: list[ToolCall] = []
        incomplete: list[tuple[str, str, str, str]] = []

        for cid in self._order:
            state = self._states[cid]
            text = "".join(state.fragments)
            if not text.strip():
                incomplete.append((cid, state.name or "", text, "empty_args"))
                continue
            candidate, repairs = prepare_json(text)
            try:
                parsed = json.loads(candidate, parse_constant=_reject_constant)
            except (json.JSONDecodeError, ValueError) as exc:
                incomplete.append((cid, state.name or "", text, f"invalid_json: {exc}"))
                continue
            if not isinstance(parsed, dict):
                incomplete.append((cid, state.name or "", text, "args_not_object"))
                continue
            complete.append(
                ToolCall(cid, state.name or "", candidate, len(state.fragments), tuple(repairs))
            )

        if incomplete:
            raise IncompleteToolCall(complete, incomplete)
        return complete


def _reject_constant(value: str) -> Any:
    # NaN/Infinity are not JSON. Accepting them would silently change the payload.
    raise ValueError(f"non-standard JSON constant: {value}")


def complete_now(assembler: CallAssembler) -> list[ToolCall]:
    """Close only the calls whose accumulated JSON already parses.

    Only call this when the caller knows no further fragments will arrive. Normal
    streaming code should use :meth:`CallAssembler.finish` at end of stream.
    """
    complete: list[ToolCall] = []
    for cid in list(assembler._order):
        state = assembler._states[cid]
        text = "".join(state.fragments)
        if not text.strip():
            continue
        candidate, repairs = prepare_json(text)
        try:
            parsed = json.loads(candidate, parse_constant=_reject_constant)
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(parsed, dict):
            continue
        complete.append(
            ToolCall(cid, state.name or "", candidate, len(state.fragments), tuple(repairs))
        )
        del assembler._states[cid]
        assembler._order.remove(cid)
    return complete
