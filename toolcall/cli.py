"""Command line interface.

Exit codes:
  0 = ok
  2 = invalid input file, invalid JSON, or invalid arguments/schema
  3 = incomplete tool call at end of stream
  4 = no tool call, unknown tool, ambiguous tool call, or malformed call shape
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .chunks import CallAssembler, IncompleteToolCall, ToolCallChunk
from .observe import require_tool_call
from .validate import validate


def _load(path: str):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def _emit(payload) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")


def _emit_error(code: str, message: str, exit_code: int) -> int:
    _emit(
        {
            "ok": False,
            "error": {
                "code": code,
                "message": message,
                "recoverable": False,
                "hint": "Fix the input file and retry.",
            },
        }
    )
    return exit_code


def _build_chunks(raw: Any) -> list[ToolCallChunk]:
    if not isinstance(raw, list):
        raise ValueError("--chunks must be a JSON array")
    chunks: list[ToolCallChunk] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"chunk {index} must be a JSON object")
        unknown = set(item) - {"call_id", "name", "args", "index"}
        if unknown:
            raise ValueError(f"chunk {index} has unknown keys: {sorted(unknown)}")
        missing = {"call_id", "name", "args", "index"} - set(item)
        if missing:
            raise ValueError(f"chunk {index} is missing keys: {sorted(missing)}")
        call_id = item["call_id"]
        name = item["name"]
        args = item["args"]
        position = item["index"]
        if not isinstance(call_id, str):
            raise ValueError(f"chunk {index} call_id must be a string")
        if name is not None and not isinstance(name, str):
            raise ValueError(f"chunk {index} name must be a string or null")
        if not isinstance(args, str):
            raise ValueError(f"chunk {index} args must be a string")
        if not isinstance(position, int) or isinstance(position, bool):
            raise ValueError(f"chunk {index} index must be an integer")
        chunks.append(ToolCallChunk(call_id=call_id, name=name, args=args, index=position))
    return chunks


def cmd_assemble(args: argparse.Namespace) -> int:
    try:
        raw = _load(args.chunks)
        assembler = CallAssembler()
        for chunk in _build_chunks(raw):
            assembler.feed(chunk)
        try:
            calls = assembler.finish()
        except IncompleteToolCall as exc:
            _emit(
                {
                    "ok": False,
                    "complete": [
                        {"call_id": c.call_id, "name": c.name, "args": json.loads(c.args)}
                        for c in exc.complete
                    ],
                    "error": {
                        "code": "incomplete_tool_call",
                        "incomplete": [
                            {"call_id": cid, "name": name, "characters": len(text), "reason": reason}
                            for cid, name, text, reason in exc.incomplete
                        ],
                    },
                }
            )
            return 3
        _emit({"ok": True, "calls": [{"call_id": c.call_id, "name": c.name, "args": json.loads(c.args)} for c in calls]})
        return 0
    except (ValueError, TypeError) as exc:
        return _emit_error("invalid_input", str(exc), 2)


def cmd_require(args: argparse.Namespace) -> int:
    try:
        calls = _load(args.calls)
    except ValueError as exc:
        return _emit_error("invalid_input", str(exc), 2)
    if not isinstance(calls, list):
        _emit(
            {
                "ok": False,
                "error": {
                    "code": "invalid_tool_call",
                    "message": "--calls must be a JSON array",
                    "recoverable": True,
                    "hint": "Pass a JSON array of tool call objects.",
                },
            }
        )
        return 4
    tools = [name for name in args.tools.split(",") if name]
    observation = require_tool_call(calls, tools)
    _emit(observation)
    return 0 if observation.get("ok") else 4


def cmd_check(args: argparse.Namespace) -> int:
    try:
        args_obj = _load(args.args)
        schema = _load(args.schema)
        errors = validate(args_obj, schema)
    except (ValueError, TypeError) as exc:
        return _emit_error("invalid_input", str(exc), 2)
    if errors:
        _emit({"ok": False, "errors": errors})
        return 2
    _emit({"ok": True})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="toolcall", description="Safe tool-call assembly, validation and observations.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_assemble = sub.add_parser("assemble", help="reassemble streamed tool-call fragments")
    p_assemble.add_argument("--chunks", required=True, help="JSON array of ToolCallChunk objects")
    p_assemble.set_defaults(func=cmd_assemble)

    p_check = sub.add_parser("check", help="validate an arguments object against a JSON Schema")
    p_check.add_argument("--args", required=True)
    p_check.add_argument("--schema", required=True)
    p_check.set_defaults(func=cmd_check)

    p_require = sub.add_parser("require", help="require exactly one known tool call")
    p_require.add_argument("--calls", required=True)
    p_require.add_argument("--tools", required=True, help="comma-separated tool names")
    p_require.set_defaults(func=cmd_require)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
