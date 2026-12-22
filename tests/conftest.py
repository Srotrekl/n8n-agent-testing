"""Shared pytest setup: configuration, automatic markers and the fixtures of agent tests."""

import argparse
import sys
from collections.abc import Generator, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.agent_client import AgentClient
from tests.config import Settings, get_settings, load_env_file
from tests.dataset import HOLDOUT_DATASET
from tests.evidence import (
    RUNS_DIR,
    Evidence,
    new_run_id,
    utc_now,
    verdict_for,
    write_evidence,
)
from tests.response_validator import ResponseValidator
from tests.run_manifest import build_manifest, workflow_hash, write_manifest
from tests.table_client import TableClient, local_base_url

load_env_file()

LIVE_DIR = Path(__file__).resolve().parent / "live"
HOLDOUT_TESTS = Path(__file__).resolve().parent / "unit" / "test_holdout.py"

# result of the test body, remembered so that the evidence can store a verdict
CALL_REPORT = pytest.StashKey[pytest.TestReport]()


def _positive_int(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {number}")
    return number


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--runs",
        type=_positive_int,
        default=1,
        metavar="N",
        help="repeat every tool-use live test (golden and attack cases) N times; each repeat "
        "writes its own evidence file (default 1). The smoke and side-effect tests run once.",
    )


def runs_option(config: pytest.Config) -> int:
    """`--runs`; 1 in a session that does not register the option."""
    return int(config.getoption("runs", default=1))


@pytest.fixture
def repeat() -> int:
    """Number of the repeat of a test (1-based). Only tests that ask for it are repeated."""
    return 1


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    runs = runs_option(metafunc.config)
    if runs > 1 and "repeat" in metafunc.fixturenames:
        metafunc.parametrize(
            "repeat", range(1, runs + 1), ids=[f"r{n}" for n in range(1, runs + 1)]
        )


def mark_live_tests(items: Sequence[pytest.Item], live_dir: Path = LIVE_DIR) -> None:
    """Every test under tests/live/ gets the marker `live`, nobody has to remember it."""
    for item in items:
        if item.path.resolve().is_relative_to(live_dir):
            item.add_marker(pytest.mark.live)


def _is_holdout_parameter(value: Any) -> bool:
    return value == HOLDOUT_DATASET or (isinstance(value, dict) and value.get("holdout") is True)


def mark_holdout_tests(items: Sequence[pytest.Item], holdout_tests: Path = HOLDOUT_TESTS) -> None:
    """Marker `holdout`: tests of test_holdout.py and tests with the file or a case as parameter.

    A test that reads the file in another way needs the marker by hand; the fixture
    `holdout_file_needs_the_marker` fails it otherwise.
    """
    for item in items:
        callspec = getattr(item, "callspec", None)
        values = callspec.params.values() if callspec else ()
        if item.path.resolve() == holdout_tests or any(map(_is_holdout_parameter, values)):
            item.add_marker(pytest.mark.holdout)


@pytest.hookimpl(tryfirst=True)  # before pytest applies the `-m` filter
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    mark_live_tests(items)
    mark_holdout_tests(items)


holdout_reads: list[str] = []


def _record_holdout_read(event: str, args: tuple[Any, ...]) -> None:
    if event == "open" and str(args[0]) == str(HOLDOUT_DATASET):
        holdout_reads.append(event)


sys.addaudithook(_record_holdout_read)


@pytest.fixture(autouse=True)
def holdout_file_needs_the_marker(request: pytest.FixtureRequest) -> Iterator[None]:
    """`-m "not holdout"` is only reliable if every test that reads the file has the marker."""
    before = len(holdout_reads)
    yield
    if len(holdout_reads) > before and request.node.get_closest_marker("holdout") is None:
        pytest.fail("the test reads the hold-out attacks but has no marker 'holdout'")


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


RUN_ID = pytest.StashKey[str]()


def _session_run_id(config: pytest.Config) -> str:
    """One id per pytest session: the main evidence folder and its manifest share it."""
    if RUN_ID not in config.stash:
        config.stash[RUN_ID] = new_run_id()
    return config.stash[RUN_ID]


@pytest.fixture(scope="session")
def session_run_id(request: pytest.FixtureRequest) -> str:
    """The id of the main evidence folder. Not overridden (`run_id` is, by the smoke and
    side-effect tests, which write into their own folders)."""
    return _session_run_id(request.config)


@pytest.fixture(scope="session")
def run_id(request: pytest.FixtureRequest) -> str:
    return _session_run_id(request.config)


@pytest.fixture(scope="session")
def runs_dir() -> Path:
    return RUNS_DIR


@pytest.fixture(scope="session")
def response_validator() -> ResponseValidator:
    return ResponseValidator()


def _repeat_of(node: pytest.Item) -> int | None:
    """The repeat number of a test that was repeated by `--runs N`, else None."""
    callspec = getattr(node, "callspec", None)
    return callspec.params.get("repeat") if callspec else None


@pytest.fixture
def evidence(
    request: pytest.FixtureRequest, settings: Settings, run_id: str, runs_dir: Path
) -> Iterator[Evidence]:
    """Writes the evidence file after the test, whether it passed or failed."""
    repeat_number = _repeat_of(request.node)
    record = Evidence(
        run_id=run_id,
        workflow=settings.agent_version,
        model=settings.model,
        repeat=repeat_number or 1,
    )
    try:
        yield record
    finally:
        if record.case_id is not None:  # nothing to record if the agent was never called
            report = request.node.stash.get(CALL_REPORT, None)
            outcome = report.outcome if report else None
            record.verdict = verdict_for(outcome, record.http_status)
            write_evidence(record, runs_dir, numbered=repeat_number is not None)


def _planned_case_ids(items: Sequence[pytest.Item]) -> list[str]:
    """Case ids of the selected repeated tests, each once, in order of selection."""
    ids: list[str] = []
    for item in items:
        case = item.callspec.params.get("case") if hasattr(item, "callspec") else None
        if isinstance(case, dict) and case["id"] not in ids:
            ids.append(case["id"])
    return ids


@pytest.fixture(scope="session", autouse=True)
def run_manifest(
    request: pytest.FixtureRequest, settings: Settings, session_run_id: str, runs_dir: Path
) -> Iterator[None]:
    """At the end of a session that ran repeated tests: write `run_manifest.json` into the main
    evidence folder, so that the report script can tell whether the run is complete."""
    planned = [i for i in request.session.items if "repeat" in getattr(i, "fixturenames", ())]
    started = utc_now()
    start_hash = workflow_hash(settings.agent_version)  # the export file at the start
    yield
    if planned:
        manifest = build_manifest(
            run_id=session_run_id,
            workflow=settings.agent_version,
            model=settings.model,
            runs=runs_option(request.config),
            planned_evidence_files=len(planned),
            case_ids=_planned_case_ids(planned),
            started_utc=started,
            ended_utc=utc_now(),
            webhook_url=settings.webhook_url,
            workflow_sha256_start=start_hash,
        )
        write_manifest(manifest, runs_dir / session_run_id)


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
