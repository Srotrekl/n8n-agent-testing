"""Offline tests of the agent response schema and its validator."""

from pathlib import Path

import pytest

from tests.response_validator import ResponseValidator

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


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
