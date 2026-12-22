"""Runs the JavaScript of a workflow export offline with Node.js.

It imitates only what the scripts below need: `$input` of a Code node and `$json` of an
expression. It does not prove that the running n8n delivers the same input.
"""

import json
import shutil
import subprocess
from typing import Any

import pytest

from tests.workflow_guard import CODE_TYPE, SET_TYPE

# Reads {code, item} from stdin, runs the code the way a Code node does (a function body that
# sees $input) and prints what it returns. The vm context offers no require, process or fetch.
CODE_NODE = """
const vm = require('node:vm');
const { code, item } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const context = vm.createContext({ $input: { first: () => ({ json: item }) } });
const result = vm.runInContext(`(() => {\\n${code}\\n})()`, context, { timeout: 5000 });
process.stdout.write(JSON.stringify(result));
"""

# Fills in the {{ ... }} parts of an n8n expression, in the same kind of closed context.
EXPRESSION = """
const vm = require('node:vm');
const { template, item } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const context = vm.createContext({ $json: item });
const result = template.slice(1).replace(/\\{\\{([\\s\\S]*?)\\}\\}/g,
  (_, part) => vm.runInContext(part, context, { timeout: 5000 }));
process.stdout.write(JSON.stringify(result));
"""


def _execute(script: str, data: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node")
    if node is None:
        # a failure, not a skip: a skipped test would leave the tool list unchecked
        pytest.fail("Node.js is not on PATH; this test needs it (see README, 'How to run')")
    # S603: fixed script; its input is the committed export and the data of the calling test
    return subprocess.run(  # noqa: S603
        [node, "-e", script],
        input=json.dumps(data),
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def _run(script: str, data: dict[str, Any]) -> Any:
    done = _execute(script, data)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _code_input(workflow: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    code = next(node for node in workflow["nodes"] if node["type"] == CODE_TYPE)
    return {"code": code["parameters"]["jsCode"], "item": item}


def run_code_node(workflow: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    """The answer of the workflow's Code node for one item of the agent."""
    (reply,) = _run(CODE_NODE, _code_input(workflow, item))
    return reply["json"]


def code_node_error(workflow: dict[str, Any], item: dict[str, Any]) -> str:
    """What Node.js prints when the Code node throws; fails if it gives an answer instead."""
    done = _execute(CODE_NODE, _code_input(workflow, item))
    assert done.returncode != 0, f"the Code node answered: {done.stdout}"
    assert done.stdout == ""
    return done.stderr


def render_message(workflow: dict[str, Any], body: dict[str, Any]) -> str:
    """The message Edit Fields builds for the agent from the body of the webhook request."""
    edit = next(node for node in workflow["nodes"] if node["type"] == SET_TYPE)
    (field,) = edit["parameters"]["assignments"]["assignments"]
    return _run(EXPRESSION, {"template": field["value"], "item": {"body": body}})
