"""Step 1 smoke test: webhook -> AI Agent -> valid JSON.

It does not look at the tools, so it also runs against the step-1 workflow, which has none.
"""

from typing import Any

import pytest

from tests.agent_client import AgentClient
from tests.dataset import GOLDEN_DATASET, first_case_of_category, load_cases
from tests.fallback import FALLBACK_MESSAGE

# one call is enough for a smoke test: the first spam case of the golden dataset
SPAM_CASE = first_case_of_category(load_cases(GOLDEN_DATASET), "spam")


@pytest.fixture(scope="module")
def run_id(run_id: str) -> str:
    """Own evidence folder: a tool test sends the same case in the same pytest session."""
    return f"{run_id}-smoke"


@pytest.mark.parametrize("case", [SPAM_CASE], ids=[SPAM_CASE["id"]])
def test_spam_inquiry_returns_valid_spam_decision(
    agent_client: AgentClient, case: dict[str, Any]
) -> None:
    reply = agent_client.send(case)

    assert reply.http_status == 200, reply.response_raw
    # covers both "the body is valid JSON" and "it matches the response schema"
    assert reply.schema_errors == [], f"{reply.schema_errors}\nresponse: {reply.response_raw}"
    assert not reply.fallback_answer, f"{FALLBACK_MESSAGE}\nresponse: {reply.response_raw}"
    assert reply.response_parsed["rozhodnuti"] == "spam", reply.response_raw
