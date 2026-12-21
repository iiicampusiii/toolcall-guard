# toolcall-guard

![toolcall-guard cover](cover.png)

A streamed tool call is not a call until its arguments exist. `toolcall-guard` holds
the stream open, refuses to execute a call with empty or partial arguments, repairs only
JSON damage that cannot change meaning, validates without coercion, and turns every tool
error or missing call into an observation the model can read.

Stdlib only. No network, no API keys, no runtime cost.

## The problem

Four public complaints, three repositories, all open:

- **langchain-ai/langchain #35514** — a streamed call was executed with empty args `{}`
  because the first SSE fragment carried the name and no arguments. The reporter's log:
  `[TOOL_CHUNK] name=my_tool args=''` then `[TOOL_CALL_PARSED] name=my_tool args={}`.
- **langchain-ai/langchain #33504** — invalid tool calls from JSON parsing errors were
  not handled as a recoverable condition.
- **n8n-io/n8n #24042** — a tool error failed the whole workflow instead of being returned
  to the agent for handling.
- **anthropics/claude-code #79944** — an MCP text-content block was dropped when
  `structuredContent` was also present.

The common failure: the boundary either executes too early, kills the run too harshly, or
succeeds silently.

## What it does

- **Delayed assembly.** Fragments accumulate per call id. An empty argument string is
  incomplete, never `{}`. `finish()` returns complete calls and raises
  `IncompleteToolCall` otherwise, separating complete from incomplete work.
- **Conservative repair.** Markdown fences, BOM and trailing commas outside strings are
  repaired. Valid JSON is never repaired, and single quotes, unquoted keys, comments,
  NaN/Infinity and C0 control characters (U+0000-U+001F) are refused, with the repairs already applied
  reported.
- **No-coercion validation.** A small JSON Schema subset. A numeric string where an integer
  is required is a path-specific error, not a conversion. Keywords outside the subset are
  reported as unsupported rather than ignored; only the non-assertion annotations
  `title`, `description`, `$schema` and `default` are allowed and ignored.
- **Contained execution.** Arguments are validated and bound before the tool runs. Tool
  exceptions become observations with `code: "tool_error"` and `recoverable: true`; they do
  not propagate.
- **Explicit call detection.** `require_tool_call` enforces exactly one known tool; no
  call, a duplicate/multiple call, or an unknown tool is an explicit failure, never
  silent success. `run_stream` executes every complete call in the stream (parallel tool
  calls) and returns a `no_tool_call` observation when the stream has none.
- **Stream path.** `run_stream` executes only calls that closed; incomplete calls become
  observations and are never run with partial arguments.

## What it does not do

It does not call models, providers, tools or the network. It does not execute business
logic — you supply the tool functions. It does not coerce types, fill defaults, or guess at
single quotes and unquoted keys. It is not a full JSON Schema validator (`$ref`, `oneOf`,
`pattern` are out of scope). It does not implement retries, rate limits or result content
checks. A valid call can still be destructive; policy stays with the caller.

Full design and non-goals: [DESIGN.md](DESIGN.md).

## Install

```bash
python3 -m pip install .
```

Python 3.10+. No dependencies.

## Verify

```bash
python3 -m unittest discover -s tests -v
```

Expected tail: `Ran 96 tests ... OK` and exit code 0.

Rebuild the #35514 scenario and see the control fail while the guard passes:

```bash
python3 examples/before_after.py
```

Real output:

```
naive: raised TypeError: my_tool() missing 1 required positional argument: 'url' (bug: early execution with empty args)
guard: [{"ok": true, "tool": "my_tool", "args": {"url": "http://mywebsite.com"}, "result": "Fetched: http://mywebsite.com", "truncated": false}]
```

CLI checks:

```bash
python -m toolcall assemble --chunks examples/fragmented.json
python -m toolcall check --args examples/args.json --schema examples/schema.json
python -m toolcall require --calls examples/calls.json --tools my_tool
```

Exit codes: `0` ok; `2` invalid JSON, unreadable input, or invalid arguments/schema (code `invalid_input`); `3` incomplete tool call;
`4` no/unknown/ambiguous tool call or malformed call shape (code `invalid_tool_call`).

## Example

The exact failure shape from #35514:

```json
[
  {"call_id": "call_1", "name": "my_tool", "args": "", "index": 0},
  {"call_id": "", "name": null, "args": "{", "index": 1},
  {"call_id": "", "name": null, "args": "\"url\": \"http://mywebsite.com\"", "index": 2},
  {"call_id": "", "name": null, "args": "}", "index": 3}
]
```

Naive: executes with `{}` and fails. Guard: waits, then runs once with
`{"url": "http://mywebsite.com"}`.

## Architecture

See [ARCHITECTURE.svg](ARCHITECTURE.svg). The flow is: chunks → per-id assembly →
`finish()` → schema validation → signature binding → execution → observation. The naive
control runs parallel to it and is asserted to fail in `tests/test_naive.py`.

## Tests

96 tests with stdlib `unittest`. The suite includes a naive control that reproduces each
reported failure and a guard test for the same input, so the fix is demonstrated, not
asserted in words.

## License

MIT. Signature: iiicamposiii
