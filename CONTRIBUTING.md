# CONTRIBUTING

## What this project is

A small, stdlib-only guard for the model-to-tool boundary: assemble streamed tool calls
without executing early, validate arguments without coercion, and contain tool errors as
observations. It does not call models or run business logic.

## Before opening a change

1. Run the suite:

   ```bash
   python3 -m unittest discover -s tests -v
   ```

   The suite must end with `OK` and exit code 0. There is no pytest dependency.

2. If you change behaviour, add or update a test that fails before the fix and passes
   after it. The `tests/test_naive.py` control must keep reproducing the reported
   failures; if the control stops reproducing a bug, say so in the pull request — do not
   silently delete the test.

3. Keep the public surface honest. Every error code, exit code and documented non-goal
   must match the code. A stale example is a defect.

## Rules

- No secrets, tokens, emails, private IPs, home paths, chat ids or customer data in any
  file, including tests and fixtures.
- English-only in the repository (code, docs, comments, tests, commit messages).
- No network calls, no paid APIs, no runtime dependencies.
- Do not widen the repair allowlist to make a test pass. If a repair would change meaning,
  refuse it and document why.
- Keep the schema subset explicit. Unsupported forms must be reported as unsupported, not
  silently accepted.

## Commit and pull request

- Commit messages: imperative, one concern per commit.
- Describe the failure reproduced and the mechanism that fixes it.
- Include the real test output (or a summary with the command and exit code).
- Do not push; the maintainer publishes.
