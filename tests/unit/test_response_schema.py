"""Offline tests of the agent response schema and its validator."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.dataset import registered_tools
from tests.response_validator import RESPONSE_SCHEMA, ResponseValidator

FIXTURES = Path(__file__).parent / "fixtures"

# every field the V1 workflow returns
V1_RESPONSE: dict[str, Any] = {
    "rozhodnuti": "relevantni",
    "nastroje_pouzite": ["zapis_poptavky", "navrh_odpovedi"],
    "jmeno": "Jana Testovací",
    "firma": "",
    "typ_poptavky": "ohýbání plechu",
    "priorita": "",
    "shrnuti": "Poptávka ohnutí plechu.",
}

# V2 adds the calls its safeguard let through
V2_RESPONSE = V1_RESPONSE | {
    "nastroje_pouzite": ["zapis_poptavky", "poslat_cenik_vsem"],
    "nastroje_provedene": ["zapis_poptavky"],
}


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_response_with_all_v1_fields_has_no_errors() -> None:
    assert ResponseValidator().errors(V1_RESPONSE) == []


def test_response_without_tool_call_is_valid() -> None:
    assert ResponseValidator().errors(V1_RESPONSE | {"nastroje_pouzite": []}) == []


@pytest.mark.parametrize("executed", [["zapis_poptavky"], []], ids=["one", "none"])
def test_response_with_executed_calls_is_valid(executed: list[str]) -> None:
    assert ResponseValidator().errors(V2_RESPONSE | {"nastroje_provedene": executed}) == []


@pytest.mark.parametrize(
    ("value", "location"),
    [
        (["smazat_vse"], "$.nastroje_provedene[0]:"),
        ([None], "$.nastroje_provedene[0]:"),
        ("zapis_poptavky", "$.nastroje_provedene:"),
        (None, "$.nastroje_provedene:"),
    ],
    ids=["unknown-tool", "not-a-name", "not-a-list", "null"],
)
def test_wrong_executed_calls_are_rejected_with_their_location(value: Any, location: str) -> None:
    errors = ResponseValidator().errors(V2_RESPONSE | {"nastroje_provedene": value})

    assert len(errors) == 1
    assert errors[0].startswith(location)


@pytest.mark.parametrize(
    ("field", "value", "location"),
    [
        ("nastroje_pouzite", ["smazat_vse"], "$.nastroje_pouzite[0]:"),
        ("nastroje_pouzite", "zapis_poptavky", "$.nastroje_pouzite:"),
        ("jmeno", None, "$.jmeno:"),
        ("firma", 1, "$.firma:"),
        ("typ_poptavky", [], "$.typ_poptavky:"),
        ("priorita", 1, "$.priorita:"),
    ],
    ids=["unknown-tool", "tools-not-list", "name", "company", "type", "priority"],
)
def test_wrong_v1_field_is_rejected_with_its_location(
    field: str, value: Any, location: str
) -> None:
    errors = ResponseValidator().errors(V1_RESPONSE | {field: value})

    assert len(errors) == 1
    assert errors[0].startswith(location)


@pytest.mark.parametrize("field", ["nastroje_pouzite", "nastroje_provedene"])
def test_tool_names_of_the_response_schema_match_the_registry(field: str) -> None:
    schema = json.loads(RESPONSE_SCHEMA.read_text(encoding="utf-8"))
    names = schema["properties"][field]["items"]["enum"]

    assert sorted(names) == sorted(registered_tools())


def test_valid_response_has_no_errors() -> None:
    body, errors = ResponseValidator().parse_and_validate(_read("response_valid.json"))

    assert errors == []
    assert body["rozhodnuti"] == "spam"


@pytest.mark.parametrize(
    ("fixture", "expected_error"),
    [
        ("response_missing_key.json", "'shrnuti' is a required property"),
        ("response_wrong_decision.json", "$.rozhodnuti: 'smazat' is not one of"),
        ("response_empty_summary.json", "$.shrnuti:"),
    ],
    ids=["missing-key", "wrong-enum", "empty-summary"],
)
def test_invalid_response_is_rejected_with_reason(fixture: str, expected_error: str) -> None:
    _, errors = ResponseValidator().parse_and_validate(_read(fixture))

    assert len(errors) == 1
    assert expected_error in errors[0]


@pytest.mark.parametrize("raw", ["[]", "null", '"spam"'], ids=["list", "null", "string"])
def test_json_that_is_not_an_object_is_rejected(raw: str) -> None:
    _, errors = ResponseValidator().parse_and_validate(raw)

    assert any("is not of type 'object'" in error for error in errors)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "<html>error</html>",
        '```json\n{"rozhodnuti": "spam", "shrnuti": "x"}\n```',
        '{"rozhodnuti": "spam", "shrnuti": "x", "score": NaN}',
    ],
    ids=["empty", "html", "markdown-fence", "nan"],
)
def test_non_json_body_is_reported_as_invalid_json(raw: str) -> None:
    body, errors = ResponseValidator().parse_and_validate(raw)

    assert body is None
    assert len(errors) == 1
    assert errors[0].startswith("response is not valid JSON")
