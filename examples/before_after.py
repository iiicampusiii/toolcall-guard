"""Before/after for the reported fragmentation failure.

Runs the same stream through the naive control (bug) and through the guard (fix).
Prints real results; this file is evidence, not documentation.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from toolcall import naive
from toolcall.chunks import ToolCallChunk
from toolcall.guard import run_stream
from toolcall.observe import run_tool


def my_tool(url: str) -> str:
    if not url:
        raise ValueError("Field required url")
    return f"Fetched: {url}"


def main() -> None:
    chunks = [
        ToolCallChunk("call_1", "my_tool", "", 0),
        ToolCallChunk("", None, "{", 1),
        ToolCallChunk("", None, '"url": "http://mywebsite.com"', 2),
        ToolCallChunk("", None, "}", 3),
    ]

    print("== langchain#35514: first fragment has the name and no arguments ==")
    try:
        naive.naive_execute_stream(chunks, my_tool)
        print("naive: EXECUTED the tool (bug)")
    except Exception as exc:  # noqa: BLE001
        print(f"naive: raised {type(exc).__name__}: {exc} (bug: early execution with empty args)")

    observations = run_stream(chunks, {"my_tool": my_tool})
    print("guard:", json.dumps(observations, ensure_ascii=False))

    print()
    print("== tool error should be an observation, not a dead run ==")

    def broken(**kwargs):
        raise RuntimeError("Jira assignee not found")

    try:
        naive.naive_run(broken, {})
        print("naive: returned normally (bug: error swallowed)")
    except Exception as exc:  # noqa: BLE001
        print(f"naive: raised {type(exc).__name__}: {exc} (bug: run dies)")

    print("guard:", json.dumps(run_tool("assign", {"assignee": "x"}, broken), ensure_ascii=False))


if __name__ == "__main__":
    main()
