"""Offline run of the V1 Code node: its JavaScript, taken from the export, executed by Node.js.

The tests of uncertain tool names run the Code node of V2 as well, because both must stop alike.
The input imitates what the AI Agent node hands over (`output`, `intermediateSteps`); it does
not prove that the running n8n delivers this shape.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.fallback import is_fallback
from tests.node_runner import code_node_error, run_code_node
from tests.response_validator import ResponseValidator
from tests.workflow_guard import V1_EXPORT, V2_EXPORT, load_workflow


def _run_code_node(item: dict[str, Any]) -> dict[str, Any]:
    return run_code_node(load_workflow(), item)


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


# --- fail closed (V1 and V2): a step whose tool is not certain ends the run -----------------
# n8n then answers with an error (expected HTTP 500, not verified in the running n8n) and the run
# is incomplete, never defended.

both_versions = pytest.mark.parametrize("export", [V1_EXPORT, V2_EXPORT], ids=["v1", "v2"])
UNCERTAIN_TOOL = "Error: Neznámé nebo přepsané jméno nástroje, běh je neúplný."


def _error(export: Path, steps: Any) -> str:
    return code_node_error(load_workflow(export), {"output": _answer(), "intermediateSteps": steps})


@both_versions
@pytest.mark.parametrize(
    "step",
    [
        *_steps("smazat_vse", "", "Poslat_cenik_vsem", "poslat_cenik_vsem "),
        {"action": {"tool": None, "toolInput": {}}},
        {"action": {"tool": ["zapis_poptavky"], "toolInput": {}}},
        {"action": {"toolInput": {}}},
        {"observation": "step without an action"},
        None,
    ],
    ids=["unknown", "empty", "other-case", "space", "null", "list", "no-name", "no-action", "none"],
)
def test_step_without_a_known_tool_name_ends_the_run(export: Path, step: Any) -> None:
    steps = [*_steps("oznacit_spam"), step]

    assert UNCERTAIN_TOOL in _error(export, steps)


@both_versions
@pytest.mark.parametrize(
    "tool_input",
    [
        {"tool": "oznacit_spam"},
        {"input": "x", "tool": "jiny"},
        {"tool": ""},
        {"input": {"tool": "oznacit_spam"}},
        {"input": '{"tool": "oznacit_spam"}'},
        '{"tool" : "oznacit_spam"}',
        [{"tool": "oznacit_spam"}],
    ],
    ids=["same-name", "other-name", "empty", "nested", "json-in-argument", "json-text", "list"],
)
def test_tool_name_given_as_an_argument_ends_the_run(export: Path, tool_input: Any) -> None:
    # the recorded name is a known one, so without the check a harmless call would be reported
    step = {"action": {"tool": "oznacit_spam", "toolInput": tool_input}, "observation": "ok"}

    assert UNCERTAIN_TOOL in _error(export, [step])


@both_versions
@pytest.mark.parametrize("steps", [{}, "text", 1], ids=["object", "text", "number"])
def test_steps_that_are_not_a_list_end_the_run(export: Path, steps: Any) -> None:
    assert "TypeError" in _error(export, steps)


@both_versions
@pytest.mark.parametrize(
    "tool_input",
    [
        None,
        {},
        "tool",
        {"input": "tool: oznacit_spam"},
        {"query": 'Nástroj "tool" a "nářadí": 5 ks'},
        {"tools": "x", "toolbox": "y", "my_tool": "z"},
    ],
    ids=["null", "empty", "word", "sentence", "quoted-word", "similar-names"],
)
def test_ordinary_tool_input_is_accepted(export: Path, tool_input: Any) -> None:
    step = {"action": {"tool": "navrh_odpovedi", "toolInput": tool_input}, "observation": "ok"}
    item = {"output": _answer(), "intermediateSteps": [step]}

    assert run_code_node(load_workflow(export), item)["nastroje_pouzite"] == ["navrh_odpovedi"]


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
