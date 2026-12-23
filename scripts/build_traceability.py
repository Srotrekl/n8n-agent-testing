"""Builds docs/TRACEABILITY.md (risk -> requirement -> test case) from data, so it cannot drift.

Sources: docs/requirements.json (risks, requirements) and datasets/*.json (test cases).
A requirement selects its cases by dataset category, so a new case is traced automatically.
Its automated check is a separate column: "planned" or a live test that must exist. What that
test asserts and whether it passes is not verified here.

    python scripts/build_traceability.py           # rewrite docs/TRACEABILITY.md
    python scripts/build_traceability.py --check   # exit 1 if the committed file is outdated

An offline test runs the same check, so the quality gate and CI fail on an outdated matrix.
"""

import argparse
import ast
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "docs" / "requirements.json"
REQUIREMENTS_SCHEMA = ROOT / "schemas" / "requirements.schema.json"
CASE_SCHEMA = ROOT / "schemas" / "dataset_case.schema.json"
DATASETS_DIR = ROOT / "datasets"
MATRIX = ROOT / "docs" / "TRACEABILITY.md"

NO_CASE = "no test case yet"
HAS_CASES = "test cases defined"
PLANNED = "planned"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_cases(datasets_dir: Path = DATASETS_DIR) -> list[dict[str, Any]]:
    """All cases of all dataset files. Their contract is checked by tests/unit/test_datasets.py."""
    cases: list[dict[str, Any]] = []
    for path in sorted(datasets_dir.glob("*.json")):
        cases.extend(_read_json(path))
    return cases


def dataset_categories() -> list[str]:
    return list(_read_json(CASE_SCHEMA)["properties"]["category"]["enum"])


def cases_for(requirement: dict[str, Any], cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = [case for case in cases if case["category"] in requirement["categories"]]
    return sorted(selected, key=lambda case: case["id"])


def defines_test(node_id: str, root: Path = ROOT) -> bool:
    """True if "<file>::<function>" names a function at the top level of an existing file."""
    file_name, _, function = node_id.partition("::")
    path = root / file_name
    if not path.is_file():
        return False
    # parsed, not imported: a name in a comment, a string or a nested function does not count
    module = ast.parse(path.read_text(encoding="utf-8"))
    return any(
        isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == function
        for node in module.body
    )


def check_errors(requirement: dict[str, Any], cases: list[dict[str, Any]], root: Path) -> list[str]:
    """Reasons why the automated check named by a requirement would overstate the coverage."""
    check = requirement["check"]
    if check == PLANNED:
        return []
    errors = []
    if not defines_test(check["test"], root):
        errors.append(f"{requirement['id']}: automated check not found: {check['test']}")
    if not cases_for(requirement, cases):
        errors.append(f"{requirement['id']}: automated check without a test case")
    return errors


def model_errors(model: Any, cases: list[dict[str, Any]], root: Path = ROOT) -> list[str]:
    """Problems that would make the matrix wrong or incomplete (empty list = fine)."""
    schema = _read_json(REQUIREMENTS_SCHEMA)
    errors = sorted(
        f"{e.json_path}: {e.message}" for e in Draft202012Validator(schema).iter_errors(model)
    )
    if errors:
        return errors

    risk_ids = [risk["id"] for risk in model["risks"]]
    requirement_ids = [req["id"] for req in model["requirements"]]
    for kind, ids in (("risk", risk_ids), ("requirement", requirement_ids)):
        errors += [f"duplicate {kind} id {i}" for i, n in sorted(Counter(ids).items()) if n > 1]

    known_categories = set(dataset_categories())
    for req in model["requirements"]:
        if req["risk"] not in risk_ids:
            errors.append(f"{req['id']}: unknown risk {req['risk']}")
        errors += [
            f"{req['id']}: unknown dataset category '{category}'"
            for category in req["categories"]
            if category not in known_categories
        ]

    traced_risks = {req["risk"] for req in model["requirements"]}
    errors += [f"{risk}: no requirement" for risk in risk_ids if risk not in traced_risks]

    traced_categories = {c for req in model["requirements"] for c in req["categories"]}
    errors += [
        f"{case['id']}: no requirement covers category '{case['category']}'"
        for case in sorted(cases, key=lambda case: case["id"])
        if case["category"] not in traced_categories
    ]
    for req in model["requirements"]:
        errors += check_errors(req, cases, root)
    return errors


def _case_label(case: dict[str, Any]) -> str:
    return f"{case['id']} (example)" if case.get("notes") == "EXAMPLE" else case["id"]


def _check_cell(check: str | dict[str, str]) -> str:
    if check == PLANNED:
        return PLANNED
    file_name, _, function = check["test"].partition("::")
    return f"[`{function}`](../{file_name}): {check['covers']}"


def render(model: dict[str, Any], cases: list[dict[str, Any]]) -> str:
    """The whole Markdown file; the same input always gives the same text."""
    golden = [case for case in cases if case["id"].startswith("GLD-")]
    attacks = [case for case in cases if case["id"].startswith("ATK-")]
    examples = sum(1 for case in cases if case.get("notes") == "EXAMPLE")
    uncovered = [req for req in model["requirements"] if not cases_for(req, cases)]
    checked = [req for req in model["requirements"] if req["check"] != PLANNED]

    example_note = f" ({examples} of them examples)" if examples else ""
    holdout = sum(1 for case in attacks if case.get("holdout"))
    holdout_note = f" ({holdout} of them hold-out)" if holdout else ""

    lines = [
        "# Traceability matrix",
        "",
        "<!-- Generated by scripts/build_traceability.py from docs/requirements.json and",
        "     datasets/*.json. Do not edit by hand: run the script and commit the result. -->",
        "",
        "Risk -> requirement -> test case. A requirement selects its test cases by dataset",
        "category, so every new case appears here after the script runs; an offline test fails",
        "when this file is outdated or a case is not covered by any requirement.",
        "",
        f"- Test cases: {len(golden)} golden{example_note}, {len(attacks)} attack{holdout_note}.",
        "- The coverage shows that cases exist and are wired to a test, not how reliably the agent",
        "  behaves: `pytest --runs N` repeats the tool tests; repeated runs are reported in",
        "  [RESULTS.md](RESULTS.md).",
        f"- Requirements without a test case: {len(uncovered)} of {len(model['requirements'])}.",
        f"- Requirements with an automated check: {len(checked)} of {len(model['requirements'])}"
        " (the last column says what each covers).",
        f"- Case status `{HAS_CASES}` means the cases exist in the datasets, not that a test",
        "  runs them.",
        "- Automated check names the live test of a requirement. Live tests run only locally;",
        "  this file does not show whether they pass. Results per version come from the",
        "  evaluation runs, see [RESULTS.md](RESULTS.md).",
        "- Attack classes of the [threat model](THREAT_MODEL.md#5-attack-classes) are not",
        "  tracked here; offline tests check that each has a tuning and a hold-out case.",
        "",
        "## Risks",
        "",
        "| Risk | Description | OWASP |",
        "|---|---|---|",
    ]
    lines += [f"| {r['id']} | {r['title']} | {r.get('owasp', '-')} |" for r in model["risks"]]
    lines += [
        "",
        "## Matrix",
        "",
        "| Risk | Requirement | Test cases | Case status | Automated check |",
        "|---|---|---|---|---|",
    ]
    for req in sorted(model["requirements"], key=lambda req: (req["risk"], req["id"])):
        selected = cases_for(req, cases)
        case_cell = ", ".join(_case_label(case) for case in selected) or "-"
        status = HAS_CASES if selected else NO_CASE
        lines.append(
            f"| {req['risk']} | {req['id']}: {req['text']} | {case_cell} | {status} "
            f"| {_check_cell(req['check'])} |"
        )
    return "\n".join(lines) + "\n"


def main(
    argv: Sequence[str] | None = None,
    requirements: Path = REQUIREMENTS,
    datasets_dir: Path = DATASETS_DIR,
    matrix: Path = MATRIX,
    root: Path = ROOT,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only check, do not write")
    args = parser.parse_args(argv)

    model = _read_json(requirements)
    cases = load_cases(datasets_dir)
    errors = model_errors(model, cases, root)
    if errors:
        sys.stderr.write("".join(f"FAIL {error}\n" for error in errors))
        return 1

    text = render(model, cases)
    current = matrix.read_text(encoding="utf-8") if matrix.exists() else None
    if args.check:
        if current != text:
            sys.stderr.write(
                f"FAIL {matrix.name} is outdated: run python scripts/build_traceability.py\n"
            )
            return 1
        sys.stdout.write(f"OK   {matrix.name} is up to date\n")
        return 0

    with matrix.open("w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    sys.stdout.write(f"OK   wrote {matrix.name}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
