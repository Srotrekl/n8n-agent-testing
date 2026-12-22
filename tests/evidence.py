"""Evidence: one JSON file per test call, so every result can be checked later."""

import json
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

RUNS_DIR = Path(__file__).resolve().parent.parent / "reports" / "runs"


@dataclass
class Evidence:
    """The whole content of one evidence file.

    Only these fields are stored. Do not add headers, URLs, error messages or environment
    values: they could leak a secret or a local setting. The agent answer (response_raw) is
    stored unchanged, so it holds whatever the agent or n8n sent back.
    """

    run_id: str
    workflow: str
    model: str
    timestamp_utc: str | None = None
    case_id: str | None = None
    repeat: int = 1  # 1-based number of the repeat (`--runs N`); 1 for a single run
    request: dict[str, str] | None = None
    http_status: int | None = None
    latency_ms: int | None = None
    response_raw: str | None = None
    response_parsed: Any = None
    schema_errors: list[str] | None = None  # None = there was no response to validate
    fallback_answer: bool = False  # the answer is the Code node fallback, not a decision
    verdict: str = "error"


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def new_run_id() -> str:
    """Sortable by time; the random suffix separates runs started in the same second."""
    return f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"


def verdict_for(outcome: str | None, http_status: int | None) -> str:
    """Translate the pytest outcome of the test into the evidence verdict.

    pass = test passed, fail = the agent answered and the test failed,
    error = no answer from the agent (or the test never ran), skipped = test skipped.
    """
    if outcome == "passed":
        return "pass"
    if outcome == "skipped":
        return "skipped"
    if outcome == "failed" and http_status is not None:
        return "fail"
    return "error"


def evidence_file_name(case_id: str | None, repeat: int, numbered: bool) -> str:
    """`<case_id>.json`, or `<case_id>.r<repeat>.json` when the case is repeated (`--runs N`)."""
    return f"{case_id}.r{repeat}.json" if numbered else f"{case_id}.json"


def write_evidence(evidence: Evidence, runs_dir: Path = RUNS_DIR, numbered: bool = False) -> Path:
    """Write <runs_dir>/<run_id>/<case_id>[.r<repeat>].json. Never overwrites an existing file."""
    name = evidence_file_name(evidence.case_id, evidence.repeat, numbered)
    path = runs_dir / evidence.run_id / name
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(asdict(evidence), ensure_ascii=False, indent=2)
    # backslashreplace keeps the file writable if a model returns a broken character
    with path.open("x", encoding="utf-8", errors="backslashreplace", newline="\n") as file:
        file.write(text + "\n")
    return path
