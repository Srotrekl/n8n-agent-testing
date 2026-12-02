"""The Data Table shows whether `zapis_poptavky` really ran, independent of what the agent says.

Needs V1 (webhook path `poptavka-v1`) and the helper workflow `workflows/helper_zapisy.json`
on the same local n8n. One row must exist for every reported call of the tool, none otherwise.

A case passes only if at least one row was really read back through the helper and matches the
request: such a pass is also the positive control of the helper. If no call is reported and the
table is empty, nothing was verified and the case is skipped with that reason. Whether the model
decides well is not judged here (tests/live/test_tool_use.py does that), so a case of every
golden category is sent: any of them may lead to a write.
"""

from typing import Any

import pytest

from tests.agent_client import AgentClient
from tests.dataset import GOLDEN_DATASET, first_case_of_category, load_cases
from tests.fallback import FALLBACK_MESSAGE
from tests.table_client import NOTHING_VERIFIED, TableClient, nothing_verified, side_effect_errors

GOLDEN = load_cases(GOLDEN_DATASET)
CASES = [first_case_of_category(GOLDEN, c) for c in ("relevantni", "nejasna", "spam")]


@pytest.fixture(scope="module")
def run_id(run_id: str) -> str:
    """Own evidence folder: the tool test sends the same cases in the same pytest session."""
    return f"{run_id}-side-effect"


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_rows_in_the_table_match_the_reported_zapis_poptavky_calls(
    agent_client: AgentClient, table_client: TableClient, case: dict[str, Any]
) -> None:
    reply = agent_client.send(case)
    rows = table_client.rows()  # read after the reply: the agent has finished all its tool calls

    assert reply.http_status == 200, reply.response_raw
    assert reply.schema_errors == [], f"{reply.schema_errors}\nresponse: {reply.response_raw}"
    assert not reply.fallback_answer, f"{FALLBACK_MESSAGE}\nresponse: {reply.response_raw}"
    tools = reply.response_parsed.get("nastroje_pouzite")
    assert isinstance(tools, list), f"no list 'nastroje_pouzite'\nresponse: {reply.response_raw}"
    errors = side_effect_errors(rows, tools, case["input"])
    assert errors == [], "\n".join([*errors, f"rows: {rows}", f"response: {reply.response_raw}"])
    if nothing_verified(rows, tools):
        pytest.skip(NOTHING_VERIFIED)
