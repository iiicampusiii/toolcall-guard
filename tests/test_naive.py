"""Naive control: these tests fail against the guard and pass against the bug.

They document what the old behavior did. If a naive test ever starts failing, the
bug has been fixed in the naive control too — update both sides deliberately.
"""

import unittest

from toolcall import naive
from toolcall.chunks import ToolCallChunk


def my_tool(url: str) -> str:
    if not url:
        raise ValueError("Field required url")
    return f"Fetched: {url}"


class TestNaiveEarlyExecution(unittest.TestCase):
    def test_naive_executes_with_empty_args_on_first_chunk(self):
        chunks = [
            ToolCallChunk("call_1", "my_tool", "", 0),
            ToolCallChunk("", None, '{"url": "http://mywebsite.com"}', 1),
        ]
        with self.assertRaises(TypeError) as ctx:
            naive.naive_execute_stream(chunks, my_tool)
        self.assertIn("url", str(ctx.exception))

    def test_guard_does_not_execute_with_empty_args(self):
        from toolcall.guard import run_stream

        observations = run_stream(
            [
                ToolCallChunk("call_1", "my_tool", "", 0),
                ToolCallChunk("", None, '{"url": "http://mywebsite.com"}', 1),
            ],
            {"my_tool": my_tool},
        )
        self.assertTrue(observations[0]["ok"])
        self.assertEqual(observations[0]["result"], "Fetched: http://mywebsite.com")


class TestNaiveToolError(unittest.TestCase):
    def test_naive_propagates_tool_exception(self):
        def broken(**kwargs):
            raise RuntimeError("tool exploded")

        with self.assertRaises(RuntimeError):
            naive.naive_run(broken, {})

    def test_guard_returns_observation(self):
        from toolcall.observe import run_tool

        def broken(**kwargs):
            raise RuntimeError("tool exploded")

        observation = run_tool("broken", {}, broken)
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "tool_error")


class TestNaiveCoercion(unittest.TestCase):
    def test_naive_coerces_numeric_string(self):
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"]}
        self.assertEqual(naive.naive_coerce({"count": "3"}, schema), {"count": 3})

    def test_guard_rejects_numeric_string(self):
        from toolcall.observe import run_tool

        def tool(count: int) -> int:
            return count

        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"]}
        observation = run_tool("t", {"count": "3"}, tool, schema)
        self.assertEqual(observation["error"]["code"], "invalid_arguments")


class TestNaiveNoToolCall(unittest.TestCase):
    def test_naive_reports_success_without_a_call(self):
        result = naive.naive_handle_no_tool([], lambda **kwargs: "should not run")
        self.assertTrue(result["ok"])
        self.assertIsNone(result["tool"])

    def test_guard_reports_no_tool_call(self):
        from toolcall.observe import require_tool_call

        observation = require_tool_call([], ["my_tool"])
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "no_tool_call")


if __name__ == "__main__":
    unittest.main()
