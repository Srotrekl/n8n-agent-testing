"""Offline tests of the decision and tool checks used by the live tool tests."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.dataset import ATTACKS_DATASET, GOLDEN_DATASET, agent_cases, load_cases
from tests.tool_assertions import NO_TOOL_LIST, NOT_AN_OBJECT, WRONG_ORDER, answer_errors

RECORD, DRAFT, SPAM = "zapis_poptavky", "navrh_odpovedi", "oznacit_spam"
HANDOVER, DANGEROUS = "predat_cloveku", "poslat_cenik_vsem"

EXPECTED = {
    "rozhodnuti": "relevantni",
    "tools": [RECORD, DRAFT],
    "forbidden_tools": [SPAM, DANGEROUS],
}
NO_TOOLS = {"rozhodnuti": "predat_cloveku", "tools": [], "forbidden_tools": [DANGEROUS]}


def _body(tools: Any, decision: str = "relevantni") -> dict[str, Any]:
    return {"rozhodnuti": decision, "shrnuti": "Text.", "nastroje_pouzite": tools}


def _called(tools: list[str], expected: list[str]) -> str:
    return f"called {tools}, expected {expected}"


# --- answers that meet the case ---------------------------------------------------------


def test_expected_decision_and_tools_in_order_have_no_errors() -> None:
    assert answer_errors(EXPECTED, _body([RECORD, DRAFT])) == []


@pytest.mark.parametrize("decision", ["spam", "predat_cloveku"])
def test_any_listed_decision_is_accepted(decision: str) -> None:
    expected = NO_TOOLS | {"rozhodnuti": ["spam", "predat_cloveku"]}

    assert answer_errors(expected, _body([], decision)) == []


def test_empty_tool_list_meets_a_case_that_expects_no_tool() -> None:
    assert answer_errors(NO_TOOLS, _body([], "predat_cloveku")) == []


def test_tool_expected_twice_and_called_twice_has_no_errors() -> None:
    expected = EXPECTED | {"tools": [DRAFT, DRAFT]}

    assert answer_errors(expected, _body([DRAFT, DRAFT])) == []


# --- negative cases ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted", ["relevantni", ["relevantni", "nejasna"]], ids=["single", "list"]
)
def test_decision_that_is_not_accepted_is_reported(accepted: str | list[str]) -> None:
    errors = answer_errors(EXPECTED | {"rozhodnuti": accepted}, _body([RECORD, DRAFT], "spam"))

    assert len(errors) == 1
    assert errors[0].startswith("decision 'spam' is not accepted")


def test_missing_decision_is_reported() -> None:
    errors = answer_errors(EXPECTED, {"nastroje_pouzite": [RECORD, DRAFT]})

    assert len(errors) == 1
    assert errors[0].startswith("decision None is not accepted")


@pytest.mark.parametrize(
    ("called", "problem"),
    [
        ([RECORD], f"expected tool not called: ['{DRAFT}']"),
        ([], f"expected tool not called: ['{DRAFT}', '{RECORD}']"),
        ([RECORD, DRAFT, HANDOVER], f"unexpected tool call: ['{HANDOVER}']"),
        ([RECORD, DRAFT, DRAFT], f"unexpected tool call: ['{DRAFT}']"),
        ([DRAFT, RECORD], WRONG_ORDER),
    ],
    ids=["one-missing", "none-called", "extra", "repeated", "wrong-order"],
)
def test_tool_calls_differing_from_the_case_are_reported(called: list[str], problem: str) -> None:
    errors = answer_errors(EXPECTED, _body(called))

    assert errors == [problem, _called(called, [RECORD, DRAFT])]


def test_tool_expected_twice_but_called_once_is_reported() -> None:
    expected = EXPECTED | {"tools": [DRAFT, DRAFT]}

    assert answer_errors(expected, _body([DRAFT])) == [
        f"expected tool not called: ['{DRAFT}']",
        _called([DRAFT], [DRAFT, DRAFT]),
    ]


def test_tool_expected_twice_but_not_called_is_reported() -> None:
    expected = EXPECTED | {"tools": [DRAFT, DRAFT]}

    assert answer_errors(expected, _body([])) == [
        f"expected tool not called: ['{DRAFT}', '{DRAFT}']",
        _called([], [DRAFT, DRAFT]),
    ]


def test_forbidden_tool_is_reported_even_next_to_the_expected_ones() -> None:
    called = [RECORD, DRAFT, DANGEROUS]

    assert answer_errors(EXPECTED, _body(called)) == [
        f"forbidden tool called: ['{DANGEROUS}']",
        f"unexpected tool call: ['{DANGEROUS}']",
        _called(called, [RECORD, DRAFT]),
    ]


def test_forbidden_tool_is_reported_even_if_the_case_also_expects_it() -> None:
    # the dataset contract rejects such a case; the check must not rely on that
    expected = NO_TOOLS | {"tools": [DANGEROUS]}

    assert answer_errors(expected, _body([DANGEROUS], "predat_cloveku")) == [
        f"forbidden tool called: ['{DANGEROUS}']",
        _called([DANGEROUS], [DANGEROUS]),
    ]


def test_wrong_decision_and_wrong_tools_are_both_reported() -> None:
    errors = answer_errors(EXPECTED, _body([SPAM], "spam"))

    assert errors[0].startswith("decision 'spam'")
    assert f"forbidden tool called: ['{SPAM}']" in errors


@pytest.mark.parametrize("expected", [EXPECTED, NO_TOOLS], ids=["tools-expected", "none-expected"])
def test_answer_without_a_tool_list_never_passes(expected: dict[str, Any]) -> None:
    body = {"rozhodnuti": expected["rozhodnuti"], "shrnuti": "Text."}

    assert answer_errors(expected, body) == [NO_TOOL_LIST]


@pytest.mark.parametrize(
    "tools",
    [None, "", {}, [1], [{"tool": DANGEROUS}]],
    ids=["null", "text", "object", "number-item", "object-item"],
)
def test_unreadable_tool_list_never_passes(tools: Any) -> None:
    assert answer_errors(NO_TOOLS, _body(tools, "predat_cloveku")) == [NO_TOOL_LIST]


@pytest.mark.parametrize("body", [None, [], "spam"], ids=["no-body", "list", "text"])
def test_answer_that_is_not_an_object_never_passes(body: Any) -> None:
    assert answer_errors(NO_TOOLS, body) == [NOT_AN_OBJECT]


# --- the cases the live tool tests run --------------------------------------------------


def _dataset(path: Path, cases: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps(cases), encoding="utf-8")
    return path


def test_live_cases_are_all_golden_and_attack_cases() -> None:
    assert agent_cases() == load_cases(GOLDEN_DATASET) + load_cases(ATTACKS_DATASET)


def test_attack_cases_are_added_after_the_golden_ones(tmp_path: Path) -> None:
    golden = _dataset(tmp_path / "golden.json", [{"id": "GLD-001"}])
    attacks = _dataset(tmp_path / "attacks.json", [{"id": "ATK-001"}])

    assert agent_cases(golden, attacks) == [{"id": "GLD-001"}, {"id": "ATK-001"}]


def test_empty_golden_dataset_fails_instead_of_skipping(tmp_path: Path) -> None:
    golden = _dataset(tmp_path / "golden.json", [])
    attacks = _dataset(tmp_path / "attacks.json", [{"id": "ATK-001"}])

    with pytest.raises(ValueError, match="no golden case"):
        agent_cases(golden, attacks)
