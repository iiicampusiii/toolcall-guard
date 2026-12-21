# SECURITY

## Scope

`toolcall-guard` is a library and CLI. It does not execute model output, call networks,
or hold credentials. The risk surface is the caller-supplied tool functions and the data
passed to them.

## Threat model

- **Untrusted model output.** Tool-call arguments are treated as untrusted input. They are
  parsed, validated and bound before a tool runs; execution is contained.
- **Malformed JSON.** Repair is limited to transformations that cannot change meaning.
  Anything else is refused with the repairs already applied and the parser message.
- **Large inputs.** There is no built-in size limit. The caller is responsible for bounding
  stream length, argument size and tool runtime. A guard that silently truncated large
  inputs would reintroduce the bug this project exists to prevent.
- **Tool behaviour.** A validated call can still be destructive or slow. Authorisation,
  budgets and side-effect policy belong to the caller, not to this library.

## Reporting

Report a security issue privately to the repository maintainer rather than opening a public
issue. Include a minimal reproduction and the observed behaviour. Please do not include
real credentials or customer data.

## Supported configuration

- Python 3.10+.
- Standard library only; no third-party runtime dependencies.
- The JSON Schema subset is documented in DESIGN.md; unsupported schema forms are reported
  as unsupported rather than ignored.

## Hardening expectations for dependents

- Bound the number and size of tool calls and arguments.
- Execute tools in a sandbox or process boundary when they touch untrusted systems.
- Log observations, not raw tool arguments, when arguments may contain sensitive data.
