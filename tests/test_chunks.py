import json
import unittest

from toolcall.chunks import CallAssembler, IncompleteToolCall, ToolCallChunk, complete_now


def fragmented():
    return [
        ToolCallChunk("call_1", "my_tool", "", 0),
        ToolCallChunk("", None, "{", 1),
        ToolCallChunk("", None, '"url": "http://mywebsite.com"', 2),
        ToolCallChunk("", None, "}", 3),
    ]


class TestAssembly(unittest.TestCase):
    def test_holds_empty_first_chunk_and_completes_after_fragments(self):
        assembler = CallAssembler()
        for chunk in fragmented():
            assembler.feed(chunk)
        self.assertEqual(len(assembler.pending()), 1)
        calls = assembler.finish()
        self.assertEqual(len(calls), 1)
        self.assertEqual(json.loads(calls[0].args), {"url": "http://mywebsite.com"})
        self.assertEqual(calls[0].name, "my_tool")
        self.assertEqual(calls[0].call_id, "call_1")

    def test_does_not_expose_partial_before_finish(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("call_1", "my_tool", "", 0))
        assembler.feed(ToolCallChunk("", None, "{", 1))
        # No public partial output exists by design; finish is the only gate.
        with self.assertRaises(IncompleteToolCall):
            assembler.finish()

    def test_two_calls_interleaved(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("a", "first", "", 0))
        assembler.feed(ToolCallChunk("b", "second", "", 0))
        assembler.feed(ToolCallChunk("a", None, '{"x": 1}', 1))
        assembler.feed(ToolCallChunk("b", None, '{"y": 2}', 2))
        calls = assembler.finish()
        by_id = {call.call_id: call for call in calls}
        self.assertEqual(set(by_id), {"a", "b"})
        self.assertEqual(json.loads(by_id["a"].args), {"x": 1})
        self.assertEqual(json.loads(by_id["b"].args), {"y": 2})

    def test_fragments_without_id_attach_to_single_pending(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("only", "tool", "", 0))
        assembler.feed(ToolCallChunk("", None, '{"ok": true}', 1))
        calls = assembler.finish()
        self.assertEqual(json.loads(calls[0].args), {"ok": True})

    def test_finish_raises_on_truncated_json(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("call_1", "my_tool", "", 0))
        assembler.feed(ToolCallChunk("", None, '{"url": "x', 1))
        with self.assertRaises(IncompleteToolCall) as ctx:
            assembler.finish()
        self.assertEqual(ctx.exception.incomplete[0][3].startswith("invalid_json"), True)
        self.assertEqual(ctx.exception.complete, [])

    def test_finish_raises_on_empty_args(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("call_1", "my_tool", "", 0))
        with self.assertRaises(IncompleteToolCall) as ctx:
            assembler.finish()
        self.assertEqual(ctx.exception.incomplete[0][3], "empty_args")

    def test_finish_returns_complete_calls_alongside_incomplete(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("good", "tool_a", "", 0))
        assembler.feed(ToolCallChunk("", None, '{"ok": 1}', 1))
        assembler.feed(ToolCallChunk("bad", "tool_b", "", 0))
        with self.assertRaises(IncompleteToolCall) as ctx:
            assembler.finish()
        self.assertEqual(len(ctx.exception.complete), 1)
        self.assertEqual(ctx.exception.complete[0].call_id, "good")
        self.assertEqual(len(ctx.exception.incomplete), 1)
        self.assertEqual(ctx.exception.incomplete[0][0], "bad")

    def test_ambiguous_fragments_without_id_raise(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("a", "tool_a", "", 0))
        assembler.feed(ToolCallChunk("b", "tool_b", "", 0))
        with self.assertRaises(ValueError):
            assembler.feed(ToolCallChunk("", None, '{"x": 1}', 1))

    def test_finish_rejects_non_object_args(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("c1", "t", "", 0))
        assembler.feed(ToolCallChunk("c1", None, "null", 1))
        with self.assertRaises(IncompleteToolCall) as ctx:
            assembler.finish()
        self.assertEqual(ctx.exception.incomplete[0][3], "args_not_object")

    def test_complete_now_skips_non_object_args(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("c1", "t", "", 0))
        assembler.feed(ToolCallChunk("c1", None, "[]", 1))
        self.assertEqual(complete_now(assembler), [])

    def test_complete_now_never_returns_empty_args(self):
        assembler = CallAssembler()
        assembler.feed(ToolCallChunk("call_1", "my_tool", "", 0))
        self.assertEqual(complete_now(assembler), [])
        self.assertEqual(len(assembler.pending()), 1)


if __name__ == "__main__":
    unittest.main()
