"""The manifest of an evaluation run: what was planned, so a report can tell a complete run.

`run_manifest.json` is written at the end of a pytest session into the main evidence folder
(`reports/runs/<run_id>/`), next to the evidence files of the repeated tool-use tests. The report
script (scripts/build_report.py) refuses a folder whose evidence does not match it.

Only these fields are stored. No host, no header and no environment value: the webhook URL
is reduced to its path (the path may also be repeated in an agent answer, so it is not a secret).
"""

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from tests.workflow_guard import V1_EXPORT, V2_EXPORT, workflow_fingerprint

MANIFEST_NAME = "run_manifest.json"
FINGERPRINT_FIELD = "workflow_sha256"

# label of the workflow (`AGENT_VERSION`) -> the export file that is hashed into the manifest;
# any other label has no known export, so its hash is None
WORKFLOW_EXPORTS = {"v1": V1_EXPORT, "v2": V2_EXPORT}


def normalise_label(label: str) -> str:
    return label.strip().lower()


def webhook_path(url: str) -> str:
    """The path of the webhook URL; nothing else (no host, port, user info, query or fragment)."""
    return urlsplit(url).path


def workflow_hash(label: str, exports: dict[str, Path] | None = None) -> str | None:
    """SHA-256 of the export of the labelled workflow (line endings normalised), else None."""
    export = (WORKFLOW_EXPORTS if exports is None else exports).get(normalise_label(label))
    return workflow_fingerprint(export) if export is not None and export.is_file() else None


def build_manifest(
    *,
    run_id: str,
    workflow: str,
    model: str,
    runs: int,
    planned_evidence_files: int,
    case_ids: list[str],
    started_utc: str,
    ended_utc: str,
    webhook_url: str,
    exports: dict[str, Path] | None = None,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "workflow": workflow,
        "model": model,
        "runs": runs,
        "planned_evidence_files": planned_evidence_files,
        "case_ids": case_ids,
        "started_utc": started_utc,
        "ended_utc": ended_utc,
        "webhook_path": webhook_path(webhook_url),
        FINGERPRINT_FIELD: workflow_hash(workflow, exports),
    }


def write_manifest(manifest: dict[str, Any], folder: Path) -> Path:
    """Write <folder>/run_manifest.json; an existing manifest is never overwritten."""
    path = folder / MANIFEST_NAME
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return path
