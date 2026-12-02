"""Offline guard of the helper workflow: it may only read the rows of one table and empty it."""

import copy
from collections.abc import Callable
from typing import Any

import pytest

from tests.workflow_guard import (
    ALLOWED_ORIGIN,
    HELPER_EXPORT,
    helper_guard_errors,
    load_workflow,
)

Workflow = dict[str, Any]


def _helper() -> Workflow:
    return load_workflow(HELPER_EXPORT)


def _node(workflow: Workflow, name: str) -> dict[str, Any]:
    return next(node for node in workflow["nodes"] if node["name"] == name)


def test_helper_export_passes_the_guard() -> None:
    assert helper_guard_errors(_helper()) == []


@pytest.mark.parametrize(
    "node_type",
    [
        "n8n-nodes-base.httpRequest",
        "n8n-nodes-base.emailSend",
        "n8n-nodes-base.code",
        "n8n-nodes-base.executeWorkflow",
        "n8n-nodes-base.set",
    ],
)
def test_helper_node_type_outside_the_allow_list_is_rejected(node_type: str) -> None:
    workflow = _helper()
    workflow["nodes"].append({"name": "Extra", "type": node_type, "parameters": {}})

    assert helper_guard_errors(workflow) == [f"node 'Extra': type '{node_type}' is not allowed"]


@pytest.mark.parametrize(
    ("resource", "operation"),
    [("row", "insert"), ("row", "update"), ("row", "deleteRows"), ("table", "delete")],
)
def test_helper_with_another_table_operation_is_rejected(resource: str, operation: str) -> None:
    workflow = _helper()
    parameters = _node(workflow, "Precist radky")["parameters"]
    parameters["resource"], parameters["operation"] = resource, operation

    assert "Data Table nodes may only read rows (once) and clear the table (once)" in (
        helper_guard_errors(workflow)
    )


def test_helper_with_a_second_data_table_node_is_rejected() -> None:
    workflow = _helper()
    workflow["nodes"].append(copy.deepcopy(_node(workflow, "Precist radky")) | {"name": "Druhy"})

    assert helper_guard_errors(workflow) == [
        "Data Table nodes may only read rows (once) and clear the table (once)"
    ]


def test_helper_working_on_another_table_is_rejected() -> None:
    workflow = _helper()
    _node(workflow, "Vymazat tabulku")["parameters"]["dataTableId"] = {
        "__rl": True,
        "mode": "name",
        "value": "jina_tabulka",
    }

    assert helper_guard_errors(workflow) == [
        "node 'Vymazat tabulku': must use the table 'poptavky_zapisy' selected by name"
    ]


@pytest.mark.parametrize(
    ("method", "path"), [("POST", "zapisy-poptavek"), ("GET", "jina-cesta")], ids=["method", "path"]
)
def test_helper_with_another_webhook_is_rejected(method: str, path: str) -> None:
    workflow = _helper()
    parameters = _node(workflow, "Webhook cteni")["parameters"]
    parameters["httpMethod"], parameters["path"] = method, path

    assert helper_guard_errors(workflow) == [
        "webhooks must be exactly GET zapisy-poptavek and POST zapisy-poptavek-smazat"
    ]


def test_helper_with_a_third_webhook_is_rejected() -> None:
    workflow = _helper()
    workflow["nodes"].append(copy.deepcopy(_node(workflow, "Webhook cteni")) | {"name": "Treti"})

    assert helper_guard_errors(workflow) == [
        "webhooks must be exactly GET zapisy-poptavek and POST zapisy-poptavek-smazat"
    ]


def test_helper_node_with_credentials_is_rejected() -> None:
    workflow = _helper()
    _node(workflow, "Precist radky")["credentials"] = {"someApi": {"id": "1", "name": "x"}}

    assert helper_guard_errors(workflow) == ["node 'Precist radky': must not use credentials"]


def test_helper_with_a_disabled_node_or_a_redirecting_reply_is_rejected() -> None:
    workflow = _helper()
    _node(workflow, "Vymazat tabulku")["disabled"] = True
    _node(workflow, "Odpoved cteni")["parameters"] = {"respondWith": "redirect", "options": {}}

    assert helper_guard_errors(workflow) == [
        "node 'Vymazat tabulku': must not be disabled",
        "node 'Odpoved cteni': may only return the first incoming item",
    ]


# --- the exact chains --------------------------------------------------------------------

READ_CHAIN = "GET zapisy-poptavek: must run exactly dataTable get -> aggregate -> respondToWebhook"
CLEAR_CHAIN = "POST zapisy-poptavek-smazat: must run exactly dataTable clear -> respondToWebhook"
NOTHING_ELSE = "there must be no other node or link than those of the two chains"


def _link(target: str) -> dict[str, Any]:
    return {"node": target, "type": "main", "index": 0}


def _connect(workflow: Workflow, source: str, *targets: str) -> None:
    workflow["connections"][source] = {"main": [[_link(target) for target in targets]]}


def _swap_webhooks(workflow: Workflow) -> None:
    """The reading (GET) webhook empties the table, the POST one reads it."""
    _connect(workflow, "Webhook cteni", "Vymazat tabulku")
    _connect(workflow, "Webhook smazani", "Precist radky")


def _read_also_clears(workflow: Workflow) -> None:
    _connect(workflow, "Webhook cteni", "Precist radky", "Vymazat tabulku")


def _clear_after_read(workflow: Workflow) -> None:
    _connect(workflow, "Precist radky", "Sbalit radky", "Vymazat tabulku")


def _skip_aggregate(workflow: Workflow) -> None:
    _connect(workflow, "Precist radky", "Odpoved cteni")


def _clear_not_connected(workflow: Workflow) -> None:
    del workflow["connections"]["Webhook smazani"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (_swap_webhooks, [READ_CHAIN, CLEAR_CHAIN]),
        (_read_also_clears, [READ_CHAIN]),
        (_clear_after_read, [READ_CHAIN]),
        (_skip_aggregate, [READ_CHAIN]),
        (_clear_not_connected, [CLEAR_CHAIN]),
    ],
    ids=[
        "get-wired-to-clear",
        "read-webhook-also-clears",
        "clear-after-read",
        "aggregate-skipped",
        "clear-not-connected",
    ],
)
def test_helper_with_other_links_is_rejected(
    change: Callable[[Workflow], None], expected: list[str]
) -> None:
    workflow = _helper()
    change(workflow)

    assert helper_guard_errors(workflow) == expected


def _extra_link_after_reply(workflow: Workflow) -> None:
    _connect(workflow, "Odpoved cteni", "Vymazat tabulku")


def _extra_link_of_another_kind(workflow: Workflow) -> None:
    workflow["connections"]["Precist radky"]["ai_tool"] = [[_link("Vymazat tabulku")]]


def _loose_node(workflow: Workflow) -> None:
    workflow["nodes"].append(copy.deepcopy(_node(workflow, "Sbalit radky")) | {"name": "Volny"})


@pytest.mark.parametrize(
    "change",
    [_extra_link_after_reply, _extra_link_of_another_kind, _loose_node],
    ids=["link-after-reply", "other-kind-of-link", "unconnected-node"],
)
def test_helper_with_anything_besides_the_two_chains_is_rejected(
    change: Callable[[Workflow], None],
) -> None:
    workflow = _helper()
    change(workflow)

    assert helper_guard_errors(workflow) == [NOTHING_ELSE]


# --- exact parameters, versions and error handling ---------------------------------------

ID_FILTER = {
    "matchType": "allConditions",
    "filters": {"conditions": [{"keyName": "id", "condition": "eq", "keyValue": "-1"}]},
}


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("Precist radky", ID_FILTER),
        ("Precist radky", {"returnAll": False, "limit": 1}),
        ("Precist radky", {"returnAll": False}),
        ("Vymazat tabulku", {"options": {"dryRun": True}}),
        ("Sbalit radky", {"include": "allFieldsExcept", "fieldsToExclude": "id"}),
        ("Sbalit radky", {"destinationFieldName": "data"}),
        ("Sbalit radky", {"options": {"includeBinaries": True}}),
        ("Webhook cteni", {"options": {"allowedOrigins": "*"}}),
        ("Webhook cteni", {"options": {}}),
        ("Webhook smazani", {"options": {"allowedOrigins": "http://evil.example.com"}}),
        ("Webhook smazani", {"options": {"allowedOrigins": f"{ALLOWED_ORIGIN},*"}}),
        ("Webhook smazani", {"options": {"allowedOrigins": ALLOWED_ORIGIN, "ignoreBots": True}}),
        ("Webhook smazani", {"responseMode": "onReceived"}),
        ("Webhook cteni", {"multipleMethods": True}),
    ],
    ids=[
        "read-filtered-by-id",
        "read-limited",
        "read-not-all",
        "clear-with-option",
        "aggregate-drops-id",
        "aggregate-other-field",
        "aggregate-option",
        "origin-any",
        "origin-missing",
        "origin-foreign",
        "origin-list-with-any",
        "other-webhook-option",
        "answer-before-clearing",
        "extra-webhook-parameter",
    ],
)
def test_helper_with_other_parameters_is_rejected(name: str, changes: dict[str, Any]) -> None:
    workflow = _helper()
    _node(workflow, name)["parameters"].update(changes)

    errors = helper_guard_errors(workflow)

    assert len(errors) == 1, errors
    assert errors[0].startswith(f"node '{name}': parameters must be exactly ")


@pytest.mark.parametrize("name", [node["name"] for node in _helper()["nodes"]])
def test_helper_node_of_another_version_is_rejected(name: str) -> None:
    workflow = _helper()
    _node(workflow, name)["typeVersion"] = 99

    errors = helper_guard_errors(workflow)

    assert len(errors) == 1, errors
    assert errors[0].startswith(f"node '{name}': typeVersion must be ")


@pytest.mark.parametrize(
    ("name", "setting", "value"),
    [
        ("Precist radky", "onError", "continueRegularOutput"),
        ("Precist radky", "continueOnFail", True),
        ("Precist radky", "alwaysOutputData", False),
        ("Vymazat tabulku", "onError", "continueRegularOutput"),
        ("Vymazat tabulku", "alwaysOutputData", True),
        ("Webhook cteni", "retryOnFail", True),
        ("Sbalit radky", "executeOnce", True),
    ],
)
def test_helper_with_other_error_handling_is_rejected(
    name: str, setting: str, value: str | bool
) -> None:
    workflow = _helper()
    _node(workflow, name)[setting] = value

    errors = helper_guard_errors(workflow)

    assert len(errors) == 1, errors
    assert errors[0].startswith(f"node '{name}': setting {setting} must be ")
