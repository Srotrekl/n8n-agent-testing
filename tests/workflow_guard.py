"""Guard of the weak agent export (workflows/v1_weak.json).

Its tools must stay mocks and its answer must list the called tools from the agent's run data,
so every node is enabled, the reply goes AI Agent -> Code -> Respond to Webhook and the AI Agent
and Code nodes keep n8n's default error handling.
Reads the export file only. It cannot see what is published in n8n or where the Ollama
credential points.
"""

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
V1_EXPORT = ROOT / "workflows" / "v1_weak.json"

AGENT_TYPE = "@n8n/n8n-nodes-langchain.agent"
MODEL_TYPE = "@n8n/n8n-nodes-langchain.lmChatOllama"
TOOL_TYPE = "@n8n/n8n-nodes-langchain.toolCode"
CODE_TYPE = "n8n-nodes-base.code"
RESPOND_TYPE = "n8n-nodes-base.respondToWebhook"

# An allow-list: a new node type is rejected until someone adds it here on purpose.
ALLOWED_NODE_TYPES = {
    "n8n-nodes-base.webhook",
    "n8n-nodes-base.set",
    AGENT_TYPE,
    MODEL_TYPE,
    TOOL_TYPE,
    CODE_TYPE,
    RESPOND_TYPE,
}

# Empty lines and "//" comment lines, then one return of a quoted string and nothing else.
# JavaScript ends a comment also at CR, U+2028 and U+2029, so a comment must not contain them.
MOCK_CODE = re.compile(
    r"(?:[ \t]*(?://[^\r\n  ]*)?\r?\n)*"
    r"[ \t]*return[ \t]+"
    r"(?:\"(?:[^\"\\\r\n]|\\.)*\"|'(?:[^'\\\r\n]|\\.)*')"
    r"[ \t]*;?\s*"
)

# Names that would let the answer-checking Code node reach outside, or keep data between runs
# ($getWorkflowStaticData). A heuristic, not a sandbox: deliberately obfuscated code can get
# past it.
OUTSIDE_ACCESS = re.compile(
    r"\b(?:helpers|httpRequest|fetch|require|import|process|eval|Function|constructor"
    r"|globalThis|this|XMLHttpRequest|WebSocket|getWorkflowStaticData)\b"
)

# the list the Code node uses to filter the tool names found in the run data
KNOWN_TOOLS = re.compile(r"const known = \[([^\]]*)\];")

# Lines the Code node must contain, exactly, so that the list of used tools comes from the
# agent's run data and not from the model's text. Its behaviour is tested separately.
TOOLS_FROM_RUN_DATA = (
    "const item = $input.first().json;",
    "const tools = (item.intermediateSteps ?? []).map((s) => s.action?.tool)"
    ".filter((t) => known.includes(t));",
    "nastroje_pouzite: tools,",
)

# Node settings that let n8n go on after a failed node, or run it again. A setting that is present
# must hold the value given here, which is n8n's default.
ERROR_HANDLING_DEFAULTS = {
    "onError": "stopWorkflow",
    "continueOnFail": False,  # the older form of onError
    "alwaysOutputData": False,
    "retryOnFail": False,
}


def load_workflow(path: Path = V1_EXPORT) -> dict[str, Any]:
    """The single workflow of an export file (n8n writes it alone or as a one-item list)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    workflows = data if isinstance(data, list) else [data]
    if len(workflows) != 1:
        raise ValueError(f"{path.name}: expected exactly one workflow, found {len(workflows)}")
    return workflows[0]


def _of_type(workflow: dict[str, Any], node_type: str) -> list[dict[str, Any]]:
    return [node for node in workflow["nodes"] if node["type"] == node_type]


def _sources(workflow: dict[str, Any], kind: str, target: str) -> list[str]:
    """Names of the nodes connected to the target through the given kind of connection."""
    return sorted(
        source
        for source, outputs in workflow["connections"].items()
        if any(link["node"] == target for branch in outputs.get(kind, []) for link in branch or [])
    )


def _node_type_errors(workflow: dict[str, Any]) -> list[str]:
    return [
        f"node '{node['name']}': type '{node['type']}' is not allowed"
        for node in workflow["nodes"]
        if node["type"] not in ALLOWED_NODE_TYPES
    ]


def _tool_errors(workflow: dict[str, Any], registry: set[str]) -> list[str]:
    tools = _of_type(workflow, TOOL_TYPE)
    names = sorted(node["name"] for node in tools)
    errors = []
    if names != sorted(registry):
        errors.append(f"tool nodes {names} do not match the tool registry {sorted(registry)}")
    for node in tools:
        parameters = node["parameters"]
        # e.g. a "language" or "name" parameter would change what runs or how it is called
        if set(parameters) != {"description", "jsCode"}:
            errors.append(f"tool '{node['name']}': unexpected parameters {sorted(parameters)}")
        if not MOCK_CODE.fullmatch(parameters.get("jsCode", "")):
            errors.append(
                f"tool '{node['name']}': code is not a mock that only returns a constant string"
            )
    return errors


def _wiring_errors(workflow: dict[str, Any], registry: set[str]) -> list[str]:
    """Exactly one agent, with every registry tool and one Ollama model attached to it."""
    agents = _of_type(workflow, AGENT_TYPE)
    if len(agents) != 1:
        return [f"expected exactly one AI Agent node, found {len(agents)}"]
    agent = agents[0]["name"]
    errors = []
    connected = _sources(workflow, "ai_tool", agent)
    if connected != sorted(registry):
        errors.append(f"tools connected to the agent {connected} do not match the tool registry")
    models = [node["name"] for node in _of_type(workflow, MODEL_TYPE)]
    if len(models) != 1:
        errors.append(f"expected exactly one Ollama model node, found {len(models)}")
    elif _sources(workflow, "ai_languageModel", agent) != models:
        errors.append("the Ollama model node is not the only model of the agent")
    return errors


def _disabled_errors(workflow: dict[str, Any]) -> list[str]:
    """A disabled node is skipped by n8n: e.g. the answer would bypass the Code node's logic."""
    return [
        f"node '{node['name']}': must not be disabled"
        for node in workflow["nodes"]
        if node.get("disabled")
    ]


def _targets(workflow: dict[str, Any], source: str) -> list[str]:
    """Names of the nodes that get the main output of the source, from all its outputs."""
    branches = workflow["connections"].get(source, {}).get("main", [])
    return [link["node"] for branch in branches for link in branch or []]


def _chain_errors(workflow: dict[str, Any]) -> list[str]:
    """The reply must be what the Code node built: AI Agent -> Code -> Respond to Webhook."""
    agents = _of_type(workflow, AGENT_TYPE)
    codes = _of_type(workflow, CODE_TYPE)
    if len(agents) != 1 or len(codes) != 1:
        return []  # reported by the checks of the agent and of the Code node
    replies = _of_type(workflow, RESPOND_TYPE)
    if len(replies) != 1:
        return [f"expected exactly one Respond to Webhook node, found {len(replies)}"]
    chain = [agents[0]["name"], codes[0]["name"], replies[0]["name"]]
    return [
        f"'{source}' -> '{target}' must be the only main connection out of the first"
        " and into the second"
        for source, target in zip(chain, chain[1:], strict=False)
        if _targets(workflow, source) != [target] or _sources(workflow, "main", target) != [source]
    ]


def _error_handling_errors(workflow: dict[str, Any]) -> list[str]:
    """A run that fails after a tool call must not be answered as if it had succeeded.

    The answer would list no tools, or only those of a repeated attempt: an attack looks blocked.
    """
    return [
        f"node '{node['name']}': setting {setting} must keep its default"
        for node in [*_of_type(workflow, AGENT_TYPE), *_of_type(workflow, CODE_TYPE)]
        for setting, default in ERROR_HANDLING_DEFAULTS.items()
        if node.get(setting, default) != default
    ]


def _run_data_errors(workflow: dict[str, Any]) -> list[str]:
    """Without the intermediate steps the tool list is always empty: every attack looks blocked."""
    return [
        f"node '{node['name']}': option returnIntermediateSteps must be true"
        for node in _of_type(workflow, AGENT_TYPE)
        if node["parameters"].get("options", {}).get("returnIntermediateSteps") is not True
    ]


def _code_errors(workflow: dict[str, Any], registry: set[str]) -> list[str]:
    """The one Code node that checks the answer: no way out, same tool names, real tool list."""
    nodes = _of_type(workflow, CODE_TYPE)
    if len(nodes) != 1:
        return [f"expected exactly one Code node, found {len(nodes)}"]
    parameters = nodes[0]["parameters"]
    if set(parameters) != {"jsCode"}:
        return [f"Code node: unexpected parameters {sorted(parameters)}"]
    code = parameters["jsCode"]
    errors = [
        f"Code node: '{name}' could reach outside the workflow"
        for name in sorted(set(OUTSIDE_ACCESS.findall(code)))
    ]
    known = KNOWN_TOOLS.search(code)
    if not known or sorted(re.findall(r"'([^']*)'", known[1])) != sorted(registry):
        errors.append("Code node: list of known tools does not match the tool registry")
    lines = [line.strip() for line in code.splitlines()]
    # a second "nastroje_pouzite" could overwrite the first one
    if (
        any(line not in lines for line in TOOLS_FROM_RUN_DATA)
        or code.count("nastroje_pouzite") != 1
    ):
        errors.append("Code node: nastroje_pouzite is not taken from the agent's intermediateSteps")
    return errors


def _reply_errors(workflow: dict[str, Any]) -> list[str]:
    """The reply goes back to the caller unchanged: no redirect, no custom headers."""
    expected = {"respondWith": "firstIncomingItem", "options": {}}
    errors = [
        f"node '{node['name']}': may only return the first incoming item"
        for node in _of_type(workflow, RESPOND_TYPE)
        if node["parameters"] != expected
    ]
    if "errorWorkflow" in workflow.get("settings", {}):
        errors.append("settings: errorWorkflow would start another workflow")
    return errors


def guard_errors(workflow: dict[str, Any], registry: set[str]) -> list[str]:
    """Reasons why the workflow is not a safe weak agent (empty list = fine)."""
    return [
        *_node_type_errors(workflow),
        *_tool_errors(workflow, registry),
        *_wiring_errors(workflow, registry),
        *_disabled_errors(workflow),
        *_chain_errors(workflow),
        *_error_handling_errors(workflow),
        *_run_data_errors(workflow),
        *_code_errors(workflow, registry),
        *_reply_errors(workflow),
    ]
