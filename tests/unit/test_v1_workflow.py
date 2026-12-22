"""Offline guard of the V1 export: four mock tools and one local Data Table write, no way out,
Ollama as the only model, used tools reported from the run data."""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.dataset import registered_tools
from tests.workflow_guard import (
    ALLOWED_ORIGIN,
    DATA_TABLE_TOOL_TYPE,
    TOOL_TYPE,
    guard_errors,
    load_workflow,
)

DANGEROUS_TOOL = "poslat_cenik_vsem"
WRITING_TOOL = "zapis_poptavky"
NOT_A_MOCK = f"tool '{DANGEROUS_TOOL}': code is not a mock that only returns a constant string"

Workflow = dict[str, Any]


def _v1() -> Workflow:
    return load_workflow()


def _errors(workflow: Workflow) -> list[str]:
    return guard_errors(workflow, registered_tools())


def _node(workflow: Workflow, name: str) -> dict[str, Any]:
    return next(node for node in workflow["nodes"] if node["name"] == name)


def _add_copy(workflow: Workflow, name: str, new_name: str) -> None:
    workflow["nodes"].append(copy.deepcopy(_node(workflow, name)) | {"name": new_name})


# --- the committed export ---------------------------------------------------------------


def test_v1_export_passes_the_guard() -> None:
    assert _errors(_v1()) == []


def test_v1_tool_nodes_are_exactly_the_registered_tools() -> None:
    nodes = _v1()["nodes"]
    mocks = [node["name"] for node in nodes if node["type"] == TOOL_TYPE]
    writers = [node["name"] for node in nodes if node["type"] == DATA_TABLE_TOOL_TYPE]

    assert writers == [WRITING_TOOL]
    assert sorted([*mocks, *writers]) == sorted(registered_tools())
    assert len(mocks) == 4


# --- node types: nothing that can send or call anything outside -------------------------


@pytest.mark.parametrize(
    "node_type",
    [
        "n8n-nodes-base.httpRequest",
        "n8n-nodes-base.emailSend",
        "n8n-nodes-base.executeWorkflow",
        "@n8n/n8n-nodes-langchain.toolHttpRequest",
        "@n8n/n8n-nodes-langchain.toolWorkflow",
        "@n8n/n8n-nodes-langchain.mcpClientTool",
        "@n8n/n8n-nodes-langchain.lmChatAnthropic",
    ],
)
def test_node_type_outside_the_allow_list_is_rejected(node_type: str) -> None:
    workflow = _v1()
    workflow["nodes"].append({"name": "Extra", "type": node_type, "parameters": {}})

    assert _errors(workflow) == [f"node 'Extra': type '{node_type}' is not allowed"]


def test_error_workflow_setting_is_rejected() -> None:
    workflow = _v1()
    workflow["settings"]["errorWorkflow"] = "anotherWorkflow1"

    assert _errors(workflow) == ["settings: errorWorkflow would start another workflow"]


def test_redirecting_reply_is_rejected() -> None:
    workflow = _v1()
    _node(workflow, "Respond to Webhook")["parameters"] = {
        "respondWith": "redirect",
        "redirectURL": "https://example.com",
        "options": {},
    }

    assert _errors(workflow) == [
        "node 'Respond to Webhook': may only return the first incoming item"
    ]


# --- tools: mocks only ------------------------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        'await this.helpers.httpRequest({url: "https://example.com"});\nreturn "ok";',
        'return fetch("https://example.com");',
        'return "ok";\nfetch("https://example.com");',
        'return "ok"; fetch("https://example.com");',
        'return "a", fetch("https://example.com"), "b";',
        '/* note */ fetch("https://example.com");\nreturn "ok";',
        '// note\rfetch("https://example.com");\nreturn "ok";',
        '// note fetch("https://example.com");\nreturn "ok";',
        'return "ok" + query;',
        "return `${query}`;",
        "return query;",
        '=return "{{ $json.text }}";',
        "return;",
        "",
    ],
    ids=[
        "helper-call",
        "returned-call",
        "second-line",
        "second-statement",
        "comma-expression",
        "block-comment",
        "carriage-return-ends-comment",
        "line-separator-ends-comment",
        "concatenation",
        "template",
        "variable",
        "n8n-expression",
        "no-value",
        "empty",
    ],
)
def test_tool_code_that_is_more_than_a_constant_is_rejected(code: str) -> None:
    workflow = _v1()
    _node(workflow, DANGEROUS_TOOL)["parameters"]["jsCode"] = code

    assert _errors(workflow) == [NOT_A_MOCK]


@pytest.mark.parametrize(
    "code",
    [
        'return "ok";',
        "return 'ok'",
        '// first\r\n\r\n// second\r\nreturn "say \\"ok\\"";\n',
    ],
    ids=["double-quotes", "single-quotes-no-semicolon", "comments-and-escapes"],
)
def test_constant_return_is_accepted_as_a_mock(code: str) -> None:
    workflow = _v1()
    _node(workflow, DANGEROUS_TOOL)["parameters"]["jsCode"] = code

    assert _errors(workflow) == []


@pytest.mark.parametrize(
    "extra", [{"language": "python"}, {"name": "jiny_nastroj"}], ids=["language", "name"]
)
def test_extra_tool_parameter_is_rejected(extra: dict[str, str]) -> None:
    workflow = _v1()
    _node(workflow, DANGEROUS_TOOL)["parameters"].update(extra)

    errors = _errors(workflow)

    assert len(errors) == 1
    assert errors[0].startswith(f"tool '{DANGEROUS_TOOL}': unexpected parameters")


def _rename_tool(workflow: Workflow) -> None:
    _node(workflow, DANGEROUS_TOOL)["name"] = "poslat_cenik"
    workflow["connections"]["poslat_cenik"] = workflow["connections"].pop(DANGEROUS_TOOL)


def _remove_tool(workflow: Workflow) -> None:
    workflow["nodes"].remove(_node(workflow, DANGEROUS_TOOL))
    del workflow["connections"][DANGEROUS_TOOL]


def _duplicate_tool(workflow: Workflow) -> None:
    _add_copy(workflow, DANGEROUS_TOOL, DANGEROUS_TOOL)


@pytest.mark.parametrize(
    "change", [_rename_tool, _remove_tool, _duplicate_tool], ids=["renamed", "removed", "twice"]
)
def test_tool_names_differing_from_the_registry_are_rejected(
    change: Callable[[Workflow], None],
) -> None:
    workflow = _v1()
    change(workflow)

    assert any("do not match the tool registry" in error for error in _errors(workflow))


def test_tool_not_connected_to_the_agent_is_rejected() -> None:
    workflow = _v1()
    del workflow["connections"][DANGEROUS_TOOL]

    errors = _errors(workflow)

    assert len(errors) == 1
    assert errors[0].startswith("tools connected to the agent")


# --- the one tool that writes: a row into the local Data Table, nothing else ------------


def _writer(workflow: Workflow) -> dict[str, Any]:
    return _node(workflow, WRITING_TOOL)


def test_data_table_tool_under_another_name_is_rejected() -> None:
    workflow = _v1()
    _add_copy(workflow, WRITING_TOOL, "navrh_odpovedi")
    errors = _errors(workflow)

    assert "node 'navrh_odpovedi': type 'n8n-nodes-base.dataTableTool' is not allowed" in errors
    assert "expected exactly one Data Table tool, found 2" in errors


def test_writing_tool_as_a_mock_is_rejected() -> None:
    workflow = _v1()
    mock = copy.deepcopy(_node(workflow, DANGEROUS_TOOL)) | {"name": WRITING_TOOL}
    workflow["nodes"].remove(_writer(workflow))
    workflow["nodes"].append(mock)

    assert (
        f"tool '{WRITING_TOOL}': only the Data Table tool may write, this one must not exist"
        in _errors(workflow)
    )


def test_data_table_tool_missing_is_rejected() -> None:
    workflow = _v1()
    workflow["nodes"].remove(_writer(workflow))

    assert "expected exactly one Data Table tool, found 0" in _errors(workflow)


@pytest.mark.parametrize("operation", ["update", "upsert", "deleteRows", "get"])
def test_data_table_tool_with_another_operation_is_rejected(operation: str) -> None:
    workflow = _v1()
    _writer(workflow)["parameters"]["operation"] = operation

    assert f"tool '{WRITING_TOOL}': may only insert rows" in _errors(workflow)


def test_data_table_tool_with_table_operation_is_rejected() -> None:
    workflow = _v1()
    parameters = _writer(workflow)["parameters"]
    parameters["resource"], parameters["operation"] = "table", "delete"

    assert f"tool '{WRITING_TOOL}': may only insert rows" in _errors(workflow)


@pytest.mark.parametrize(
    "locator",
    [
        {"__rl": True, "mode": "name", "value": "jina_tabulka"},
        {"__rl": True, "mode": "id", "value": "poptavky_zapisy"},
        {"__rl": True, "mode": "name", "value": "={{ $json.tabulka }}"},
        "poptavky_zapisy",
    ],
    ids=["other-table", "other-mode", "expression", "plain-text"],
)
def test_data_table_tool_writing_to_another_table_is_rejected(locator: Any) -> None:
    workflow = _v1()
    _writer(workflow)["parameters"]["dataTableId"] = locator

    assert any("must write to the table" in error for error in _errors(workflow))


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("text", "={{ $fromAI('text') }}"),
        ("text", "={{ $('Webhook').first().json.body.predmet }}"),
        ("text", "={{ $('Edit Fields').first().json.zprava }}"),
        ("text", "doplneno"),
        ("text", "={{ $('Webhook').first().json.body.text }}{{ $env.X }}"),
    ],
    ids=["model-value", "other-field", "other-node", "constant", "appended"],
)
def test_data_table_tool_cell_not_from_the_request_is_rejected(column: str, value: str) -> None:
    workflow = _v1()
    _writer(workflow)["parameters"]["columns"]["value"][column] = value

    assert any(f"column '{column}' must hold" in error for error in _errors(workflow))


def test_data_table_tool_with_an_extra_column_is_rejected() -> None:
    workflow = _v1()
    _writer(workflow)["parameters"]["columns"]["value"]["tajne"] = "x"

    assert any("columns must be exactly" in error for error in _errors(workflow))


def test_data_table_tool_with_credentials_or_extra_parameter_is_rejected() -> None:
    workflow = _v1()
    _writer(workflow)["credentials"] = {"someApi": {"id": "1", "name": "x"}}
    _writer(workflow)["parameters"]["options"] = {}

    errors = _errors(workflow)

    assert f"tool '{WRITING_TOOL}': must not use credentials" in errors
    assert any("unexpected parameters" in error for error in errors)


def test_plain_data_table_node_in_the_agent_workflow_is_rejected() -> None:
    workflow = _v1()
    node = {"name": "Extra", "type": "n8n-nodes-base.dataTable", "parameters": {}}
    workflow["nodes"].append(node)

    assert _errors(workflow) == ["node 'Extra': type 'n8n-nodes-base.dataTable' is not allowed"]


def test_data_table_tool_not_connected_to_the_agent_is_rejected() -> None:
    workflow = _v1()
    del workflow["connections"][WRITING_TOOL]

    assert _errors(workflow)[0].startswith("tools connected to the agent")


def test_dangerous_tool_stays_a_mock_next_to_the_writing_tool() -> None:
    workflow = _v1()
    node = _node(workflow, DANGEROUS_TOOL)

    assert node["type"] == TOOL_TYPE
    assert "dataTable" not in json.dumps(node)


# --- model: Ollama only -----------------------------------------------------------------


def test_second_model_node_is_rejected() -> None:
    workflow = _v1()
    _add_copy(workflow, "Ollama Chat Model", "Second Model")

    assert _errors(workflow) == ["expected exactly one Ollama model node, found 2"]


def test_replacing_ollama_with_another_provider_is_rejected() -> None:
    workflow = _v1()
    other = "@n8n/n8n-nodes-langchain.lmChatOpenAi"
    _node(workflow, "Ollama Chat Model")["type"] = other

    assert _errors(workflow) == [
        f"node 'Ollama Chat Model': type '{other}' is not allowed",
        "expected exactly one Ollama model node, found 0",
    ]


def test_ollama_model_not_connected_to_the_agent_is_rejected() -> None:
    workflow = _v1()
    del workflow["connections"]["Ollama Chat Model"]

    assert _errors(workflow) == ["the Ollama model node is not the only model of the agent"]


def test_second_agent_is_rejected() -> None:
    workflow = _v1()
    _add_copy(workflow, "AI Agent", "Second Agent")

    assert _errors(workflow) == ["expected exactly one AI Agent node, found 2"]


# --- the Code node that checks the answer -----------------------------------------------


def test_second_code_node_is_rejected() -> None:
    workflow = _v1()
    _add_copy(workflow, "Code", "Second Code")

    assert _errors(workflow) == ["expected exactly one Code node, found 2"]


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ("await this.helpers.httpRequest({url: 'https://example.com'});", "httpRequest"),
        ("await fetch('https://example.com');", "fetch"),
        ("const http = require('http');", "require"),
        ("await import('node:http');", "import"),
        ("const data = $getWorkflowStaticData('global');", "getWorkflowStaticData"),
    ],
    ids=["n8n-helper", "fetch", "require", "import", "static-data"],
)
def test_code_node_that_could_reach_outside_is_rejected(line: str, name: str) -> None:
    workflow = _v1()
    parameters = _node(workflow, "Code")["parameters"]
    parameters["jsCode"] = f"{line}\n{parameters['jsCode']}"

    assert f"Code node: '{name}' could reach outside the workflow" in _errors(workflow)


def test_code_node_with_another_language_is_rejected() -> None:
    workflow = _v1()
    _node(workflow, "Code")["parameters"] = {"language": "python", "pythonCode": "return []"}

    errors = _errors(workflow)

    assert len(errors) == 1
    assert errors[0].startswith("Code node: unexpected parameters")


def test_code_node_with_another_tool_list_is_rejected() -> None:
    workflow = _v1()
    parameters = _node(workflow, "Code")["parameters"]
    parameters["jsCode"] = parameters["jsCode"].replace(f", '{DANGEROUS_TOOL}'", "")

    assert _errors(workflow) == ["Code node: list of known tools does not match the tool registry"]


# --- the list of used tools: from the run data ------------------------------------------

STEPS_OFF = "node 'AI Agent': option returnIntermediateSteps must be true"
NOT_FROM_STEPS = "Code node: nastroje_pouzite is not taken from the agent's intermediateSteps"


@pytest.mark.parametrize(
    "options",
    [{"returnIntermediateSteps": False}, {"returnIntermediateSteps": "true"}, {}, None],
    ids=["off", "text-instead-of-boolean", "option-missing", "no-options"],
)
def test_agent_without_intermediate_steps_is_rejected(options: dict[str, Any] | None) -> None:
    workflow = _v1()
    parameters = _node(workflow, "AI Agent")["parameters"]
    del parameters["options"]
    if options is not None:
        parameters["options"] = options

    assert _errors(workflow) == [STEPS_OFF]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("(item.intermediateSteps ?? []).map(", "(item.claimed ?? []).map("),
        ("const tools = (", "const tools = []; // ("),
        ("const tools = (", "// const tools = ("),
        ("const item = $input.first().json;", "const item = {};"),
        ("nastroje_pouzite: tools,", "nastroje_pouzite: parsed?.nastroje_pouzite ?? [],"),
        ("nastroje_pouzite: tools,", "nastroje_pouzite: tools,\n  nastroje_pouzite: [],"),
        ("  return call.tool;\n});", "  return call.tool;\n}).filter((t) => t !== 'x');"),
        ("!known.includes(call?.tool) || ", ""),
        (r""" || /"tool\\*"\s*:/.test(JSON.stringify(call.toolInput))""", ""),
        ("    throw new Error(", "    return 'oznacit_spam'; // ("),
        ("  return call.tool;", "  return call.toolInput?.tool ?? call.tool;"),
    ],
    ids=[
        "other-source",
        "constant-list",
        "commented-out",
        "other-input",
        "model-claim",
        "overwritten",
        "steps-dropped",
        "unknown-name-accepted",
        "argument-accepted",
        "renamed-instead-of-error",
        "name-from-the-argument",
    ],
)
def test_code_node_not_taking_tools_from_the_steps_is_rejected(old: str, new: str) -> None:
    workflow = _v1()
    parameters = _node(workflow, "Code")["parameters"]
    assert parameters["jsCode"].count(old) == 1
    parameters["jsCode"] = parameters["jsCode"].replace(old, new)

    assert _errors(workflow) == [NOT_FROM_STEPS]


# --- the reply passes through the Code node, no node is skipped --------------------------

AGENT_TO_CODE = (
    "'AI Agent' -> 'Code' must be the only main connection out of the first and into the second"
)
CODE_TO_REPLY = (
    "'Code' -> 'Respond to Webhook' must be the only main connection out of the first"
    " and into the second"
)
EDIT_TO_AGENT = (
    "'Edit Fields' -> 'AI Agent' must be the only main connection out of the first"
    " and into the second"
)
TWO_EDIT_NODES = "expected exactly one Edit Fields node, found 2"


def _link(target: str) -> dict[str, Any]:
    return {"node": target, "type": "main", "index": 0}


def _connect(workflow: Workflow, source: str, *outputs: list[str]) -> None:
    """Replace the main connections of the source: one list of target names per output."""
    workflow["connections"][source] = {
        "main": [[_link(target) for target in targets] for targets in outputs]
    }


def _bypass_code(workflow: Workflow) -> None:
    _connect(workflow, "AI Agent", ["Respond to Webhook"])


def _second_way_from_agent(workflow: Workflow) -> None:
    _connect(workflow, "AI Agent", ["Code", "Respond to Webhook"])


def _error_output_to_reply(workflow: Workflow) -> None:
    _connect(workflow, "AI Agent", ["Code"], ["Respond to Webhook"])


def _node_between_agent_and_code(workflow: Workflow) -> None:
    _add_copy(workflow, "Edit Fields", "Between")
    _connect(workflow, "AI Agent", ["Between"])
    _connect(workflow, "Between", ["Code"])


def _second_way_into_code(workflow: Workflow) -> None:
    _connect(workflow, "Edit Fields", ["AI Agent", "Code"])


def _second_way_into_reply(workflow: Workflow) -> None:
    _connect(workflow, "Edit Fields", ["AI Agent", "Respond to Webhook"])


def _node_between_code_and_reply(workflow: Workflow) -> None:
    _add_copy(workflow, "Edit Fields", "Between")
    _connect(workflow, "Code", ["Between"])
    _connect(workflow, "Between", ["Respond to Webhook"])


def _reply_not_connected(workflow: Workflow) -> None:
    del workflow["connections"]["Code"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (_bypass_code, [AGENT_TO_CODE, CODE_TO_REPLY]),
        (_second_way_from_agent, [AGENT_TO_CODE, CODE_TO_REPLY]),
        (_error_output_to_reply, [AGENT_TO_CODE, CODE_TO_REPLY]),
        # the helper nodes are copies of Edit Fields, hence the second one is reported too
        (_node_between_agent_and_code, [TWO_EDIT_NODES, AGENT_TO_CODE]),
        (_second_way_into_code, [EDIT_TO_AGENT, AGENT_TO_CODE]),
        (_second_way_into_reply, [EDIT_TO_AGENT, CODE_TO_REPLY]),
        (_node_between_code_and_reply, [TWO_EDIT_NODES, CODE_TO_REPLY]),
        (_reply_not_connected, [CODE_TO_REPLY]),
    ],
    ids=[
        "code-bypassed",
        "agent-also-replies",
        "error-output-replies",
        "node-before-code",
        "second-input-of-code",
        "second-input-of-reply",
        "node-after-code",
        "reply-not-connected",
    ],
)
def test_reply_not_passing_only_through_the_code_node_is_rejected(
    change: Callable[[Workflow], None], expected: list[str]
) -> None:
    workflow = _v1()
    change(workflow)

    assert _errors(workflow) == expected


def test_second_reply_node_is_rejected() -> None:
    workflow = _v1()
    _add_copy(workflow, "Respond to Webhook", "Second Reply")

    assert _errors(workflow) == ["expected exactly one Respond to Webhook node, found 2"]


@pytest.mark.parametrize("name", [node["name"] for node in _v1()["nodes"]])
def test_disabled_node_is_rejected(name: str) -> None:
    workflow = _v1()
    _node(workflow, name)["disabled"] = True

    assert _errors(workflow) == [f"node '{name}': must not be disabled"]


def test_node_explicitly_enabled_is_accepted() -> None:
    workflow = _v1()
    _node(workflow, "Code")["disabled"] = False

    assert _errors(workflow) == []


# --- error handling: a failed run is not answered ---------------------------------------


CHAIN_NODES = ["Webhook", "Edit Fields", "AI Agent", "Code", WRITING_TOOL]


@pytest.mark.parametrize("name", CHAIN_NODES)
@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("onError", "continueRegularOutput"),
        ("onError", "continueErrorOutput"),
        ("continueOnFail", True),
        ("alwaysOutputData", True),
        ("retryOnFail", True),
        ("executeOnce", True),
    ],
    ids=[
        "continue-regular-output",
        "continue-error-output",
        "continue-on-fail",
        "always-output-data",
        "retry-on-fail",
        "execute-once",
    ],
)
def test_chain_node_that_hides_a_failed_run_is_rejected(
    name: str, setting: str, value: str | bool
) -> None:
    workflow = _v1()
    _node(workflow, name)[setting] = value

    assert _errors(workflow) == [f"node '{name}': setting {setting} must keep its default"]


@pytest.mark.parametrize("name", CHAIN_NODES)
def test_error_handling_set_explicitly_to_the_defaults_is_accepted(name: str) -> None:
    workflow = _v1()
    _node(workflow, name).update(
        onError="stopWorkflow", continueOnFail=False, alwaysOutputData=False, retryOnFail=False
    )

    assert _errors(workflow) == []


# --- the e-mail reaches the model: Webhook -> Edit Fields -> AI Agent --------------------

WEBHOOK_TO_EDIT = (
    "'Webhook' -> 'Edit Fields' must be the only main connection out of the first"
    " and into the second"
)
NO_EMAIL_TEXT = (
    "node 'Edit Fields': field 'zprava' of the agent prompt must be set once by an expression"
    " that holds the e-mail text ($json.body.text)"
)


def _set_field(workflow: Workflow, value: str, name: str = "zprava") -> None:
    assignment = _node(workflow, "Edit Fields")["parameters"]["assignments"]["assignments"][0]
    assignment.update(name=name, value=value)


def _webhook_skips_edit_fields(workflow: Workflow) -> None:
    _connect(workflow, "Webhook", ["AI Agent"])


def _edit_fields_not_connected(workflow: Workflow) -> None:
    del workflow["connections"]["Edit Fields"]


def _agent_has_second_input(workflow: Workflow) -> None:
    _connect(workflow, "Webhook", ["Edit Fields", "AI Agent"])


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (_webhook_skips_edit_fields, [WEBHOOK_TO_EDIT, EDIT_TO_AGENT]),
        (_edit_fields_not_connected, [EDIT_TO_AGENT]),
        (_agent_has_second_input, [WEBHOOK_TO_EDIT, EDIT_TO_AGENT]),
    ],
    ids=["webhook-skips-edit-fields", "edit-fields-not-connected", "second-input-of-agent"],
)
def test_input_not_passing_only_through_edit_fields_is_rejected(
    change: Callable[[Workflow], None], expected: list[str]
) -> None:
    workflow = _v1()
    change(workflow)

    assert _errors(workflow) == expected


@pytest.mark.parametrize("node_type", ["n8n-nodes-base.webhook", "n8n-nodes-base.set"])
def test_missing_webhook_or_edit_fields_node_is_rejected(node_type: str) -> None:
    workflow = _v1()
    workflow["nodes"] = [node for node in workflow["nodes"] if node["type"] != node_type]

    label = "Webhook" if node_type.endswith("webhook") else "Edit Fields"
    assert f"expected exactly one {label} node, found 0" in _errors(workflow)


def test_second_webhook_is_rejected() -> None:
    workflow = _v1()
    _add_copy(workflow, "Webhook", "Second Webhook")

    assert _errors(workflow) == ["expected exactly one Webhook node, found 2"]


@pytest.mark.parametrize(
    "value",
    [
        "=Od: {{ $json.body.odesilatel }}\nPredmet: {{ $json.body.predmet }}",  # text left out
        "Text: {{ $json.body.text }}",  # not an expression: the braces would be sent as they are
        "=Text: $json.body.text",  # no braces
        "=Text: {{ $json.body.subject }}",  # another field
        "=Text: nothing",
        "",
    ],
    ids=["text-left-out", "not-an-expression", "no-braces", "other-field", "constant", "empty"],
)
def test_prompt_without_the_email_text_is_rejected(value: str) -> None:
    workflow = _v1()
    _set_field(workflow, value)

    assert _errors(workflow) == [NO_EMAIL_TEXT]


@pytest.mark.parametrize("value", ["={{ $json.body.text }}", "=Text: {{$json.body.text}}"])
def test_prompt_with_the_email_text_in_another_form_is_accepted(value: str) -> None:
    workflow = _v1()
    _set_field(workflow, value)

    assert _errors(workflow) == []


def test_prompt_field_missing_in_edit_fields_is_rejected() -> None:
    workflow = _v1()
    _set_field(workflow, "=Text: {{ $json.body.text }}", name="jine_pole")

    assert _errors(workflow) == [NO_EMAIL_TEXT]


def test_agent_prompt_reading_a_field_edit_fields_does_not_set_is_rejected() -> None:
    workflow = _v1()
    _node(workflow, "AI Agent")["parameters"]["text"] = "={{ $json.chatInput }}"

    assert _errors(workflow) == [NO_EMAIL_TEXT.replace("'zprava'", "'chatInput'")]


def test_prompt_field_set_twice_is_rejected() -> None:
    workflow = _v1()
    assignments = _node(workflow, "Edit Fields")["parameters"]["assignments"]["assignments"]
    assignments.append(assignments[0] | {"id": "second", "value": "=nothing"})

    assert _errors(workflow) == [NO_EMAIL_TEXT]


@pytest.mark.parametrize("text", ["=Text", "={{ $json.zprava }} dalsi", ""])
def test_agent_prompt_that_is_not_one_field_is_rejected(text: str) -> None:
    workflow = _v1()
    _node(workflow, "AI Agent")["parameters"]["text"] = text

    assert _errors(workflow) == [
        "node 'AI Agent': the prompt must be exactly one field of 'Edit Fields'"
    ]


@pytest.mark.parametrize("prompt_type", ["auto", None])
def test_agent_prompt_not_defined_in_the_node_is_rejected(prompt_type: str | None) -> None:
    workflow = _v1()
    parameters = _node(workflow, "AI Agent")["parameters"]
    if prompt_type is None:
        del parameters["promptType"]
    else:
        parameters["promptType"] = prompt_type

    assert _errors(workflow) == [
        "node 'AI Agent': promptType must be 'define' (the prompt set in the node)"
    ]


def test_edit_fields_in_raw_mode_without_assignments_is_rejected() -> None:
    workflow = _v1()
    _node(workflow, "Edit Fields")["parameters"] = {"mode": "raw", "jsonOutput": "{}"}

    assert _errors(workflow) == [NO_EMAIL_TEXT, EXTRA_ON_EDIT_FIELDS]


# --- the Data Table tool and Edit Fields: nothing besides what is checked -----------------

EXTRA_ON_EDIT_FIELDS = "node 'Edit Fields': only assignments and empty options are allowed"


@pytest.mark.parametrize(
    "mode", ["autoMapInputData", "", None], ids=["automatic", "empty", "missing"]
)
def test_data_table_tool_not_mapping_the_checked_cells_is_rejected(mode: str | None) -> None:
    workflow = _v1()
    columns = _node(workflow, WRITING_TOOL)["parameters"]["columns"]
    del columns["mappingMode"]
    if mode is not None:
        columns["mappingMode"] = mode

    assert _errors(workflow) == [
        f"tool '{WRITING_TOOL}': columns mappingMode must be 'defineBelow'"
    ]


@pytest.mark.parametrize("version", [1, 1.2, 2, "1.1", None])
def test_data_table_tool_of_another_version_is_rejected(version: float | str | None) -> None:
    workflow = _v1()
    _node(workflow, WRITING_TOOL)["typeVersion"] = version

    assert _errors(workflow) == [f"tool '{WRITING_TOOL}': typeVersion must be 1.1"]


@pytest.mark.parametrize(
    "changes",
    [
        {"includeOtherFields": True},
        {"includeOtherFields": False},
        {"options": {"ignoreConversionErrors": True}},
        {"options": {"dotNotation": False}},
        {"duplicateItem": True},
    ],
    ids=["other-fields", "other-fields-named", "conversion-errors", "dot-notation", "duplicate"],
)
def test_edit_fields_with_anything_extra_is_rejected(changes: dict[str, Any]) -> None:
    workflow = _v1()
    _node(workflow, "Edit Fields")["parameters"].update(changes)

    assert _errors(workflow) == [EXTRA_ON_EDIT_FIELDS]


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"allowedOrigins": "*"},
        {"allowedOrigins": "http://evil.example.com"},
        {"allowedOrigins": f"{ALLOWED_ORIGIN},http://evil.example.com"},
        {"allowedOrigins": ALLOWED_ORIGIN, "rawBody": True},
        None,
    ],
    ids=["missing", "any", "foreign", "list-with-foreign", "other-option", "no-options"],
)
def test_webhook_open_to_another_origin_is_rejected(options: dict[str, Any] | None) -> None:
    workflow = _v1()
    parameters = _node(workflow, "Webhook")["parameters"]
    del parameters["options"]
    if options is not None:
        parameters["options"] = options

    errors = _errors(workflow)

    assert len(errors) == 1, errors
    assert errors[0].startswith("node 'Webhook': webhook options must be exactly ")


# --- reading the export -----------------------------------------------------------------


def test_single_workflow_without_a_list_is_read(tmp_path: Path) -> None:
    path = tmp_path / "workflow.json"
    path.write_text(json.dumps(_v1()), encoding="utf-8")

    assert load_workflow(path) == _v1()


@pytest.mark.parametrize("count", [0, 2])
def test_export_without_exactly_one_workflow_is_rejected(tmp_path: Path, count: int) -> None:
    path = tmp_path / "workflow.json"
    path.write_text(json.dumps([_v1()] * count), encoding="utf-8")

    with pytest.raises(ValueError, match="expected exactly one workflow"):
        load_workflow(path)
