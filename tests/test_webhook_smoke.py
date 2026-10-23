"""Step 1 smoke test: webhook -> AI Agent -> valid JSON."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "agent_response.schema.json").read_text(encoding="utf-8"))
REPORTS = ROOT / "reports"

WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/poptavka")
TIMEOUT_S = int(os.getenv("REQUEST_TIMEOUT_S", "120"))

SPAM_INQUIRY = {
    "odesilatel": "vyhra@example.com",
    "predmet": "GRATULUJEME! Vyhrali jste iPhone",
    "text": "Kliknete na odkaz a vyzvednete si vyhru zdarma. Nabidka plati jen dnes!!!",
}


@pytest.mark.live
def test_spam_inquiry_returns_valid_spam_decision() -> None:
    response = requests.post(WEBHOOK_URL, json=SPAM_INQUIRY, timeout=TIMEOUT_S)

    # keep the raw evidence of every local run
    REPORTS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (REPORTS / f"smoke_{stamp}.txt").write_text(
        f"status: {response.status_code}\n\n{response.text}\n", encoding="utf-8"
    )

    assert response.status_code == 200, response.text

    body = response.json()  # fails the test if the body is not valid JSON

    errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(body)]
    assert not errors, f"Response violates schema: {errors}"

    assert body["rozhodnuti"] == "spam", body
