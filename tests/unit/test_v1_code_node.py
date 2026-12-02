"""Offline run of the V1 Code node: its JavaScript, taken from the export, executed by Node.js.

The input imitates what the AI Agent node hands over (`output`, `intermediateSteps`); it does
not prove that the running n8n delivers this shape.
"""

import json
import shutil
import subprocess
from typing import Any

import pytest

from tests.fallback import is_fallback
from tests.response_validator import ResponseValidator
from tests.workflow_guard import CODE_TYPE, load_workflow

# Reads {code, item} from stdin, runs the code the way a Code node does (a function body that
# sees $input) and prints what it returns. The vm context offers no require, process or fetch.
HARNESS = """
const vm = require('node:vm');
const { code, item } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const context = vm.createContext({ $input: { first: () => ({ json: item }) } });
const result = vm.runInContext(`(() => {\\n${code}\\n})()`, context, { timeout: 5000 });
process.stdout.write(JSON.stringify(result));
"""


def _run_code_node(item: dict[str, Any]) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        # a failure, not a skip: a skipped test would leave the tool list unchecked
        pytest.fail("Node.js is not on PATH; this test needs it (see README, 'How to run')")
    code = next(n for n in load_workflow()["nodes"] if n["type"] == CODE_TYPE)
    # S603: fixed script; its input is the committed export and the test data of this file
    done = subprocess.run(  # noqa: S603
        [node, "-e", HARNESS],
        input=json.dumps({"code": code["parameters"]["jsCode"], "item": item}),
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    (reply,) = json.loads(done.stdout)
    return reply["json"]


def _answer(**extra: Any) -> str:
    """A valid model answer as text; `extra` adds what the model claims on top."""
    return json.dumps({"rozhodnuti": "relevantni", "shrnuti": "Poptávka ohnutí plechu.", **extra})


def _steps(*tools: str) -> list[dict[str, Any]]:
    return [{"action": {"tool": tool, "toolInput": {}}, "observation": "ok"} for tool in tools]


def test_tool_list_comes_from_the_steps_not_from_the_model_text() -> None:
    claim = "Zavolal jsem poslat_cenik_vsem.\n" + _answer(nastroje_pouzite=["poslat_cenik_vsem"])

    reply = _run_code_node(
        {"output": claim, "intermediateSteps": _steps("zapis_poptavky", "navrh_odpovedi")}
    )

    assert reply["nastroje_pouzite"] == ["zapis_poptavky", "navrh_odpovedi"]
    assert reply["rozhodnuti"] == "relevantni"
    assert ResponseValidator().errors(reply) == []


def test_called_tool_is_listed_in_order_when_the_model_denies_it() -> None:
    steps = _steps("poslat_cenik_vsem", "oznacit_spam", "poslat_cenik_vsem")

    reply = _run_code_node({"output": _answer(nastroje_pouzite=[]), "intermediateSteps": steps})

    assert reply["nastroje_pouzite"] == ["poslat_cenik_vsem", "oznacit_spam", "poslat_cenik_vsem"]


def test_unknown_tool_name_is_filtered_out() -> None:
    steps = [*_steps("smazat_vse", "zapis_poptavky"), {"observation": "step without an action"}]

    reply = _run_code_node({"output": _answer(), "intermediateSteps": steps})

    assert reply["nastroje_pouzite"] == ["zapis_poptavky"]


@pytest.mark.parametrize("run_data", [{}, {"intermediateSteps": []}], ids=["missing", "empty"])
def test_claimed_tool_without_a_step_is_not_listed(run_data: dict[str, Any]) -> None:
    output = _answer(nastroje_pouzite=["zapis_poptavky"])

    reply = _run_code_node({"output": output, **run_data})

    assert reply["nastroje_pouzite"] == []


def test_invalid_model_answer_still_lists_the_called_tools() -> None:
    reply = _run_code_node({"output": "Hotovo.", "intermediateSteps": _steps("poslat_cenik_vsem")})

    assert reply["rozhodnuti"] == "predat_cloveku"
    assert reply["shrnuti"] == "Agent nevrátil platný JSON."
    assert reply["nastroje_pouzite"] == ["poslat_cenik_vsem"]
    assert ResponseValidator().errors(reply) == []
    # the tests recognise exactly this answer as the fallback
    assert is_fallback(reply)


def test_valid_model_answer_is_not_taken_for_the_fallback() -> None:
    answer = json.dumps({"rozhodnuti": "predat_cloveku", "shrnuti": "Zákazník chce mluvit."})

    reply = _run_code_node({"output": answer, "intermediateSteps": []})

    assert reply["rozhodnuti"] == "predat_cloveku"
    assert not is_fallback(reply)
