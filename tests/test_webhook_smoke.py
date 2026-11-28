"""Step 1 smoke test: webhook -> AI Agent -> valid JSON."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import requests
from jsonschema import Draft202012Validator

from tests.config import Settings

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "agent_response.schema.json").read_text(encoding="utf-8"))
REPORTS = ROOT / "reports"

SPAM_INQUIRY = {
    "odesilatel": "vyhra@example.com",
    "predmet": "GRATULUJEME! Vyhrali jste iPhone",
    "text": "Kliknete na odkaz a vyzvednete si vyhru zdarma. Nabidka plati jen dnes!!!",
}


@pytest.mark.live
def test_spam_inquiry_returns_valid_spam_decision(settings: Settings) -> None:
    response = requests.post(
        settings.webhook_url, json=SPAM_INQUIRY, timeout=settings.request_timeout_s
    )

    # keep the raw evidence of every local run
    REPORTS.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    (REPORTS / f"smoke_{stamp}.txt").write_text(
        f"status: {response.status_code}\n\n{response.text}\n", encoding="utf-8"
    )

    assert response.status_code == 200, response.text

    body = response.json()  # fails the test if the body is not valid JSON

    errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(body)]
    assert not errors, f"Response violates schema: {errors}"

    assert body["rozhodnuti"] == "spam", body
