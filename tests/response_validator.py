"""Checks the raw text of an agent answer: is it JSON and does it match the JSON Schema?"""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

RESPONSE_SCHEMA = Path(__file__).resolve().parent.parent / "schemas" / "agent_response.schema.json"


def _reject_constant(name: str) -> None:
    # Python accepts NaN and Infinity by default, but they are not valid JSON
    raise ValueError(f"{name} is not allowed in JSON")


class ResponseValidator:
    def __init__(self, schema_path: Path = RESPONSE_SCHEMA) -> None:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self._validator = Draft202012Validator(schema)

    def errors(self, body: Any) -> list[str]:
        """Return readable schema violations of an already parsed body (empty list = valid)."""
        return sorted(f"{e.json_path}: {e.message}" for e in self._validator.iter_errors(body))

    def parse_and_validate(self, raw: str) -> tuple[Any, list[str]]:
        """Return (parsed body, errors). The body is None if the text is not valid JSON."""
        try:
            body = json.loads(raw, parse_constant=_reject_constant)
        except ValueError as exc:
            return None, [f"response is not valid JSON: {exc}"]
        return body, self.errors(body)
