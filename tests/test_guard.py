import unittest

from toolcall.guard import check_calls, run_call, run_stream
from toolcall.chunks import ToolCallChunk


def recorder():
    calls = []

    def tool(**kwargs):
        calls.append(kwargs)
        return "ran"

    return calls, tool


class TestRunStream(unittest.TestCase):
    def test_fragmented_stream_executes_once_with_full_args(self):
        calls, tool = recorder()
        chunks = [
            ToolCallChunk("call_1", "my_tool", "", 0),
            ToolCallChunk("", None, "{", 1),
            ToolCallChunk("", None, '"url": "http://mywebsite.com"', 2),
            ToolCallChunk("", None, "}", 3),
        ]
        observations = run_stream(chunks, {"my_tool": tool})
        self.assertEqual(len(observations), 1)
        self.assertTrue(observations[0]["ok"])
        self.assertEqual(calls, [{"url": "http://mywebsite.com"}])

    def test_truncated_stream_never_executes(self):
        calls, tool = recorder()
        chunks = [
            ToolCallChunk("call_1", "my_tool", "", 0),
            ToolCallChunk("", None, '{"url": "x', 1),
        ]
        observations = run_stream(chunks, {"my_tool": tool})
        self.assertEqual(len(observations), 1)
        self.assertFalse(observations[0]["ok"])
        self.assertEqual(observations[0]["error"]["code"], "incomplete_tool_call")
        self.assertEqual(calls, [])

    def test_unknown_tool_is_observation(self):
        observations = run_stream(
            [ToolCallChunk("c1", "ghost", "", 0), ToolCallChunk("c1", None, "{}", 1)],
            {},
        )
        self.assertFalse(observations[0]["ok"])
        self.assertEqual(observations[0]["error"]["code"], "unknown_tool")

    def test_mixed_stream_runs_complete_and_reports_incomplete(self):
        calls, tool = recorder()
        chunks = [
            ToolCallChunk("good", "my_tool", "", 0),
            ToolCallChunk("good", None, '{"url": "x"}', 1),
            ToolCallChunk("bad", "my_tool", "", 2),
            ToolCallChunk("bad", None, '{"url":', 3),
        ]
        observations = run_stream(chunks, {"my_tool": tool})
        self.assertEqual(len(observations), 2)
        outcomes = sorted("ok" if item["ok"] else item["error"]["code"] for item in observations)
        self.assertEqual(outcomes, ["incomplete_tool_call", "ok"])
        self.assertEqual(calls, [{"url": "x"}])

    def test_dict_chunk_with_unknown_key_raises_value_error(self):
        with self.assertRaises(ValueError):
            run_stream(
                [{"call_id": "c1", "name": "a", "args": "{}", "type": "function_call"}],
                {"a": lambda **kw: "ran"},
            )

    def test_dict_chunk_with_non_string_args_raises_value_error(self):
        with self.assertRaises(ValueError):
            run_stream(
                [{"call_id": "c1", "name": "a", "args": {"x": 1}, "index": 0}],
                {"a": lambda **kw: "ran"},
            )

    def test_empty_stream_is_not_success(self):
        observations = run_stream([], {"my_tool": lambda **kw: "ran"})
        self.assertEqual(len(observations), 1)
        self.assertFalse(observations[0]["ok"])
        self.assertEqual(observations[0]["error"]["code"], "no_tool_call")

    def test_comma_inside_string_is_data_not_trailing_comma(self):
        calls, tool = recorder()
        observations = run_stream(
            [
                ToolCallChunk("c1", "my_tool", "", 0),
                ToolCallChunk("c1", None, '{"url": "x,}"}', 1),
            ],
            {"my_tool": tool},
        )
        self.assertTrue(observations[0]["ok"])
        self.assertEqual(calls, [{"url": "x,}"}])
        self.assertNotIn("repairs", observations[0])

    def test_trailing_comma_is_repaired_in_the_stream(self):
        calls, tool = recorder()
        observations = run_stream(
            [
                ToolCallChunk("c1", "my_tool", "", 0),
                ToolCallChunk("c1", None, '{"url": "x",}', 1),
            ],
            {"my_tool": tool},
        )
        self.assertTrue(observations[0]["ok"])
        self.assertEqual(calls, [{"url": "x"}])
        self.assertIn("removed_trailing_commas", observations[0]["repairs"])


class TestRunCall(unittest.TestCase):
    def test_unknown_tool(self):
        observation = run_call({"name": "ghost", "args": {}}, {})
        self.assertEqual(observation["error"]["code"], "unknown_tool")


class TestCheckCalls(unittest.TestCase):
    def test_delegates_to_require(self):
        self.assertFalse(check_calls([], ["a"])["ok"])
        self.assertTrue(check_calls([{"name": "a", "args": {}}], ["a"])["ok"])


if __name__ == "__main__":
    unittest.main()
