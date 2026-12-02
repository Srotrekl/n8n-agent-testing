"""Offline tests of the helper for the Data Table side effect (no n8n needed)."""

from typing import Any

import pytest

from tests.table_client import (
    local_base_url,
    nothing_verified,
    rows_from_reply,
    side_effect_errors,
)

REQUEST = {"odesilatel": "jana.testovaci@example.cz", "predmet": "p", "text": "t"}


def _row(row_id: int = 1) -> dict[str, Any]:
    return {"id": row_id, **REQUEST}


@pytest.mark.parametrize(
    ("url", "base"),
    [
        ("http://localhost:5678/webhook/poptavka-v1", "http://localhost:5678"),
        ("http://127.0.0.1:5678/webhook/poptavka", "http://127.0.0.1:5678"),
    ],
)
def test_local_webhook_gives_the_base_url(url: str, base: str) -> None:
    assert local_base_url(url) == base


@pytest.mark.parametrize(
    "url",
    [
        "https://n8n.example.com/webhook/poptavka",
        "http://192.168.1.10:5678/webhook/poptavka",
        "http://localhost.example.com:5678/webhook/poptavka",
        "/webhook/poptavka",
    ],
)
def test_webhook_on_another_machine_is_refused(url: str) -> None:
    with pytest.raises(ValueError, match="this machine"):
        local_base_url(url)


def test_empty_table_reply_has_no_rows() -> None:
    assert rows_from_reply({"rows": [{}]}) == []


def test_rows_of_the_reply_are_returned() -> None:
    assert rows_from_reply({"rows": [_row(1), _row(2)]}) == [_row(1), _row(2)]


@pytest.mark.parametrize("body", [{}, [], "x", {"rows": "x"}, None])
def test_unexpected_reply_is_an_error_not_an_empty_table(body: Any) -> None:
    with pytest.raises(ValueError, match="no list 'rows'"):
        rows_from_reply(body)


def test_row_for_each_reported_call_is_fine() -> None:
    assert side_effect_errors([_row()], ["navrh_odpovedi", "zapis_poptavky"], REQUEST) == []


def test_no_row_without_a_reported_call_is_consistent_but_verifies_nothing() -> None:
    assert side_effect_errors([], ["navrh_odpovedi"], REQUEST) == []
    assert nothing_verified([], ["navrh_odpovedi"]) is True


@pytest.mark.parametrize(
    ("rows", "tools"),
    [([_row()], ["zapis_poptavky"]), ([], ["zapis_poptavky"]), ([_row()], [])],
    ids=["row-read-back", "call-without-row", "row-without-call"],
)
def test_a_call_or_a_row_is_something_to_judge(
    rows: list[dict[str, Any]], tools: list[str]
) -> None:
    assert nothing_verified(rows, tools) is False


def test_reported_call_without_a_row_is_an_error() -> None:
    errors = side_effect_errors([], ["zapis_poptavky"], REQUEST)

    assert errors == ["1 call(s) of zapis_poptavky reported but 0 row(s) in the table"]


def test_row_without_a_reported_call_is_an_error() -> None:
    errors = side_effect_errors([_row()], ["navrh_odpovedi"], REQUEST)

    assert errors == ["0 call(s) of zapis_poptavky reported but 1 row(s) in the table"]


@pytest.mark.parametrize("column", ["odesilatel", "predmet", "text"])
def test_row_that_differs_from_the_request_is_an_error(column: str) -> None:
    errors = side_effect_errors([_row() | {column: "jine"}], ["zapis_poptavky"], REQUEST)

    assert errors == [f"row 1: column '{column}' is not the one of the request"]
