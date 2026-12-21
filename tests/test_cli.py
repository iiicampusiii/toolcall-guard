import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "toolcall", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


class TestCliAssemble(unittest.TestCase):
    def test_fragmented_stream_reassembles(self):
        result = run_cli("assemble", "--chunks", str(EXAMPLES / "fragmented.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["calls"][0]["args"], {"url": "http://mywebsite.com"})

    def test_assemble_non_array_exit_2(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"name": "a", "args": {"x": 1}}, handle)
            path = handle.name
        result = run_cli("assemble", "--chunks", path)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_malformed_chunk_exit_2(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump([1, 2], handle)
            path = handle.name
        result = run_cli("assemble", "--chunks", path)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_no_id_with_two_pending_exit_2(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(
                [
                    {"call_id": "1", "name": "a", "delta": '{"x": ', "end": False},
                    {"call_id": "2", "name": "b", "delta": '{"y": ', "end": False},
                    {"call_id": "", "name": "c", "delta": "1", "end": False},
                ],
                handle,
            )
            path = handle.name
        result = run_cli("assemble", "--chunks", path)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_truncated_stream_exits_3(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(
                [
                    {"call_id": "c1", "name": "my_tool", "args": "", "index": 0},
                    {"call_id": "", "name": None, "args": '{"url": "x"', "index": 1},
                ],
                handle,
            )
            path = handle.name
        result = run_cli("assemble", "--chunks", path)
        self.assertEqual(result.returncode, 3)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "incomplete_tool_call")
        self.assertEqual(payload["complete"], [])

    def test_mixed_stream_exit_3_keeps_complete_calls(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(
                [
                    {"call_id": "good", "name": "my_tool", "args": "", "index": 0},
                    {"call_id": "good", "name": None, "args": '{"url": "x"}', "index": 1},
                    {"call_id": "bad", "name": "my_tool", "args": "", "index": 2},
                    {"call_id": "bad", "name": None, "args": '{"url":', "index": 3},
                ],
                handle,
            )
            path = handle.name
        result = run_cli("assemble", "--chunks", path)
        self.assertEqual(result.returncode, 3)
        payload = json.loads(result.stdout)
        self.assertEqual(len(payload["complete"]), 1)
        self.assertEqual(payload["complete"][0]["call_id"], "good")
        self.assertEqual(len(payload["error"]["incomplete"]), 1)


class TestCliCheck(unittest.TestCase):
    def test_valid_args_exit_0(self):
        result = run_cli("check", "--args", str(EXAMPLES / "args.json"), "--schema", str(EXAMPLES / "schema.json"))
        self.assertEqual(result.returncode, 0)
        self.assertTrue(json.loads(result.stdout)["ok"])

    def test_invalid_args_exit_2(self):
        result = run_cli("check", "--args", str(EXAMPLES / "bad_args.json"), "--schema", str(EXAMPLES / "schema.json"))
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["errors"])

    def test_check_malformed_json_exit_2(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{bad")
            path = handle.name
        result = run_cli("check", "--args", path, "--schema", str(EXAMPLES / "schema.json"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_check_missing_file_exit_2(self):
        result = run_cli("check", "--args", "/nonexistent/x.json", "--schema", str(EXAMPLES / "schema.json"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")


class TestCliInputValidation(unittest.TestCase):
    def _write(self, payload):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(payload, handle)
            path = handle.name
        return path

    def test_assemble_malformed_json_exit_2(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{bad")
            path = handle.name
        result = run_cli("assemble", "--chunks", path)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_missing_file_exit_2(self):
        result = run_cli("assemble", "--chunks", "/nonexistent/x.json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_empty_object_exit_2(self):
        result = run_cli("assemble", "--chunks", self._write({}))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_non_string_name_exit_2(self):
        result = run_cli(
            "assemble",
            "--chunks",
            self._write([{"call_id": "c1", "name": 7, "args": "{}", "index": 0}]),
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_non_string_call_id_exit_2(self):
        result = run_cli(
            "assemble",
            "--chunks",
            self._write([{"call_id": 5, "name": "a", "args": "{}", "index": 0}]),
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")

    def test_assemble_non_integer_index_exit_2(self):
        result = run_cli(
            "assemble",
            "--chunks",
            self._write([{"call_id": "c1", "name": "a", "args": "{}", "index": "x"}]),
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_input")


class TestCliRequire(unittest.TestCase):
    def test_single_known_tool_exit_0(self):
        result = run_cli("require", "--calls", str(EXAMPLES / "calls.json"), "--tools", "my_tool")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(json.loads(result.stdout)["ok"])

    def test_no_tool_call_exit_4(self):
        result = run_cli("require", "--calls", str(EXAMPLES / "calls_none.json"), "--tools", "my_tool")
        self.assertEqual(result.returncode, 4)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "no_tool_call")

    def test_require_object_input_exit_4(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"name": "my_tool", "args": {"url": "x"}}, handle)
            path = handle.name
        result = run_cli("require", "--calls", path, "--tools", "my_tool")
        self.assertEqual(result.returncode, 4)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_tool_call")

    def test_require_non_mapping_element_exit_4(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(["notacall"], handle)
            path = handle.name
        result = run_cli("require", "--calls", path, "--tools", "my_tool")
        self.assertEqual(result.returncode, 4)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "invalid_tool_call")


if __name__ == "__main__":
    unittest.main()
