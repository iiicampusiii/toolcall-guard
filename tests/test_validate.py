import unittest

from toolcall.guard import run_stream
from toolcall.observe import run_tool
from toolcall.validate import validate
from toolcall.chunks import ToolCallChunk

SCHEMA = {
    "type": "object",
    "properties": {
        "url": {"type": "string", "minLength": 1},
        "count": {"type": "integer"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "level": {"type": "integer", "minimum": 1, "maximum": 5},
    },
    "required": ["url"],
    "additionalProperties": False,
}


class TestValidate(unittest.TestCase):
    def test_valid_object_passes(self):
        self.assertEqual(validate({"url": "https://example.com", "count": 2}, SCHEMA), [])

    def test_missing_required_property(self):
        errors = validate({"count": 2}, SCHEMA)
        self.assertTrue(any("missing required property 'url'" in e for e in errors))

    def test_wrong_type_is_an_error_not_a_coercion(self):
        errors = validate({"url": "https://example.com", "count": "2"}, SCHEMA)
        self.assertTrue(any("expected integer, got string" in e for e in errors))

    def test_bool_is_not_an_integer(self):
        errors = validate({"url": "x", "count": True}, SCHEMA)
        self.assertTrue(any("expected integer, got boolean" in e for e in errors))

    def test_additional_property_allowed_only_when_enabled(self):
        schema = {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": False}
        self.assertTrue(any("additional property 'b' is not allowed" in e for e in validate({"a": "x", "b": 1}, schema)))

    def test_array_item_nesting(self):
        errors = validate({"url": "x", "tags": ["ok", 3]}, SCHEMA)
        self.assertTrue(any("$.tags[1]: expected string, got integer" in e for e in errors))

    def test_enum(self):
        errors = validate({"url": "x", "level": 9}, {"type": "object", "properties": {"level": {"enum": [1, 2, 3]}}, "required": ["level"]})
        self.assertTrue(any("is not one of" in e for e in errors))

    def test_minimum_and_maximum(self):
        self.assertTrue(any("less than minimum" in e for e in validate({"url": "x", "level": 0}, SCHEMA)))
        self.assertTrue(any("greater than maximum" in e for e in validate({"url": "x", "level": 9}, SCHEMA)))

    def test_float_is_not_integer(self):
        errors = validate({"url": "x", "count": 1.5}, SCHEMA)
        self.assertTrue(any("expected integer, got number" in e for e in errors))

    def test_number_accepts_int(self):
        self.assertEqual(validate({"url": "x", "count": 3}, SCHEMA), [])

    def test_enum_does_not_treat_bool_as_number(self):
        errors = validate({"x": True}, {"type": "object", "properties": {"x": {"enum": [1]}}, "required": ["x"]})
        self.assertTrue(any("is not one of" in e for e in errors))
        zero = validate({"x": False}, {"type": "object", "properties": {"x": {"enum": [0]}}, "required": ["x"]})
        self.assertTrue(any("is not one of" in e for e in zero))
        self.assertEqual(
            validate({"x": False}, {"type": "object", "properties": {"x": {"enum": [False]}}, "required": ["x"]}),
            [],
        )

    def test_tuple_items_are_unsupported(self):
        errors = validate([1, "a"], {"type": "array", "items": [{"type": "number"}, {"type": "string"}]})
        self.assertTrue(any("unsupported" in e for e in errors))

    def test_additional_properties_schema_is_unsupported(self):
        schema = {
            "type": "object",
            "properties": {"a": {"type": "string"}},
            "additionalProperties": {"type": "number"},
        }
        errors = validate({"a": "x", "b": 1}, schema)
        self.assertTrue(any("unsupported" in e for e in errors))

    def test_unsupported_assertion_keywords_are_rejected(self):
        schema = {"type": "object", "oneOf": [{"required": ["a"]}, {"required": ["b"]}]}
        errors = validate({"a": 1, "b": 2}, schema)
        self.assertTrue(any("unsupported schema keyword 'oneOf'" in e for e in errors))
        self.assertTrue(any("unsupported schema keyword 'const'" in e for e in validate({}, {"const": 42})))
        self.assertTrue(any("unsupported schema keyword 'minProperties'" in e for e in validate({}, {"minProperties": 2})))
        self.assertTrue(any("unsupported schema keyword 'pattern'" in e for e in validate({"a": "x"}, {"properties": {"a": {"pattern": "^x"}}})))

    def test_integral_float_is_an_integer(self):
        schema = {"type": "object", "properties": {"x": {"type": "integer"}}}
        self.assertEqual(validate({"x": 1.0}, schema), [])
        self.assertEqual(validate({"x": 1e2}, schema), [])
        self.assertTrue(validate({"x": True}, schema)[0].startswith("$.x: expected integer"))

    def test_annotations_are_accepted_and_ignored(self):
        schema = {
            "type": "object",
            "properties": {
                "x": {"type": "string", "title": 5, "description": {"a": 1}, "$schema": "x", "default": 3}
            },
        }
        self.assertEqual(validate({"x": "ok"}, schema), [])
        self.assertTrue(validate({"x": 5}, schema))

    def test_malformed_keyword_types_return_errors_not_raises(self):
        bad_schemas = [
            {"type": "object", "properties": {"x": {"enum": 5}}},
            {"type": "object", "required": 5},
            {"type": "object", "properties": {"x": {"type": "integer", "minimum": "0"}}},
            {"type": "object", "properties": []},
            {"type": "array", "items": "nope"},
            {"type": "object", "enum": 5},
        ]
        for schema in bad_schemas:
            with self.subTest(schema=schema):
                errors = validate({"x": 1}, schema)
                self.assertTrue(errors)
                self.assertTrue(any("unsupported" in e for e in errors))

    def test_run_tool_with_malformed_schema_returns_observation(self):
        def tool(x: int) -> int:
            return x

        observation = run_tool("t", {"x": 1}, tool, {"type": "object", "properties": {"x": {"enum": 5}}})
        self.assertFalse(observation["ok"])
        self.assertEqual(observation["error"]["code"], "invalid_arguments")

    def test_run_stream_with_malformed_schema_does_not_raise(self):
        observations = run_stream(
            [ToolCallChunk("c1", "t", "", 0), ToolCallChunk("c1", None, '{"x": 1}', 1)],
            {"t": lambda **kw: "ran"},
            {"type": "object", "properties": {"x": {"enum": 5}}},
        )
        self.assertEqual(len(observations), 1)
        self.assertFalse(observations[0]["ok"])
        self.assertEqual(observations[0]["error"]["code"], "invalid_arguments")


if __name__ == "__main__":
    unittest.main()
