"""JSON Schema validator for Common IR v0.2.0."""

from __future__ import annotations

import json
from datetime import datetime
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


def _check_iso_datetime(value: object) -> bool:
    """Validate ISO 8601 date-time strings even when rfc3339-validator is absent."""
    if not isinstance(value, str):
        return True
    try:
        # Python 3.11+ fromisoformat accepts trailing 'Z' as well as offsets.
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    # Require both a time component and timezone offset for RFC 3339 date-time.
    return parsed.tzinfo is not None


def load_ir_schema() -> dict[str, Any]:
    """Load the bundled Common IR v0.2.0 JSON Schema dictionary."""
    schema_resource = files("spurolabe.schema").joinpath("ir.schema.json")
    raw_text = schema_resource.read_text(encoding="utf-8")
    return json.loads(raw_text)


def _build_format_checker() -> FormatChecker:
    """Create a jsonschema FormatChecker with guaranteed date-time validation."""
    checker = FormatChecker()
    checker.checks("date-time")(_check_iso_datetime)
    return checker


# @func FUNC-MOD-0004
def validate_ir(ir_dict: dict[str, Any]) -> list[str]:
    """Validate an IR dictionary against ir.schema.json.

    Returns a list of human-readable validation error strings. An empty list
    means the IR document is fully compliant with Common IR v0.2.0.
    """
    schema = load_ir_schema()
    validator = Draft202012Validator(schema, format_checker=_build_format_checker())
    errors = sorted(validator.iter_errors(ir_dict), key=lambda err: list(err.absolute_path))
    formatted: list[str] = []
    for err in errors:
        path = ".".join(str(part) for part in err.absolute_path) or "<root>"
        formatted.append(f"{path}: {err.message}")
    return formatted
