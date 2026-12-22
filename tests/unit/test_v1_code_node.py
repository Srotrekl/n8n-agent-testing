"""Offline run of the V1 Code node: its JavaScript, taken from the export, executed by Node.js.

The input imitates what the AI Agent node hands over (`output`, `intermediateSteps`); it does
not prove that the running n8n delivers this shape.
"""

import json
from typing import Any

import pytest

from tests.fallback import is_fallback
from tests.node_runner import run_code_node
from tests.response_validator import ResponseValidator
from tests.workflow_guard import load_workflow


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
