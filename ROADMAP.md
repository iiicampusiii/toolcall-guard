# ROADMAP

## Shipped in 0.1.0

- Per-call-id assembly with no early execution and an explicit incomplete/call split.
- Conservative argument repair (fence, BOM, trailing commas) with semantics-changing
  repairs refused and reported.
- Deterministic, no-coercion validation for a small JSON Schema subset.
- Contained execution: validation, signature binding, tool errors as observations.
- Explicit single-call detection (no call, duplicates, multiple tools, unknown tool).
- CLI with stable exit codes and a naive control that reproduces the reported failures.

## Next, only with evidence

- **Fuller schema support.** `$ref`, `oneOf`/`anyOf` and `pattern` are intentionally out
  of scope. Adding them means either vendoring a maintained validator or growing this
  surface until it is another validator — neither is justified while the subset solves
  the reported failures. A real complaint about a missing keyword would trigger a review.
- **Id recovery.** If a provider omits ids for several concurrent calls, the assembler
  refuses rather than guess. A provider that can supply ids or a stream-level ordering
  signal would make recovery possible; guessing would not.
- **Framework adapters.** LangChain, n8n and Claude Code each need an adapter that calls
  `finish()` before execution. An adapter is a separate, testable surface, not a hidden
  behaviour inside this library.

## Explicitly not planned

- Type coercion, default filling, or semantic repair of arguments.
- Retries, rate limits, context management, or result content checks.
- A claim of full JSON Schema draft-07 compliance.
- Making a tool safe or authorised; that policy belongs to the caller.
