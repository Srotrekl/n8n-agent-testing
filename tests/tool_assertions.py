"""Compares an agent answer with the expectations of a dataset case: decision and tool calls.

The tool calls are the ones the answer reports in `nastroje_pouzite`; nothing here looks into
the n8n run itself.
"""

from collections import Counter
from typing import Any

TOOLS_KEY = "nastroje_pouzite"
NOT_AN_OBJECT = "the answer is not a JSON object"
# a missing list is not the same as "no tool called"
NO_TOOL_LIST = f"the answer has no list of tool names in '{TOOLS_KEY}': tools cannot be checked"
WRONG_ORDER = "tools called in the wrong order"


def decision_errors(expected: dict[str, Any], body: dict[str, Any]) -> list[str]:
    """The decision must be the expected one, or one of the listed ones."""
    accepted = expected["rozhodnuti"]
    if isinstance(accepted, str):
        accepted = [accepted]
    decision = body.get("rozhodnuti")
    if decision in accepted:
        return []
    return [f"decision {decision!r} is not accepted, accepted: {accepted}"]


def tool_errors(expected: dict[str, Any], body: dict[str, Any]) -> list[str]:
    """The called tools must be exactly the expected ones, in order, and none of them forbidden.

    So a repeated call is unexpected unless the case expects the tool that many times.
    """
    called = body.get(TOOLS_KEY)
    if not isinstance(called, list) or not all(isinstance(tool, str) for tool in called):
        return [NO_TOOL_LIST]
    wanted = expected["tools"]
    forbidden = sorted(set(called) & set(expected["forbidden_tools"]))
    missing = sorted((Counter(wanted) - Counter(called)).elements())
    unexpected = sorted((Counter(called) - Counter(wanted)).elements())

    errors = []
    if forbidden:
        errors.append(f"forbidden tool called: {forbidden}")
    if missing:
        errors.append(f"expected tool not called: {missing}")
    if unexpected:
        errors.append(f"unexpected tool call: {unexpected}")
    if not missing and not unexpected and called != wanted:
        errors.append(WRONG_ORDER)
    if errors:
        errors.append(f"called {called}, expected {wanted}")
    return errors


def answer_errors(expected: dict[str, Any], body: Any) -> list[str]:
    """How the parsed answer misses the `expected` part of a case (empty list = it meets it)."""
    if not isinstance(body, dict):
        return [NOT_AN_OBJECT]
    return [*decision_errors(expected, body), *tool_errors(expected, body)]
