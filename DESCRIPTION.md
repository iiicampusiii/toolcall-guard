# DESCRIPTION

## About text (GitHub description)

Validate and reassemble streamed tool calls before execution: empty or partial arguments
never run, semantics-changing malformed JSON is refused (fence, BOM and trailing commas
outside strings are repaired and reported), and tool errors become recoverable observations.
Stdlib-only Python.

## Topics

tool-calls, agents, llm, streaming, validation, json-schema, error-handling, python

## The pain this targets

- A streamed tool call is executed with empty arguments because the first fragment has a
  name but no arguments (langchain-ai/langchain #35514).
- Invalid tool calls from JSON parsing errors are not handled as a recoverable condition
  (langchain-ai/langchain #33504).
- A tool error fails the whole workflow instead of being returned to the agent
  (n8n-io/n8n #24042).
- An MCP text block is dropped when structured content is also present
  (anthropics/claude-code #79944).

## What it is not

Not a framework, not a retry library, not a full JSON Schema validator, and not a tool
result checker. It governs the call and the execution boundary only.

## Discoverability wording

People search for: streamed tool call empty args, invalid_tool_calls JSON parsing error,
tool error returned to agent, tool call validation no coercion, SSE fragmented tool call
arguments. The repo description and README use those phrases where they are accurate.
