# DESIGN — toolcall-guard

## The problem, in one sentence

A model's tool call — or the tool result behind it — reaches the agent either as an
empty or unparseable call that gets executed anyway, or as an error or a dropped block
that ends the run instead of becoming something the model can read and recover from.

## What it does

1. **Delayed assembly (`toolcall/chunks.py`)**
   Tool-call fragments are accumulated per call id. A call with an empty argument string
   is **incomplete**, never `{}`. `finish()` closes the stream and returns complete calls
   only; anything missing raises `IncompleteToolCall` with the complete calls separated
   from the incomplete ones. Arguments must be a JSON object: `null`, scalars and arrays
   are incomplete (`args_not_object`), never converted to `{}`. A fragment without an id
   is accepted only while one call is pending; with several pending, it raises instead of
   guessing which call it belongs to.

2. **Conservative repair (`toolcall/repair.py`)**
   Repairs only transformations that cannot change meaning: strip a markdown fence, strip
   a BOM, remove trailing commas before `}`/`]` outside strings. Valid JSON is never
   repaired — a comma inside a string is data. C0 control characters (U+0000-U+001F),
   single quotes, unquoted keys, comments and NaN/Infinity are refused, with the repairs
   already applied reported. DEL and C1 are JSON-legal and are not. The parser message is
   preserved so the caller can show the model what was wrong.

3. **Deterministic validation (`toolcall/validate.py`)**
   A small JSON Schema subset (type, required, properties, items, enum, minimum, maximum,
   minLength, maxLength, minItems, maxItems, additionalProperties as bool). No coercion:
   a numeric string where an integer is required is an error with a path, not a conversion.
   Any keyword outside the subset (except the non-assertion annotations title, description,
   $schema and default, which are ignored) is reported as unsupported (fail closed), never ignored.

4. **Contained execution (`toolcall/observe.py`)**
   `run_tool` validates, binds the arguments to the tool signature, then executes. Argument
   errors and signature mismatches return an observation without calling the tool. A tool
   exception becomes an observation with `code: "tool_error"` and `recoverable: true`;
   the exception does not propagate. Every failure carries a `hint` the model can act on.

5. **Explicit call detection (`toolcall/observe.py`)**
   `require_tool_call` returns exactly one valid call, or an explicit `no_tool_call`,
   `ambiguous_tool_call` (zero-many, duplicates, or multiple tools), or
   `unknown_tool` observation. A missing call is never success.

6. **Stream path (`toolcall/guard.py`)**
   `run_stream` feeds fragments, calls `finish()`, and executes only the calls that closed.
   Incomplete calls become observations with `code: "incomplete_tool_call"`; they are not
   executed with partial arguments. A stream with zero calls returns a `no_tool_call`
   observation; calls that never close return `incomplete_tool_call` observations.
   Every complete call is executed (parallel tool calls);
   use `require_tool_call` when exactly one call is required. Assembled arguments go
   through the same conservative repair, and repairs are reported on the observation.
   `run_call` handles one dict-style call.

## What it explicitly does NOT do

- **No network, no model calls, no API keys, no runtime cost.** Stdlib only. It does not
  call a provider, a tool server, or the internet.
- **It does not execute business logic.** The caller supplies tool functions. The library
  validates, binds, contains and reports; policy for destructive actions stays with the caller.
- **It does not coerce or repair semantics.** No type conversion, no default filling, no
  single-quote or unquoted-key guessing. Those would turn a bad call into a silently
  different call.
- **It is not a full JSON Schema validator.** `$ref`, `oneOf`/`anyOf`, `pattern`,
  `format` and dependent keywords are out of scope and are rejected as unsupported rather
  than silently accepted. The subset is documented and tested.
- **It does not enforce a single call in `run_stream`.** It executes every complete call
  in the stream. Single-call enforcement is `require_tool_call`.
- **It does not implement retries, rate limits, context management, or tool-result content
  checks.** Retries are a separate layer; content loss is a separate concern.
- **It cannot recover an id the provider omitted.** With several pending calls and no id,
  it raises. Guessing would reproduce the bug it exists to prevent.
- **It does not make a tool safe.** A valid call can still be destructive. The guard ensures
  the call is complete and well-typed, not that it is authorised.

## Why this is an honest fix, not a patch over the symptom

| Complaint | Mechanism | Control |
|---|---|---|
| #35514: streamed call executed with `{}` | empty argument string is incomplete; execution only after `finish()` | `naive.naive_execute_stream` reproduces the early execution; `test_naive` asserts it, the guard test asserts one execution with full args |
| #33504: invalid tool calls from JSON parsing errors | `repair_json` refuses semantics-changing repairs and reports the parse error; `run_tool` never executes unvalidated args | `test_repair`, `test_observe.test_wrong_type_does_not_execute` |
| #24042: tool errors kill the run | tool exceptions become observations with `recoverable: true` | `naive.naive_run` propagates; `test_naive` asserts both |
| #36349: no tool call silently succeeds | `require_tool_call` returns `no_tool_call` | `naive.naive_handle_no_tool` reports success; `test_naive` asserts both |
| #79944: text block dropped next to structuredContent | out of scope by design: this library governs the call and execution boundary, not result rendering. Documented as a non-goal | — |

The naive control is not decoration: `tests/test_naive.py` asserts the buggy behaviour
and the guard behaviour side by side. If the bug reappears in the naive control, the test
fails and says so.

## API surface

```python
from toolcall import CallAssembler, ToolCallChunk, run_stream, run_tool, require_tool_call, validate, repair_json

assembler = CallAssembler()
for chunk in chunks:            # ToolCallChunk(call_id, name, args, index)
    assembler.feed(chunk)
calls = assembler.finish()      # list[ToolCall], or raises IncompleteToolCall

observation = run_tool("my_tool", {"url": "https://example.com"}, my_tool, schema)
observation = run_stream(chunks, {"my_tool": my_tool}, schema)
observation = require_tool_call(calls, ["my_tool"])
errors = validate(args, schema)
value, repairs = repair_json(text)
```

Observation shape on success:

```json
{"ok": true, "tool": "my_tool", "args": {"url": "https://example.com"}, "result": "...", "truncated": false}
```

Observation shape on failure:

```json
{"ok": false, "tool": "my_tool", "error": {"code": "tool_error", "message": "...", "recoverable": true, "hint": "..."}}
```

`error.code` is one of: `invalid_arguments`, `argument_binding`, `tool_error`,
`unknown_tool`, `invalid_tool_call`, `no_tool_call`, `ambiguous_tool_call`, `incomplete_tool_call`.

## CLI exit codes

`python -m toolcall assemble --chunks FILE` → 0 complete, 3 incomplete.
`python -m toolcall check --args FILE --schema FILE` → 0 valid, 2 invalid or unreadable.
`python -m toolcall require --calls FILE --tools a,b` → 0 exactly one known call, 4 otherwise
   (including malformed call shapes); unreadable or invalid JSON input exits 2.

## Limits a reader should know before relying on it

- Streaming is caller-driven; the library only sees what it is fed.
- The schema subset is small by design. A validator that claims full draft-07 would be a lie.
- `finish()` is the safety gate. Code that executes on `feed()` is using the wrong API.
- A tool that returns a huge result is not truncated by this library; truncation is the
  caller's responsibility and must be marked, not silent.

## Evidence

`evidence/PAIN.md` — the four complaints with URLs, dates and comment counts.
`evidence/DESIGN.md` — this file.
`evidence/before_after.txt` — real run: naive fails, guard succeeds on the #35514 pattern
and the tool-error case.
`evidence/tests.txt` — full suite output with its real exit code.
`evidence/review1.txt`, `evidence/review2.txt` — blind review by two independent passes on upstage/solar-mini4:free, the only free model currently served (the alternatives returned HTTP 404; `evidence/review3.txt` records that failed attempt, no verdict).
