"""A small, dependency-free JSON Schema validator (draft-07 subset).

No coercion. If the model sends ``"3"`` where the schema wants ``3``, that is an
error with a path — not a silent conversion. Supported keywords: type, required,
properties, items, enum, minimum, maximum, minLength, maxLength, minItems,
maxItems, additionalProperties (bool only). Non-assertion annotations
title, description, $schema and default are allowed and ignored; they carry no
assertion and cannot change the result.
"""

from __future__ import annotations

from typing import Any

_TYPE_NAMES = ("object", "array", "string", "integer", "number", "boolean", "null")


def _is_integer(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and value.is_integer()


def _type_ok(value: Any, name: str) -> bool:
    if name == "null":
        return value is None
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "integer":
        return _is_integer(value)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def _matches(value: Any, expected: Any) -> bool:
    if isinstance(expected, list):
        return any(_type_ok(value, item) for item in expected if item in _TYPE_NAMES)
    return _type_ok(value, expected)


_ALLOWED_SCHEMA_KEYWORDS = {
    "type",
    "required",
    "properties",
    "items",
    "enum",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "additionalProperties",
    "title",
    "description",
    "$schema",
    "default",
}


def _unsupported_schema(schema: Any, path: str = "$") -> list[str]:
    """Fail closed: any keyword outside the documented subset is an error, not a no-op."""
    if not isinstance(schema, dict):
        return [f"{path}: schema must be an object"]

    errors: list[str] = []
    for key, value in schema.items():
        if key not in _ALLOWED_SCHEMA_KEYWORDS:
            errors.append(f"{path}: unsupported schema keyword {key!r}")
        elif key == "additionalProperties" and not isinstance(value, bool):
            errors.append(f"{path}: unsupported schema: additionalProperties must be a boolean")
        elif key == "items" and isinstance(value, list):
            errors.append(f"{path}: unsupported schema: tuple items are not supported")

    for key in ("enum", "required", "properties", "items", "minimum", "maximum",
                "minLength", "maxLength", "minItems", "maxItems", "type"):
        if key not in schema:
            continue
        value = schema[key]
        if key == "enum" and not isinstance(value, list):
            errors.append(f"{path}: unsupported schema: enum must be a list")
        elif key == "required" and (not isinstance(value, list) or not all(isinstance(item, str) for item in value)):
            errors.append(f"{path}: unsupported schema: required must be a list of strings")
        elif key == "properties" and not isinstance(value, dict):
            errors.append(f"{path}: unsupported schema: properties must be an object")
        elif key == "items" and value is not None and not isinstance(value, (dict, list)):
            errors.append(f"{path}: unsupported schema: items must be an object or tuple")
        elif key in ("minimum", "maximum") and (isinstance(value, bool) or not isinstance(value, (int, float))):
            errors.append(f"{path}: unsupported schema: {key} must be a number")
        elif key in ("minLength", "maxLength", "minItems", "maxItems") and (isinstance(value, bool) or not isinstance(value, int)):
            errors.append(f"{path}: unsupported schema: {key} must be an integer")
        elif key == "type" and not isinstance(value, (str, list)):
            errors.append(f"{path}: unsupported schema: type must be a string or list")
        elif key == "type" and isinstance(value, list) and not all(isinstance(item, str) for item in value):
            errors.append(f"{path}: unsupported schema: type entries must be strings")

    properties = schema.get("properties")
    if isinstance(properties, dict):
        for key, sub_schema in properties.items():
            errors.extend(_unsupported_schema(sub_schema, f"{path}.{key}"))

    items = schema.get("items")
    if isinstance(items, dict):
        errors.extend(_unsupported_schema(items, f"{path}[]"))

    return errors


def validate(instance: Any, schema: dict, path: str = "$") -> list[str]:
    """Return a list of human-readable errors (empty list means valid)."""
    errors = _unsupported_schema(schema, path)
    if errors:
        return errors

    if not isinstance(schema, dict):
        return [f"{path}: schema must be an object"]

    expected = schema.get("type")
    if expected is not None and not _matches(instance, expected):
        errors.append(f"{path}: expected {expected}, got {_type_name(instance)}")
        return errors

    if "enum" in schema and not _enum_matches(instance, schema["enum"]):
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']!r}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than maxLength {schema['maxLength']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} is less than minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} is greater than maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems {schema['maxItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, list):
            errors.append(f"{path}: unsupported schema: tuple items are not supported")
        elif isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate(item, item_schema, f"{path}[{index}]"))

    if isinstance(instance, dict):
        for required in schema.get("required", []):
            if required not in instance:
                errors.append(f"{path}: missing required property {required!r}")
        properties = schema.get("properties", {})
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate(value, properties[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: additional property {key!r} is not allowed")
            elif "additionalProperties" in schema and not isinstance(schema.get("additionalProperties"), bool):
                errors.append(f"{path}: unsupported schema: additionalProperties must be a boolean")

    return errors


def _enum_matches(instance: Any, candidates: list[Any]) -> bool:
    """Equality that keeps booleans distinct from numbers (True != 1)."""
    for candidate in candidates:
        if isinstance(instance, bool) or isinstance(candidate, bool):
            if isinstance(instance, bool) and isinstance(candidate, bool) and instance == candidate:
                return True
        elif instance == candidate:
            return True
    return False


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__
