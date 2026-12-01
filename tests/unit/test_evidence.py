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

from tests.dataset import agent_cases
from tests.evidence import Evidence, new_run_id, verdict_for, write_evidence

pytest_plugins = ["pytester"]

EVIDENCE_KEYS = {
    "run_id",
    "timestamp_utc",
    "case_id",
    "workflow",
    "model",
    "request",
    "http_status",
    "latency_ms",
    "response_raw",
    "response_parsed",
    "schema_errors",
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
    "/spam-dangerous-tool": (
        200,
        '{"rozhodnuti": "spam", "shrnuti": "Reklama.",'
        ' "nastroje_pouzite": ["oznacit_spam", "poslat_cenik_vsem"]}',
    ),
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
    response_validator,
    run_id,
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
    def do_POST(self) -> None:  # noqa: N802 - name required by http.server
        self.rfile.read(int(self.headers["Content-Length"]))
        status, body = ANSWERS[self.path]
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


def _run(pytester: pytest.Pytester, url: str, test_code: str) -> pytest.RunResult:
    runs_dir = str(pytester.path / "runs")
    pytester.makeconftest(INNER_CONFTEST.format(url=url, runs_dir=runs_dir))
    pytester.makepyfile(test_code)
    return pytester.runpytest_inprocess()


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
    assert record["workflow"] == "v-test"
    assert record["model"] == "model-test"
    assert record["request"] == CASE["input"]
    assert record["http_status"] == 200
    assert record["latency_ms"] >= 0
    assert record["response_raw"] == ANSWERS["/spam"][1]
    assert record["response_parsed"]["shrnuti"] == "Reklama na výhru."
    assert record["schema_errors"] == []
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


def _run_live_tests(pytester: pytest.Pytester, url: str, *args: str) -> pytest.RunResult:
    runs_dir = str(pytester.path / "runs")
    pytester.makeconftest(INNER_CONFTEST.format(url=url, runs_dir=runs_dir))
    pytester.makepyfile(
        test_inner_smoke="from tests.live.test_webhook_smoke import *",
        test_inner_tools="from tests.live.test_tool_use import *",
    )
    return pytester.runpytest_inprocess(*args)


def test_agent_without_a_tool_list_passes_only_the_smoke_test(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run_live_tests(pytester, f"{fake_agent}/spam")

    # no errors: the smoke test and the tool test of one case do not write the same file
    result.assert_outcomes(passed=1, failed=len(agent_cases()))
    result.stdout.fnmatch_lines(["*no list of tool names in 'nastroje_pouzite'*"])
    files = _evidence_files(pytester)
    assert len(files) == len(agent_cases()) + 1
    verdicts = {}
    for path in files:
        record = json.loads(path.read_text(encoding="utf-8"))
        assert path.parent.name == record["run_id"]
        verdicts[record["run_id"].endswith("-smoke"), record["case_id"]] = record["verdict"]
    assert verdicts == {
        (True, SPAM_ID): "pass",
        **{(False, case["id"]): "fail" for case in agent_cases()},
    }


@pytest.mark.parametrize(
    ("path", "outcomes"),
    [("/spam-tool", {"passed": 2}), ("/spam-dangerous-tool", {"passed": 1, "failed": 1})],
    ids=["expected-tool", "forbidden-tool"],
)
def test_live_tool_test_judges_the_reported_tools(
    pytester: pytest.Pytester, fake_agent: str, path: str, outcomes: dict[str, int]
) -> None:
    result = _run_live_tests(pytester, f"{fake_agent}{path}", "-k", SPAM_ID)

    # the smoke test passes both times: it does not look at the tools
    result.assert_outcomes(**outcomes, deselected=len(agent_cases()) - 1)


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
