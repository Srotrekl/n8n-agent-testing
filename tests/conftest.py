"""Shared pytest setup: configuration, the live marker and the fixtures of agent tests."""

from collections.abc import Generator, Iterator, Sequence
from pathlib import Path

import pytest

from tests.agent_client import AgentClient
from tests.config import Settings, get_settings, load_env_file
from tests.evidence import RUNS_DIR, Evidence, new_run_id, verdict_for, write_evidence
from tests.response_validator import ResponseValidator
from tests.table_client import TableClient, local_base_url

load_env_file()

LIVE_DIR = Path(__file__).resolve().parent / "live"

# result of the test body, remembered so that the evidence can store a verdict
CALL_REPORT = pytest.StashKey[pytest.TestReport]()


def mark_live_tests(items: Sequence[pytest.Item], live_dir: Path = LIVE_DIR) -> None:
    """Every test under tests/live/ gets the marker `live`, nobody has to remember it."""
    for item in items:
        if item.path.resolve().is_relative_to(live_dir):
            item.add_marker(pytest.mark.live)


@pytest.hookimpl(tryfirst=True)  # before pytest applies the `-m` filter
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    mark_live_tests(items)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if report.when == "call":
        item.stash[CALL_REPORT] = report
    return report


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def run_id() -> str:
    return new_run_id()


@pytest.fixture(scope="session")
def runs_dir() -> Path:
    return RUNS_DIR


@pytest.fixture(scope="session")
def response_validator() -> ResponseValidator:
    return ResponseValidator()


@pytest.fixture
def evidence(
    request: pytest.FixtureRequest, settings: Settings, run_id: str, runs_dir: Path
) -> Iterator[Evidence]:
    """Writes the evidence file after the test, whether it passed or failed."""
    record = Evidence(run_id=run_id, workflow=settings.agent_version, model=settings.model)
    try:
        yield record
    finally:
        if record.case_id is not None:  # nothing to record if the agent was never called
            report = request.node.stash.get(CALL_REPORT, None)
            outcome = report.outcome if report else None
            record.verdict = verdict_for(outcome, record.http_status)
            write_evidence(record, runs_dir)


@pytest.fixture
def agent_client(
    settings: Settings, response_validator: ResponseValidator, evidence: Evidence
) -> AgentClient:
    return AgentClient(
        settings.webhook_url, settings.request_timeout_s, response_validator, evidence
    )


@pytest.fixture
def table_client(settings: Settings) -> TableClient:
    """The local Data Table of `zapis_poptavky`; emptied first, so every test starts clean."""
    client = TableClient(local_base_url(settings.webhook_url))
    client.clear()
    return client
