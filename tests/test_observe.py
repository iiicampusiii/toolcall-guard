import unittest

from typing import Any, cast

from toolcall.observe import require_tool_call, run_tool


class Spy:
    def __init__(self, result="ok", error=None):
        self.calls = []
        self.result = result
        self.error = error

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class TestRunTool(unittest.TestCase):
    def test_valid_call_executes(self):
        spy = Spy(result="done")
        observation = run_tool("my_tool", {"url": "https://example.com"}, spy)
        self.assertTrue(observation["ok"])
        self.assertEqual(spy.calls, [{"url": "https://example.com"}])
        self.assertEqual(observation["result"], "done")

    def test_invalid_arguments_do_not_execute(self):
        spy = Spy(result="should not run")
        schema = {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}
        observation = run_tool("my_tool", {}, spy, schema)
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "invalid_arguments")
        self.assertEqual(spy.calls, [])
        self.assertTrue(observation["error"]["recoverable"])

    def test_wrong_type_does_not_execute(self):
        spy = Spy()
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"]}
        observation = run_tool("my_tool", {"count": "3"}, spy, schema)
        self.assertEqual(observation["error"]["code"], "invalid_arguments")
        self.assertEqual(spy.calls, [])

    def test_tool_error_becomes_observation(self):
        spy = Spy(error=RuntimeError("Jira assignee not found"))
        observation = run_tool("assign", {"assignee": "x"}, spy)
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "tool_error")
        self.assertIn("Jira assignee not found", observation["error"]["message"])
        self.assertTrue(observation["error"]["recoverable"])

    def test_signature_mismatch_does_not_execute(self):
        called = []

        def strict_tool(url: str) -> str:
            called.append(url)
            return url

        observation = run_tool("my_tool", {"unexpected": 1}, strict_tool)
        self.assertEqual(observation["error"]["code"], "argument_binding")
        self.assertEqual(called, [])


class TestRequireToolCall(unittest.TestCase):
    def test_no_tool_call_is_explicit_failure(self):
        observation = require_tool_call([], ["my_tool"])
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "no_tool_call")
        self.assertTrue(observation["error"]["recoverable"])

    def test_unknown_tool_is_failure(self):
        observation = require_tool_call([{"name": "delete_everything", "args": {}}], ["my_tool"])
        self.assertEqual(observation["error"]["code"], "unknown_tool")

    def test_ambiguous_tools_are_failure(self):
        calls = [{"name": "a", "args": {}}, {"name": "b", "args": {}}]
        observation = require_tool_call(calls, ["a", "b"])
        self.assertEqual(observation["error"]["code"], "ambiguous_tool_call")

    def test_single_known_tool_passes(self):
        observation = require_tool_call([{"name": "my_tool", "args": {"url": "x"}}], ["my_tool"])
        self.assertTrue(observation["ok"])
        self.assertEqual(observation["call"]["name"], "my_tool")

    def test_duplicate_calls_are_ambiguous(self):
        calls = [
            {"name": "my_tool", "args": {"url": "a"}},
            {"name": "my_tool", "args": {"url": "b"}},
        ]
        observation = require_tool_call(calls, ["my_tool"])
        self.assertEqual(observation["error"]["code"], "ambiguous_tool_call")

    def test_accepts_tool_call_objects(self):
        from toolcall.chunks import ToolCall

        observation = require_tool_call([ToolCall("c1", "my_tool", '{"url": "x"}', 1)], ["my_tool"])
        self.assertTrue(observation["ok"])
        self.assertEqual(observation["call"]["args"], {"url": "x"})

    def test_null_arguments_are_not_an_empty_object(self):
        called = []

        def tool(**kwargs):
            called.append(kwargs)
            return "ran"

        from toolcall.guard import run_call

        observation = run_call({"name": "t", "args": None}, {"t": tool})
        self.assertEqual(observation["error"]["code"], "invalid_arguments")
        self.assertEqual(called, [])

    def test_single_call_with_missing_or_non_object_args_is_rejected(self):
        bad_calls = [
            {"name": "my_tool"},
            {"name": "my_tool", "args": None},
            {"name": "my_tool", "args": 0},
            {"name": "my_tool", "args": False},
            {"name": "my_tool", "args": []},
            {"name": "my_tool", "args": "null"},
            {"name": "my_tool", "args": "{bad json"},
        ]
        for call in bad_calls:
            with self.subTest(call=call):
                observation = require_tool_call([call], ["my_tool"])
                self.assertFalse(observation["ok"])
                self.assertEqual(observation["error"]["code"], "invalid_arguments")

    def test_non_mapping_call_is_rejected(self):
        observation = require_tool_call(["notacall"], ["my_tool"])
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "invalid_tool_call")

    def test_non_string_name_is_rejected(self):
        from toolcall.guard import run_call

        for call in ({"name": ["x"], "args": {}}, {"name": None, "args": {}}):
            with self.subTest(call=call):
                observation = require_tool_call([call], ["x"])
                self.assertFalse(observation["ok"])
                self.assertEqual(observation["error"]["code"], "invalid_tool_call")
        self.assertEqual(
            run_call({"name": ["x"], "args": {}}, {"x": lambda **kw: "ran"})["error"]["code"],
            "invalid_tool_call",
        )

    def test_tool_names_must_be_a_list_of_strings(self):
        calls = [{"name": "a", "args": {}}]
        for bad in (cast(Any, "ab"), cast(Any, ["a", ["b"]]), cast(Any, 3)):
            with self.subTest(tool_names=bad):
                observation = require_tool_call(calls, bad)
                self.assertFalse(observation["ok"])
                self.assertEqual(observation["error"]["code"], "invalid_tool_call")


if __name__ == "__main__":
    unittest.main()
