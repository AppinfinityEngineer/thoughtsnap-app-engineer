"""Small JSON Schema 2020-12 validator for the repository's planning contracts."""

import json
import re
from pathlib import Path
from typing import Any

from .constants import SCHEMA_ROOT


def load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_ROOT / name).read_text(encoding="utf-8"))


def validate(data: Any, schema: dict[str, Any], path: str = "$", _root: dict[str, Any] | None = None) -> list[str]:
    root = schema if _root is None else _root
    if "$ref" in schema:
        reference = schema["$ref"]
        if not reference.startswith("#/"):
            return [f"{path}: unsupported schema reference {reference}"]
        target: Any = root
        for part in reference[2:].split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        return validate(data, target, path, root)
    errors: list[str] = []
    expected = schema.get("type")
    types = expected if isinstance(expected, list) else [expected] if expected else []
    type_map = {"object": dict, "array": list, "string": str, "integer": int,
                "number": (int, float), "boolean": bool, "null": type(None)}
    if types and not any(isinstance(data, type_map[t]) and not (t in {"integer", "number"} and isinstance(data, bool)) for t in types):
        return [f"{path}: expected {' or '.join(types)}, got {type(data).__name__}"]
    if "const" in schema and data != schema["const"]:
        errors.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path}: value {data!r} is not one of {schema['enum']}")
    if isinstance(data, str):
        if len(data) < schema.get("minLength", 0): errors.append(f"{path}: string is too short")
        if schema.get("pattern") and not re.fullmatch(schema["pattern"], data): errors.append(f"{path}: does not match {schema['pattern']}")
    if isinstance(data, list):
        if len(data) < schema.get("minItems", 0): errors.append(f"{path}: requires at least {schema['minItems']} item(s)")
        if schema.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in data}) != len(data): errors.append(f"{path}: items must be unique")
        for i, item in enumerate(data): errors.extend(validate(item, schema.get("items", {}), f"{path}[{i}]", root))
    if isinstance(data, dict):
        for key in schema.get("required", []):
            if key not in data: errors.append(f"{path}: missing required property '{key}'")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in data.keys() - props.keys(): errors.append(f"{path}: unexpected property '{key}'")
        for key, value in data.items():
            if key in props: errors.extend(validate(value, props[key], f"{path}.{key}", root))
    return errors
