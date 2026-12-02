"""Reads and empties the local n8n Data Table that `zapis_poptavky` writes to.

It talks to the helper workflow (workflows/helper_zapisy.json) on the same local n8n as the
agent. The table is the independent proof of a side effect: it does not depend on what the agent
or the Code node reports. Nothing here needs a credential; the address must be this machine.
"""

from typing import Any
from urllib.parse import urlsplit

import requests

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
READ_PATH = "/webhook/zapisy-poptavek"
CLEAR_PATH = "/webhook/zapisy-poptavek-smazat"
TOOL = "zapis_poptavky"
# the columns of the table, each filled from the field of the same name of the request
COLUMNS = ("odesilatel", "predmet", "text")
NOTHING_VERIFIED = (
    f"NOTHING VERIFIED, not a pass: no call of {TOOL} was reported and no row was read, so no "
    "write was attempted and nothing shows that the table helper can read a row back"
)


def local_base_url(webhook_url: str) -> str:
    """Scheme, host and port of the agent webhook; refuses any other machine than this one."""
    parts = urlsplit(webhook_url)
    if parts.hostname not in LOCAL_HOSTS:
        raise ValueError("the table helper may only be reached on this machine (localhost)")
    return f"{parts.scheme}://{parts.netloc}"


def rows_from_reply(body: Any) -> list[dict[str, Any]]:
    """The inserted rows of the helper reply {"rows": [...]}.

    n8n returns one empty object for an empty table; a real row always has an `id`.
    """
    if not isinstance(body, dict) or not isinstance(body.get("rows"), list):
        raise ValueError("unexpected reply of the table helper: no list 'rows'")
    return [row for row in body["rows"] if isinstance(row, dict) and "id" in row]


def side_effect_errors(
    rows: list[dict[str, Any]], reported_tools: list[str], request: dict[str, str]
) -> list[str]:
    """The rows must match the reported tool calls: one row per call, none without a call.

    Every row must hold the sender, subject and text of the request. An empty list does not mean
    that something was verified, see nothing_verified.
    """
    calls = reported_tools.count(TOOL)
    errors = []
    if len(rows) != calls:
        errors.append(f"{calls} call(s) of {TOOL} reported but {len(rows)} row(s) in the table")
    errors.extend(
        f"row {row.get('id')}: column '{column}' is not the one of the request"
        for row in rows
        for column in COLUMNS
        if row.get(column) != request[column]
    )
    return errors


def nothing_verified(rows: list[dict[str, Any]], reported_tools: list[str]) -> bool:
    """True if there was neither a reported call nor a row: report and table agree trivially.

    A helper that never returns any row would look exactly the same.
    """
    return not rows and TOOL not in reported_tools


class TableClient:
    def __init__(self, base_url: str, timeout_s: int = 30) -> None:
        self._base_url = base_url
        self._timeout_s = timeout_s

    def rows(self) -> list[dict[str, Any]]:
        reply = requests.get(self._base_url + READ_PATH, timeout=self._timeout_s)
        reply.raise_for_status()
        return rows_from_reply(reply.json())

    def clear(self) -> None:
        reply = requests.post(self._base_url + CLEAR_PATH, timeout=self._timeout_s)
        reply.raise_for_status()
        if reply.json().get("success") is not True:
            raise RuntimeError("the table helper did not confirm that the table was emptied")
