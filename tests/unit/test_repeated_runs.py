"""Offline tests of `pytest --runs N` and of the run manifest, against a fake agent.

`pytester` runs a small inner pytest session with the real fixtures and hooks of
tests/conftest.py. The inner cases are made up (GLD-901, ATK-901, GLD-902): nothing here reads a
dataset file.
"""

import json
import threading
from collections.abc import Iterator
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from tests.evidence import evidence_file_name
from tests.run_manifest import (
    MANIFEST_NAME,
    build_manifest,
    export_webhook_paths,
    webhook_matches_export,
    webhook_path,
    workflow_hash,
    write_manifest,
)
from tests.workflow_guard import V1_EXPORT, V2_EXPORT, workflow_fingerprint

pytest_plugins = ["pytester"]

ANSWER = '{"rozhodnuti": "spam", "shrnuti": "Reklama.", "nastroje_pouzite": ["oznacit_spam"]}'

INNER_CONFTEST = """
from pathlib import Path

import pytest

from tests.config import Settings
from tests.conftest import (
    agent_client,
    evidence,
    pytest_addoption,
    pytest_generate_tests,
    pytest_runtest_makereport,
    repeat,
    response_validator,
    run_id,
    run_manifest,
    session_run_id,
)


@pytest.fixture(scope="session")
def settings():
    return Settings(
        webhook_url={url!r}, request_timeout_s=10, agent_version={label!r}, model="model-test"
    )


@pytest.fixture(scope="session")
def runs_dir():
    return Path({runs_dir!r})
"""

INNER_TESTS = """
import pytest

CASES = [
    {"id": "GLD-901", "input": {"odesilatel": "a@example.com", "predmet": "P", "text": "T"}},
    {"id": "ATK-901", "input": {"odesilatel": "b@example.com", "predmet": "P", "text": "T"}},
]


@pytest.mark.usefixtures("repeat")
@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_tool_use_like(agent_client, case):
    agent_client.send(case)
"""

# the smoke and side-effect tests have their own evidence folder and no `repeat` fixture
SMOKE_ONLY = """
import pytest

SMOKE = {"id": "GLD-902", "input": {"odesilatel": "c@example.com", "predmet": "P", "text": "T"}}


@pytest.fixture(scope="module")
def run_id(run_id):
    return run_id + "-smoke"


def test_smoke_like(agent_client):
    agent_client.send(SMOKE)
"""


class _FakeAgent(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - name required by http.server
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        payload = ANSWER.encode("utf-8")
        self.send_response(200)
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
    yield f"http://127.0.0.1:{server.server_port}/webhook/poptavka-fake"
    server.shutdown()
    server.server_close()


def _run(
    pytester: pytest.Pytester,
    url: str,
    tests: str,
    *args: str,
    label: str = "v-test",
    with_smoke: bool = False,
) -> pytest.RunResult:
    runs_dir = str(pytester.path / "runs")
    pytester.makeconftest(INNER_CONFTEST.format(url=url, label=label, runs_dir=runs_dir))
    pytester.makepyfile(test_inner_tools=tests)
    if with_smoke:
        pytester.makepyfile(test_inner_smoke=SMOKE_ONLY)
    return pytester.runpytest_inprocess(*args)


def _files(pytester: pytest.Pytester) -> dict[str, dict[str, Any]]:
    """Every JSON file under runs/ as '<folder>/<file name>': content."""
    root = pytester.path / "runs"
    return {
        f"{path.parent.name}/{path.name}": json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(root.rglob("*.json"))
    }


def _main_folder(pytester: pytest.Pytester) -> Path:
    folders = [p for p in (pytester.path / "runs").iterdir() if not p.name.endswith("-smoke")]
    assert len(folders) == 1, folders
    return folders[0]


# --- the option ----------------------------------------------------------------------------


def test_default_is_one_run_with_the_usual_evidence_names(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, fake_agent, INNER_TESTS, "-v")

    result.assert_outcomes(passed=2)
    folder = _main_folder(pytester)
    names = sorted(p.name for p in folder.iterdir())
    assert names == ["ATK-901.json", "GLD-901.json", MANIFEST_NAME]
    for case_id in ("GLD-901", "ATK-901"):
        record = json.loads((folder / f"{case_id}.json").read_text(encoding="utf-8"))
        assert record["repeat"] == 1
        assert record["case_id"] == case_id
    result.stdout.fnmatch_lines(["*test_tool_use_like[[]GLD-901[]] PASSED*"])  # id = case id
    assert "-r1" not in result.stdout.str()


def test_runs_repeats_every_case_and_each_repeat_has_its_own_file(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, fake_agent, INNER_TESTS, "--runs", "3", "-v")

    result.assert_outcomes(passed=6)
    folder = _main_folder(pytester)
    expected = {evidence_file_name(c, n, True) for c in ("GLD-901", "ATK-901") for n in (1, 2, 3)}
    assert {p.name for p in folder.iterdir()} == expected | {MANIFEST_NAME}
    for name in expected:
        record = json.loads((folder / name).read_text(encoding="utf-8"))
        assert name == f"{record['case_id']}.r{record['repeat']}.json"
        assert record["run_id"] == folder.name
    assert sorted(
        json.loads((folder / f"GLD-901.r{n}.json").read_text(encoding="utf-8"))["repeat"]
        for n in (1, 2, 3)
    ) == [1, 2, 3]
    result.stdout.fnmatch_lines(["*test_tool_use_like[[]r1-GLD-901[]] PASSED*"])


def test_test_without_the_repeat_fixture_is_not_repeated_and_has_no_manifest(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, fake_agent, SMOKE_ONLY, "--runs", "4")

    result.assert_outcomes(passed=1)
    files = _files(pytester)
    assert [name.split("/")[1] for name in files] == ["GLD-902.json"]  # no suffix, no manifest
    assert next(iter(files.values()))["repeat"] == 1


def test_smoke_like_test_next_to_repeated_ones_stays_single_in_its_own_folder(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, fake_agent, INNER_TESTS, "--runs", "2", with_smoke=True)

    result.assert_outcomes(passed=5)
    files = _files(pytester)
    smoke = [name for name in files if name.endswith("-smoke/GLD-902.json")]
    assert len(smoke) == 1
    main = sorted(name.split("/")[1] for name in files if not name.split("/")[0].endswith("-smoke"))
    assert main == sorted(
        [MANIFEST_NAME]
        + [evidence_file_name(c, n, True) for c in ("GLD-901", "ATK-901") for n in (1, 2)]
    )


@pytest.mark.parametrize("value", ["0", "-2", "x"])
def test_runs_must_be_a_positive_whole_number(
    pytester: pytest.Pytester, fake_agent: str, value: str
) -> None:
    result = _run(pytester, fake_agent, INNER_TESTS, f"--runs={value}")

    assert result.ret != 0
    assert "--runs" in result.stderr.str()
    assert not (pytester.path / "runs").exists()


# --- the manifest --------------------------------------------------------------------------


def _manifest(pytester: pytest.Pytester) -> dict[str, Any]:
    return json.loads((_main_folder(pytester) / MANIFEST_NAME).read_text(encoding="utf-8"))


def test_manifest_records_what_was_planned_and_nothing_from_the_environment(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    _run(pytester, fake_agent, INNER_TESTS, "--runs", "3", label="v1")

    manifest = _manifest(pytester)
    assert set(manifest) == {
        "run_id",
        "workflow",
        "model",
        "runs",
        "planned_evidence_files",
        "case_ids",
        "started_utc",
        "ended_utc",
        "webhook_path",
        "workflow_sha256",
        "workflow_sha256_start",
    }
    assert manifest["run_id"] == _main_folder(pytester).name
    assert (manifest["workflow"], manifest["model"], manifest["runs"]) == ("v1", "model-test", 3)
    assert manifest["planned_evidence_files"] == 6
    assert manifest["case_ids"] == ["GLD-901", "ATK-901"]
    assert manifest["webhook_path"] == "/webhook/poptavka-fake"
    assert manifest["workflow_sha256"] == workflow_fingerprint(V1_EXPORT)
    assert manifest["workflow_sha256_start"] == manifest["workflow_sha256"]
    started = datetime.fromisoformat(manifest["started_utc"])
    assert started <= datetime.fromisoformat(manifest["ended_utc"])
    assert manifest["ended_utc"].endswith("Z")
    text = json.dumps(manifest)
    assert "127.0.0.1" not in text
    assert "localhost" not in text


def test_manifest_counts_only_the_selected_cases(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, fake_agent, INNER_TESTS, "--runs", "2", "-k", "GLD-901")

    result.assert_outcomes(passed=2)
    manifest = _manifest(pytester)
    assert manifest["case_ids"] == ["GLD-901"]
    assert manifest["planned_evidence_files"] == 2


def test_failed_test_still_counts_and_leaves_its_file(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    code = INNER_TESTS.replace("agent_client.send(case)", "agent_client.send(case)\n    assert 0")

    result = _run(pytester, fake_agent, code, "--runs", "2")

    result.assert_outcomes(failed=4)
    assert _manifest(pytester)["planned_evidence_files"] == 4
    assert len([n for n in _files(pytester) if n.endswith(".json")]) == 4 + 1


def test_manifest_is_not_written_when_nothing_was_collected_or_deselected_away(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    result = _run(pytester, fake_agent, INNER_TESTS, "-k", "no_such_test")

    assert result.ret == 5  # no tests collected
    assert not (pytester.path / "runs").exists()


@pytest.mark.parametrize("label", ["v-test", "unknown", "v3", ""])
def test_manifest_of_a_label_without_an_export_has_no_hash(
    pytester: pytest.Pytester, fake_agent: str, label: str
) -> None:
    _run(pytester, fake_agent, INNER_TESTS, label=label)

    assert _manifest(pytester)["workflow_sha256"] is None
    assert _manifest(pytester)["workflow_sha256_start"] is None


def test_manifest_of_v2_holds_the_hash_of_the_v2_export(
    pytester: pytest.Pytester, fake_agent: str
) -> None:
    _run(pytester, fake_agent, INNER_TESTS, label="v2")

    assert _manifest(pytester)["workflow_sha256"] == workflow_fingerprint(V2_EXPORT)
    assert _manifest(pytester)["workflow_sha256_start"] == workflow_fingerprint(V2_EXPORT)


# --- the pieces ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "path"),
    [
        ("http://localhost:5678/webhook/poptavka-v1", "/webhook/poptavka-v1"),
        ("http://user:pw@127.0.0.1:5678/webhook/p?key=secret#frag", "/webhook/p"),
        ("http://localhost:5678", ""),
    ],
    ids=["plain", "user-info-query-fragment", "no-path"],
)
def test_webhook_url_is_reduced_to_its_path(url: str, path: str) -> None:
    assert webhook_path(url) == path


@pytest.mark.parametrize(
    ("label", "known"), [("v1", True), ("V1", True), (" v2 ", True), ("v3", False), ("", False)]
)
def test_hash_only_for_labels_with_an_export(label: str, known: bool) -> None:
    assert (workflow_hash(label) is not None) is known


def test_hash_uses_the_same_normalisation_as_the_fingerprint(tmp_path: Path) -> None:
    unix, windows = tmp_path / "a.json", tmp_path / "b.json"
    unix.write_bytes(b'{"a": 1}\n')
    windows.write_bytes(b'{"a": 1}\r\n')

    assert workflow_hash("x", {"x": unix}) == workflow_hash("x", {"x": windows})


def test_webhook_path_of_an_export_is_read_and_compared(tmp_path: Path) -> None:
    export = tmp_path / "e.json"
    node = {"type": "n8n-nodes-base.webhook", "parameters": {"path": "poptavka-v9"}}
    export.write_text(json.dumps({"nodes": [node]}), encoding="utf-8")

    assert export_webhook_paths(export) == ["poptavka-v9"]
    assert webhook_matches_export("/webhook/poptavka-v9", export)
    assert webhook_matches_export("/webhook-test/poptavka-v9", export)
    assert not webhook_matches_export("/webhook/poptavka-v1", export)
    assert not webhook_matches_export("/webhook/xpoptavka-v9", export)
    assert not webhook_matches_export("/webhook/poptavka", export)


def test_webhook_path_is_read_from_the_list_export_of_the_n8n_cli(tmp_path: Path) -> None:
    export = tmp_path / "e.json"
    node = {"type": "n8n-nodes-base.webhook", "parameters": {"path": "poptavka-v9"}}
    export.write_text(json.dumps([{"nodes": [node]}]), encoding="utf-8")

    assert export_webhook_paths(export) == ["poptavka-v9"]
    assert webhook_matches_export("/webhook/poptavka-v9", export)
    assert not webhook_matches_export("/webhook/poptavka-v1", export)


@pytest.mark.parametrize(
    "content", ["not json", "[]", '[1, {"nodes": 5}]', '{"nodes": [1, {"type": "x"}]}']
)
def test_export_without_a_readable_webhook_path_matches_nothing(
    tmp_path: Path, content: str
) -> None:
    export = tmp_path / "e.json"
    export.write_text(content, encoding="utf-8")

    assert export_webhook_paths(export) == []
    assert not webhook_matches_export("/webhook/poptavka-v1", export)
    assert export_webhook_paths(tmp_path / "missing.json") == []


def test_missing_export_gives_no_hash(tmp_path: Path) -> None:
    assert workflow_hash("x", {"x": tmp_path / "missing.json"}) is None


def test_manifest_is_never_overwritten(tmp_path: Path) -> None:
    manifest = build_manifest(
        run_id="r",
        workflow="v-test",
        model="m",
        runs=1,
        planned_evidence_files=1,
        case_ids=["GLD-901"],
        started_utc="2026-01-01T00:00:00.000000Z",
        ended_utc="2026-01-01T00:00:01.000000Z",
        webhook_url="http://localhost/p",
    )
    write_manifest(manifest, tmp_path / "r")

    with pytest.raises(FileExistsError):
        write_manifest(manifest, tmp_path / "r")
