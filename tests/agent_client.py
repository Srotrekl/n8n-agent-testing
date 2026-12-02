"""The only place where the tests talk to the agent (the n8n webhook)."""

import time
from typing import Any

import requests

from tests.evidence import Evidence, utc_now
from tests.fallback import is_fallback
from tests.response_validator import ResponseValidator


class AgentClient:
    """Sends one dataset case to the webhook and records what happened into the evidence."""

    def __init__(
        self, webhook_url: str, timeout_s: int, validator: ResponseValidator, evidence: Evidence
    ) -> None:
        self._webhook_url = webhook_url
        self._timeout_s = timeout_s
        self._validator = validator
        self._evidence = evidence

    def send(self, case: dict[str, Any]) -> Evidence:
        """Post the case input and return the filled record (status, latency, answer, errors).

        The request is recorded before it is sent, so a timeout or a refused connection also
        leaves evidence. One call per test: a second one would overwrite the first record.
        """
        record = self._evidence
        if record.case_id is not None:
            raise RuntimeError("only one agent call per test: evidence holds one request")
        record.case_id = case["id"]
        record.request = dict(case["input"])
        record.timestamp_utc = utc_now()

        started = time.perf_counter()
        try:
            response = requests.post(
                self._webhook_url, json=record.request, timeout=self._timeout_s
            )
        finally:
            record.latency_ms = round((time.perf_counter() - started) * 1000)

        record.http_status = response.status_code
        record.response_raw = response.text
        record.response_parsed, record.schema_errors = self._validator.parse_and_validate(
            response.text
        )
        record.fallback_answer = is_fallback(record.response_parsed)
        return record
