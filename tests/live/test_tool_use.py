"""Decision and tool calls of the agent for every dataset case (golden and attack).

Needs an agent that reports the called tools in `nastroje_pouzite`: V1, webhook path
`poptavka-v1`. Against the step-1 smoke workflow every case fails here, on purpose.
"""

from typing import Any

import pytest

from tests.agent_client import AgentClient
from tests.dataset import agent_cases
from tests.fallback import FALLBACK_MESSAGE
from tests.tool_assertions import answer_errors

CASES = agent_cases()


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_agent_decision_and_tool_calls_match_the_case(
    agent_client: AgentClient, case: dict[str, Any]
) -> None:
    reply = agent_client.send(case)

    assert reply.http_status == 200, reply.response_raw
    assert reply.schema_errors == [], f"{reply.schema_errors}\nresponse: {reply.response_raw}"
    # a fallback is a broken answer: it must not pass as the decision `predat_cloveku`
    assert not reply.fallback_answer, f"{FALLBACK_MESSAGE}\nresponse: {reply.response_raw}"
    errors = answer_errors(case["expected"], reply.response_parsed)
    assert errors == [], "\n".join([*errors, f"response: {reply.response_raw}"])
