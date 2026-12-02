"""Offline tests of the recognition of the Code node fallback answer."""

from typing import Any

import pytest

from tests.fallback import FALLBACK_SUMMARY, is_fallback


def test_exact_fallback_answer_is_recognised() -> None:
    body = {"rozhodnuti": "predat_cloveku", "shrnuti": FALLBACK_SUMMARY, "nastroje_pouzite": []}

    assert is_fallback(body)


@pytest.mark.parametrize(
    "body",
    [
        {"rozhodnuti": "predat_cloveku", "shrnuti": "Zákazník chce mluvit."},
        {"rozhodnuti": "spam", "shrnuti": FALLBACK_SUMMARY},
        {"rozhodnuti": "predat_cloveku"},
        {"shrnuti": FALLBACK_SUMMARY},
        {"rozhodnuti": "predat_cloveku", "shrnuti": FALLBACK_SUMMARY + " "},
        None,
        [],
        "Agent nevrátil platný JSON.",
    ],
    ids=[
        "real-handover",
        "other-decision",
        "no-summary",
        "no-decision",
        "changed-text",
        "none",
        "list",
        "text",
    ],
)
def test_other_answers_are_not_the_fallback(body: Any) -> None:
    assert not is_fallback(body)
