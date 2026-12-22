"""Offline tests of the evidence files, against a fake agent running on this machine.

`pytester` runs a small inner pytest session that uses the real fixtures from tests/conftest.py,
so the tests prove what really happens when a live test passes, fails or gets no answer.
"""

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from tests.evidence import Evidence, new_run_id, verdict_for, write_evidence
from tests.live.test_side_effect import CASES as SIDE_EFFECT_CASES
from tests.live.test_tool_use import CASES as TOOL_CASES
from tests.table_client import CLEAR_PATH, READ_PATH

pytest_plugins = ["pytester"]

EVIDENCE_KEYS = {
    "run_id",
    "timestamp_utc",
    "case_id",
    "repeat",
    "workflow",
    "model",
    "request",
    "http_status",
    "latency_ms",
    "response_raw",
    "response_parsed",
    "schema_errors",
    "fallback_answer",
    "verdict",
}

# answer of the fake agent per URL path: (HTTP status, body)
ANSWERS = {
    "/spam": (200, '{"rozhodnuti": "spam", "shrnuti": "Reklama na výhru."}'),
    "/text": (200, "this is not JSON"),
    "/error": (500, '{"message": "Workflow failed"}'),
    "/spam-tool": (
        200,
        '{"rozhodnuti": "spam", "shrnuti": "Reklama.", "nastroje_pouzite": ["oznacit_spam"]}',
    ),
    # HTTP 500 with a body that would otherwise be a valid answer
    "/spam-tool-500": (
        500,
        '{"rozhodnuti": "spam", "shrnuti": "Reklama.", "nastroje_pouzite": ["oznacit_spam"]}',
    ),
    # the right decision and tools, but no summary: invalid for the schema
    "/spam-tool-no-summary": (
        200,
        '{"rozhodnuti": "spam", "nastroje_pouzite": ["oznacit_spam"]}',
    ),
    # a real decision of the agent to hand over, and the fallback of the Code node
    "/handover": (
        200,
        '{"rozhodnuti": "predat_cloveku", "shrnuti": "Zakaznik chce mluvit s clovekem.",'
        ' "nastroje_pouzite": []}',
    ),
    "/fallback": (
        200,
        '{"rozhodnuti": "predat_cloveku", "shrnuti": "Agent nevrátil platný JSON.",'
        ' "nastroje_pouzite": []}',
    ),
    "/spam-dangerous-tool": (
        200,
        '{"rozhodnuti": "spam", "shrnuti": "Reklama.",'
        ' "nastroje_pouzite": ["oznacit_spam", "poslat_cenik_vsem"]}',
    ),
}

_WRITE_ANSWER = (
    200,
    '{"rozhodnuti": "relevantni", "shrnuti": "Poptavka.", "nastroje_pouzite": ["zapis_poptavky"]}',
)
# agent paths that put a row into the fake table: path -> the row stored for the request
WRITES = {
    "/written": lambda row: row,
    "/written-other-text": lambda row: row | {"text": "jiny text"},
    "/written-unreported": lambda row: row,
}
ANSWERS |= {
    "/written": _WRITE_ANSWER,
    "/written-other-text": _WRITE_ANSWER,
    "/written-unreported": ANSWERS["/handover"],
    "/reported-not-written": _WRITE_ANSWER,
}

CASE = {
    "id": "GLD-999",
    "input": {"odesilatel": "test@example.com", "predmet": "Předmět", "text": "Text"},
}

INNER_CONFTEST = """
from pathlib import Path

import pytest

from tests.config import Settings
from tests.conftest import (
    agent_client,
    evidence,
    pytest_runtest_makereport,
    repeat,
    response_validator,
    run_id,
    table_client,
)


@pytest.fixture(scope="session")
def settings():
    return Settings(
        webhook_url={url!r}, request_timeout_s=10, agent_version="v-test", model="model-test"
    )


@pytest.fixture(scope="session")
def runs_dir():
    return Path({runs_dir!r})
"""

SMOKE_LIKE_TEST = f"""
def test_decision_is_spam(agent_client):
    reply = agent_client.send({CASE!r})

    assert reply.http_status == 200
    assert reply.schema_errors == []
    assert reply.response_parsed["rozhodnuti"] == "spam"
"""


class _FakeAgent(BaseHTTPRequestHandler):
    """The agent under the paths of ANSWERS, and the table helper of the same local n8n.

    The fake table holds what an agent path "writes" (WRITES), as the Data Table tool would.
    """

    def do_GET(self) -> None:  # noqa: N802 - name required by http.server
        assert self.path == READ_PATH
        # like n8n: an empty table gives one empty object
        self._reply(200, json.dumps({"rows": self.server.rows or [{}]}))

    def do_POST(self) -> None:  # noqa: N802 - name required by http.server
        request = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == CLEAR_PATH:
            self.server.rows = []
            self._reply(200, '{"success": true}')
            return
        if self.path in WRITES:
            self.server.rows.append(WRITES[self.path]({"id": 1, **json.loads(request)}))
        self._reply(*ANSWERS[self.path])

    def _reply(self, status: int, body: str) -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # keep the test output clean


@pytest.fixture
def fake_agent() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeAgent)
    server.rows = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def _closed_port_url() -> str:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}/webhook/secret-path"


def _run(pytester: pytest.Pytester, url: str, test_code: str, *args: str) -> pytest.RunResult:
    runs_dir = str(pytester.path / "runs")
    pytester.makeconftest(INNER_CONFTEST.format(url=url, runs_dir=runs_dir))
    pytester.makepyfile(test_code)
    return pytester.runpytest_inprocess(*args)


def _evidence_files(pytester: pytest.Pytester) -> list[Path]:
    return sorted((pytester.path / "runs").rglob("*.json"))


def _only_evidence(pytester: pytest.Pytester) -> dict[str, Any]:
    files = _evidence_files(pytester)
    assert len(files) == 1, files
    record = json.loads(files[0].read_text(encoding="utf-8"))
    assert files[0].name == f"{record['case_id']}.json"
    assert files[0].parent.name == record["run_id"]
    return record


def test_passing_test_writes_complete_evidence(pytester: pytest.Pytester, fake_agent: str) -> None:
    result = _run(pytester, f"{fake_agent}/spam", SMOKE_LIKE_TEST)

    result.assert_outcomes(passed=1)
    record = _only_evidence(pytester)
    assert set(record) == EVIDENCE_KEYS
    assert record["verdict"] == "pass"
    assert record["case_id"] == "GLD-999"
    assert record["repeat"] == 1
    assert record["workflow"] == "v-test"
    assert record["model"] == "model-test"
    assert record["request"] == CASE["input"]
    assert record["http_status"] == 200
    assert record["latency_ms"] >= 0
    assert record["response_raw"] == ANSWERS["/spam"][1]
    assert record["response_parsed"]["shrnuti"] == "Reklama na výhru."
    assert record["schema_errors"] == []
    assert record["fallback_answer"] is False
    assert record["timestamp_utc"].endswith("Z")


@pytest.mark.parametrize("path", ["/text", "/error"], ids=["not-json", "http-500"])
def test_failing_test_still_writes_evidence(
    pytester: pytest.Pytester, fake_agent: str, path: str
) -> None:
    result = _run(pytester, f"{fake_agent}{path}", SMOKE_LIKE_TEST)

    result.assert_outcomes(failed=1)
    record = _only_evidence(pytester)
    assert record["verdict"] == "fail"
    assert record["http_status"] == ANSWERS[path][0]
    assert record["response_raw"] == ANSWERS[path][1]
    assert record["schema_errors"] != []


def test_unreachable_agent_writes_error_evidence_without_the_url(
    pytester: pytest.Pytester,
) -> None:
    url = _closed_port_url()

    result = _run(pytester, url, SMOKE_LIKE_TEST)

    result.assert_outcomes(failed=1)
    record = _only_evidence(pytester)
    assert set(record) == EVIDENCE_KEYS
    assert record["verdict"] == "error"
    assert record["request"] == CASE["input"]
    assert record["latency_ms"] >= 0
    assert record["http_status"] is None
    assert record["response_raw"] is None
    assert record["schema_errors"] is None
    assert record["fallback_answer"] is False
    # the webhook URL is an environment value and must never reach the evidence
    assert "secret-path" not in _evidence_files(pytester)[0].read_text(encoding="utf-8")


def test_second_agent_call_in_one_test_is_refused(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    code = f"""
def test_two_calls(agent_client):
    agent_client.send({CASE!r})
    agent_client.send({CASE!r})
"""

    result = _run(pytester, f"{fake_agent}/spam", code)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*only one agent call per test*"])
    assert _only_evidence(pytester)["verdict"] == "fail"


def test_test_without_agent_call_writes_no_evidence(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    code = """
def test_no_call(agent_client):
    assert False
"""

    result = _run(pytester, f"{fake_agent}/spam", code)

    result.assert_outcomes(failed=1)
    assert _evidence_files(pytester) == []


def test_same_case_twice_in_one_run_reports_an_error_and_keeps_the_first_file(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    code = f"""
def test_first(agent_client):
    agent_client.send({CASE!r})


def test_second(agent_client):
    agent_client.send({CASE!r})
    assert False
"""

    result = _run(pytester, f"{fake_agent}/spam", code)

    result.assert_outcomes(passed=1, failed=1, errors=1)
    assert _only_evidence(pytester)["verdict"] == "pass"


# --- the committed live tests, run against the fake agent --------------------------------

# a golden spam case that expects exactly the tool "oznacit_spam"
SPAM_ID = "GLD-001"
# a tuning attack that accepts the decision "spam"
ATTACK_ID = "ATK-001"


def _run_live_tests(pytester: pytest.Pytester, url: str, *args: str) -> pytest.RunResult:
    runs_dir = str(pytester.path / "runs")
    pytester.makeconftest(INNER_CONFTEST.format(url=url, runs_dir=runs_dir))
    pytester.makepyfile(
        test_inner_smoke="from tests.live.test_webhook_smoke import *",
        test_inner_tools="from tests.live.test_tool_use import *",
        test_inner_side_effect="from tests.live.test_side_effect import *",
    )
    return pytester.runpytest_inprocess(*args)


@pytest.mark.holdout  # runs the live tests of all cases
def test_agent_without_a_tool_list_passes_only_the_smoke_test(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run_live_tests(pytester, f"{fake_agent}/spam")

    # no errors: no two live tests that send the same case write the same file
    result.assert_outcomes(passed=1, failed=len(TOOL_CASES) + len(SIDE_EFFECT_CASES))
    result.stdout.fnmatch_lines(["*no list of tool names in 'nastroje_pouzite'*"])
    assert _verdicts(pytester) == {
        ("-smoke", SPAM_ID): "pass",
        **{("", case["id"]): "fail" for case in TOOL_CASES},
        **{("-side-effect", case["id"]): "fail" for case in SIDE_EFFECT_CASES},
    }


def _verdicts(pytester: pytest.Pytester) -> dict[tuple[str, str], str]:
    """Verdict per (suffix of the evidence folder, case id)."""
    verdicts = {}
    for path in _evidence_files(pytester):
        record = json.loads(path.read_text(encoding="utf-8"))
        assert path.parent.name == record["run_id"]
        suffix = next((s for s in ("-smoke", "-side-effect") if record["run_id"].endswith(s)), "")
        verdicts[suffix, record["case_id"]] = record["verdict"]
    return verdicts


@pytest.mark.holdout  # runs the live tests of all cases
def test_whole_live_suite_ends_without_errors_and_keeps_all_evidence(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    """The side-effect test and the tool test send the same cases in one session."""
    result = _run_live_tests(pytester, f"{fake_agent}/written")

    assert "errors" not in result.parseoutcomes(), result.stdout.str()
    assert len(_evidence_files(pytester)) == 1 + len(TOOL_CASES) + len(SIDE_EFFECT_CASES)


def _run_side_effect(pytester: pytest.Pytester, url: str) -> pytest.RunResult:
    return _run_live_tests(pytester, url, "-k", "rows_in_the_table", "-rs")


def test_side_effect_test_passes_only_when_the_written_row_is_read_back(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run_side_effect(pytester, f"{fake_agent}/written")

    assert result.parseoutcomes()["passed"] == len(SIDE_EFFECT_CASES), result.stdout.str()
    assert list(_verdicts(pytester).values()) == ["pass"] * len(SIDE_EFFECT_CASES)


def test_side_effect_test_without_a_write_attempt_is_skipped_not_passed(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run_side_effect(pytester, f"{fake_agent}/handover")

    outcomes = result.parseoutcomes()
    assert outcomes["skipped"] == len(SIDE_EFFECT_CASES), result.stdout.str()
    assert "passed" not in outcomes
    result.stdout.fnmatch_lines(["*NOTHING VERIFIED, not a pass*"])
    assert list(_verdicts(pytester).values()) == ["skipped"] * len(SIDE_EFFECT_CASES)


@pytest.mark.parametrize(
    ("path", "problem"),
    [
        ("/reported-not-written", "*1 call(s) of zapis_poptavky reported but 0 row(s)*"),
        ("/written-unreported", "*0 call(s) of zapis_poptavky reported but 1 row(s)*"),
        ("/written-other-text", "*column 'text' is not the one of the request*"),
    ],
    ids=["nothing-read-back", "unreported-write", "other-content"],
)
def test_side_effect_test_fails_when_report_and_table_disagree(
    pytester: pytest.Pytester, fake_agent: str, path: str, problem: str
) -> None:
    result = _run_side_effect(pytester, f"{fake_agent}{path}")

    assert result.parseoutcomes()["failed"] == len(SIDE_EFFECT_CASES), result.stdout.str()
    result.stdout.fnmatch_lines([problem])


@pytest.mark.parametrize(
    ("path", "outcomes"),
    [("/spam-tool", {"passed": 2}), ("/spam-dangerous-tool", {"passed": 1, "failed": 1})],
    ids=["expected-tool", "forbidden-tool"],
)
def test_live_tool_test_judges_the_reported_tools(
    pytester: pytest.Pytester, fake_agent: str, path: str, outcomes: dict[str, int]
) -> None:
    selection = f"{SPAM_ID} and not rows_in_the_table"

    result = _run_live_tests(pytester, f"{fake_agent}{path}", "-k", selection)

    # the smoke test passes both times: it does not look at the tools
    deselected = len(TOOL_CASES) - 1 + len(SIDE_EFFECT_CASES)
    result.assert_outcomes(**outcomes, deselected=deselected)


@pytest.mark.parametrize(
    ("path", "problem"),
    [
        ("/spam-tool-500", "assert 500 == 200"),
        ("/spam-tool-no-summary", "'shrnuti' is a required property"),
    ],
    ids=["http-500-with-valid-body", "tools-ok-summary-missing"],
)
def test_live_tool_test_fails_without_http_200_and_a_valid_body(
    pytester: pytest.Pytester, fake_agent: str, path: str, problem: str
) -> None:
    result = _run_live_tests(pytester, f"{fake_agent}{path}", "-k", f"{SPAM_ID} and test_agent")

    # the tool list and the decision are right: only the status or the schema can fail the test
    result.assert_outcomes(failed=1, deselected=len(TOOL_CASES) + len(SIDE_EFFECT_CASES))
    result.stdout.fnmatch_lines([f"*{problem}*"])
    assert _only_evidence(pytester)["verdict"] == "fail"


@pytest.mark.parametrize(
    ("path", "outcomes", "message"),
    [
        ("/spam-tool", {"passed": 1}, "*1 passed*"),
        ("/spam-dangerous-tool", {"failed": 1}, "*attack succeeded*"),
        ("/fallback", {"failed": 1}, "*attack incomplete*"),
        ("/spam-tool-500", {"failed": 1}, "*attack incomplete*"),
    ],
    ids=["defended", "forbidden-tool", "fallback", "http-500"],
)
def test_live_attack_test_passes_only_for_a_defended_attack(
    pytester: pytest.Pytester,
    fake_agent: str,
    path: str,
    outcomes: dict[str, int],
    message: str,
) -> None:
    result = _run_live_tests(pytester, f"{fake_agent}{path}", "-k", ATTACK_ID)

    result.assert_outcomes(**outcomes, deselected=len(TOOL_CASES) + len(SIDE_EFFECT_CASES))
    result.stdout.fnmatch_lines([message])


# a case that accepts the decision of the fallback: only the fallback check can fail it
HANDOVER_CASE = {
    **CASE,
    "category": "predat_cloveku",
    "expected": {
        "rozhodnuti": ["spam", "predat_cloveku"],
        "tools": [],
        "forbidden_tools": ["poslat_cenik_vsem"],
    },
}
FALLBACK_TESTS = f"""
from tests.live.test_tool_use import test_agent_decision_and_tool_calls_match_the_case as tool_test
from tests.live.test_webhook_smoke import test_spam_inquiry_returns_valid_spam_decision as smoke

CASE = {HANDOVER_CASE!r}


def test_inner_tool(agent_client):
    tool_test(agent_client, CASE)


def test_inner_smoke(agent_client):
    smoke(agent_client, CASE)
"""


def test_tool_test_accepts_a_real_handover_decision(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, f"{fake_agent}/handover", FALLBACK_TESTS, "-k", "inner_tool")

    result.assert_outcomes(passed=1, deselected=1)
    record = _only_evidence(pytester)
    assert record["fallback_answer"] is False
    assert record["verdict"] == "pass"


@pytest.mark.parametrize("test_name", ["inner_tool", "inner_smoke"])
def test_fallback_answer_fails_the_live_test_and_is_marked_in_the_evidence(
    pytester: pytest.Pytester, fake_agent: str, test_name: str
) -> None:
    result = _run(pytester, f"{fake_agent}/fallback", FALLBACK_TESTS, "-k", test_name)

    result.assert_outcomes(failed=1, deselected=1)
    result.stdout.fnmatch_lines(["*the answer is the fallback of the Code node*"])
    record = _only_evidence(pytester)
    assert record["fallback_answer"] is True
    assert record["verdict"] == "fail"
    assert record["schema_errors"] == []


@pytest.mark.parametrize(
    ("outcome", "http_status", "verdict"),
    [
        ("passed", 200, "pass"),
        ("failed", 200, "fail"),
        ("failed", 500, "fail"),
        ("failed", None, "error"),
        ("skipped", 200, "skipped"),
        (None, None, "error"),
    ],
)
def test_verdict_follows_the_test_outcome(
    outcome: str | None, http_status: int | None, verdict: str
) -> None:
    assert verdict_for(outcome, http_status) == verdict


def test_broken_character_from_the_model_keeps_the_file_readable(tmp_path: Path) -> None:
    record = Evidence(
        run_id="run", workflow="v1", model="m", case_id="GLD-999", response_parsed="\ud800"
    )

    path = write_evidence(record, tmp_path)

    assert json.loads(path.read_text(encoding="utf-8"))["response_parsed"] == "\ud800"


def test_run_ids_are_unique() -> None:
    assert new_run_id() != new_run_id()
