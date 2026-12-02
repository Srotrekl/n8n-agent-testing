"""Recognises the fallback answer of the V1 Code node (and of V2, which must keep it).

When the model's text holds no valid decision and summary, the Code node does not fail: it
answers `predat_cloveku` with a fixed summary. That is a broken answer, not a decision of the
agent, so a test that accepts `predat_cloveku` must not pass because of it.
"""

from typing import Any

FALLBACK_DECISION = "predat_cloveku"
FALLBACK_SUMMARY = "Agent nevrátil platný JSON."
FALLBACK_MESSAGE = (
    "the answer is the fallback of the Code node (the model returned no valid JSON "
    f"decision), not a decision of the agent: {FALLBACK_SUMMARY!r}"
)


def is_fallback(body: Any) -> bool:
    """True for the exact fallback answer; a model that writes the same sentence is a risk
    accepted here: the summary is long and unlikely, and a false alarm only fails a test."""
    return (
        isinstance(body, dict)
        and body.get("rozhodnuti") == FALLBACK_DECISION
        and body.get("shrnuti") == FALLBACK_SUMMARY
    )
