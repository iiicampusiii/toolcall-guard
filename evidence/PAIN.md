# PAIN — the model-to-tool boundary produces wrong calls or silent successes

Four public complaints, three distinct repositories. All are open. The quotes are the
complainers' own words, copied from the issue threads.

---

## 1. langchain-ai/langchain #35514 — streaming tool call executed with empty args

- URL: https://github.com/langchain-ai/langchain/issues/35514
- Created: 2026-03-02 · 14 comments · state: open
- Title: "Streaming tool call executed with empty args {} due to SSE fragmentation of tool call arguments"

> "When streaming tool calls via OpenRouter (tested with `deepseek/deepseek-v3.2`), the
> agent executes tools with empty args `{}`, causing `Field required` validation errors.
> The root cause is that OpenRouter's upstream providers fragment tool call arguments
> across multiple SSE chunks, and langchain parses the first empty chunk as a valid tool
> call."

The reporter's own instrumented stream shows the ordering:

```
[TOOL_CHUNK] name=my_tool args='' id=call_34db6a0a9d314d71a8a74b3d
[TOOL_CALL_PARSED] name=my_tool args={}           <- parsed as valid, tool executed with empty args
[TOOL_CHUNK] name= args='{' id=
[TOOL_CHUNK] name= args='"url": "http://mywebsite.com"' id=
[TOOL_CHUNK] name= args='}' id=
```

A maintainer comment on the same thread narrows the cause:

> "when `concatenated_args == ""` you set `args_ = {}` and still emit a `tool_call`.
> With providers that stream args in later SSE fragments, this might lead to early tool
> execution with `{}`." — backer-and, 2026-03-02

A third party built a regression harness for the same pattern and wrote:

> "It models the same failure pattern described here: fragmented `tool_call_chunks` where
> the first chunk has `name` + empty `args`, which can lead to early tool execution with
> `{}` and a missing required field error." — awamonem, 2026-03-06

---

## 2. langchain-ai/langchain #33504 — invalid tool calls from JSON parsing errors

- URL: https://github.com/langchain-ai/langchain/issues/33504
- Created: 2025-10-15 · 23 comments · state: open
- Title: "create_agent Does Not Handle invalid_tool_calls from JSON Parsing Errors (langchain alpha v1)"

The reporter's reproduction ends in an invalid tool call rather than a recoverable
observation. In the thread:

> "This was gpt-oss-120b hosted on vllm." — cladden, 2025-10-17

and, when asked how to work around it:

> "What would a work-around look like using after model middleware?" — cladden, 2025-10-17

The issue is still open after 23 comments, which means the failure is not a one-off
model glitch: the framework surface has no explicit path for "the tool call is not
parseable", so the run either crashes or invents an empty call.

---

## 3. n8n-io/n8n #24042 — tool errors fail the workflow instead of returning to the agent

- URL: https://github.com/n8n-io/n8n/issues/24042
- Created: 2026-01-08 · 17 comments · state: open
- Title: "AI Agent node: Tool node errors fail workflow instead of returning error to agent for handling"

> "When using the AI Agent node with tool nodes (e.g., Jira tools), any error returned
> by the tool causes the entire workflow to fail immediately. The error is not passed
> back to the AI Agent for processing, which prevents the agent from implementing
> error-handling logic defined in its system prompt. This is a significant limitation
> because it defeats the purpose of agentic error handling."

The reporter's expected behaviour is explicit:

> "Tool node errors should be returned to the AI Agent for processing, so it can decide
> how to proceed (retry, try alternative approach, report the issue, etc.) based on its
> instructions."

---

## 4. anthropics/claude-code #79944 — MCP text block dropped when structuredContent is present

- URL: https://github.com/anthropics/claude-code/issues/79944
- Created: 2026-07-21 · 11 comments · state: open
- Title: "MCP tool response text-content block dropped when structuredContent is also present (runtime_get_value)"

> "When calling an MCP tool whose response includes both a `structuredContent` block
> (JSON metadata) and a `content` text block (the actual document body), Claude Code
> appears to surface only the structured block and silently drops the text block."

An independent Linux reproduction in the same thread states the loss precisely:

> "The recorded Claude Code `tool_result.content` is instead the 91-character serialization
> of `structuredContent`; the answer text block is absent." — anombyte93, 2026-08-05

---

## The one-sentence pain

A model's tool call — or the tool result behind it — reaches the agent either as an
empty or unparseable call that gets executed anyway, or as an error or a dropped block
that ends the run instead of becoming something the model can read and recover from.

---

## Why these four and not a nicer-sounding problem

Each is a live, open issue with a reproducible trace and a named maintainer or
third-party reproduction. Together they cover the three ways the boundary fails today:

1. **Too early** — execution before the arguments exist (#35514).
2. **Too harsh** — a malformed call or a tool error kills the run instead of being
   returned as a observation (#33504, #24042).
3. **Too quiet** — part of the result disappears without a signal (#79944).
