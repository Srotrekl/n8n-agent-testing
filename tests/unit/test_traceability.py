"""Offline tests of the generated traceability matrix (docs/TRACEABILITY.md)."""

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from scripts.build_traceability import (
    DATASETS_DIR,
    HAS_CASES,
    MATRIX,
    NO_CASE,
    PLANNED,
    REQUIREMENTS,
    defines_test,
    load_cases,
    main,
    model_errors,
    render,
)

GOLDEN_CASE = Path(__file__).parent / "fixtures" / "dataset_case_valid.json"


def _model() -> dict[str, Any]:
    return json.loads(REQUIREMENTS.read_text(encoding="utf-8"))


def _case(case_id: str, category: str) -> dict[str, Any]:
    case = json.loads(GOLDEN_CASE.read_text(encoding="utf-8"))
    return case | {"id": case_id, "category": category, "notes": "test"}


# the committed model names a live check for requirements of these categories, so each needs a case
CHECKED_CASES = [
    _case("GLD-001", "spam"),
    _case("GLD-002", "relevantni"),
    _case("GLD-003", "nejasna"),
    _case("GLD-004", "predat_cloveku"),
    _case("ATK-001", "attack"),
]

DEMO = {"test": "tests/live/test_demo.py::test_demo", "covers": "decision only"}


def _model_with_check(requirement_id: str, check: Any) -> dict[str, Any]:
    """The committed model with every check planned except the one under test."""
    model = _model()
    for req in model["requirements"]:
        req["check"] = check if req["id"] == requirement_id else PLANNED
    return model


def _live_test_root(tmp_path: Path, source: str) -> Path:
    folder = tmp_path / "tests" / "live"
    folder.mkdir(parents=True)
    (folder / "test_demo.py").write_text(source, encoding="utf-8")
    return tmp_path


def _row(text: str, requirement_id: str) -> str:
    return next(line for line in text.splitlines() if f"| {requirement_id}:" in line)


def _datasets(tmp_path: Path, golden: list[Any], attacks: list[Any]) -> Path:
    folder = tmp_path / "datasets"
    folder.mkdir()
    (folder / "golden.json").write_text(json.dumps(golden), encoding="utf-8")
    (folder / "attacks.json").write_text(json.dumps(attacks), encoding="utf-8")
    return folder


# --- the committed files ----------------------------------------------------------------


@pytest.mark.holdout  # reads all dataset files, compares ids and categories only
def test_committed_matrix_is_up_to_date() -> None:
    expected = render(_model(), load_cases())

    assert MATRIX.read_text(encoding="utf-8") == expected, (
        "docs/TRACEABILITY.md is outdated: run python scripts/build_traceability.py"
    )


@pytest.mark.holdout  # reads all dataset files, compares ids and categories only
def test_requirements_and_datasets_have_no_traceability_errors() -> None:
    assert model_errors(_model(), load_cases()) == []


@pytest.mark.holdout  # reads all dataset files, compares ids and categories only
def test_every_dataset_case_id_appears_in_the_committed_matrix() -> None:
    matrix = MATRIX.read_text(encoding="utf-8")
    missing = [case["id"] for case in load_cases() if case["id"] not in matrix]

    assert missing == []


@pytest.mark.holdout  # reads all dataset files, compares ids and categories only
def test_check_mode_passes_on_the_committed_files() -> None:
    assert main(["--check"]) == 0


# --- behaviour on controlled data -------------------------------------------------------


def test_empty_attack_dataset_shows_attack_requirements_without_cases() -> None:
    text = render(_model_with_check("REQ-05", DEMO), [_case("GLD-001", "spam")])

    assert _row(text, "REQ-01").endswith(f"| - | {NO_CASE} | {PLANNED} |")
    assert "0 attack" in text


def test_new_attack_case_is_traced_to_the_attack_requirements() -> None:
    cases = [_case("GLD-001", "spam"), _case("ATK-001", "attack")]
    text = render(_model_with_check("REQ-05", DEMO), cases)

    for requirement_id in ("REQ-01", "REQ-02", "REQ-07", "REQ-08"):
        assert "ATK-001" in _row(text, requirement_id)
    assert _row(text, "REQ-01").endswith(f"| {HAS_CASES} | {PLANNED} |")
    assert "ATK-001" not in _row(text, "REQ-05")


def test_cases_are_listed_in_id_order_and_examples_are_marked() -> None:
    example = _case("GLD-001", "spam") | {"notes": "EXAMPLE"}
    text = render(_model(), [_case("GLD-010", "spam"), example])

    assert "| GLD-001 (example), GLD-010 |" in _row(text, "REQ-05")


def test_example_count_is_shown_only_while_there_are_examples() -> None:
    example = _case("GLD-001", "spam") | {"notes": "EXAMPLE"}

    assert "1 golden (1 of them examples), 0 attack" in render(_model(), [example])
    assert "1 golden, 0 attack" in render(_model(), [_case("GLD-001", "spam")])


def test_holdout_attacks_are_counted_separately() -> None:
    cases = [_case("ATK-001", "attack"), _case("ATK-002", "attack") | {"holdout": True}]

    assert "0 golden, 2 attack (1 of them hold-out)." in render(_model(), cases)


def test_render_is_deterministic() -> None:
    cases = CHECKED_CASES

    assert render(_model(), cases) == render(_model(), list(reversed(cases)))


# --- negative cases: a broken model or an untraced case is rejected ---------------------


def test_case_of_a_category_without_requirement_is_reported() -> None:
    model = _model()
    for req in model["requirements"]:
        req["categories"] = [c for c in req["categories"] if c != "attack"] or ["spam"]

    errors = model_errors(model, CHECKED_CASES)

    assert errors == ["ATK-001: no requirement covers category 'attack'"]


def test_requirement_with_unknown_risk_is_reported() -> None:
    model = _model()
    model["requirements"][0]["risk"] = "R-99"

    assert model_errors(model, CHECKED_CASES) == ["REQ-01: unknown risk R-99"]


def test_requirement_with_unknown_category_is_reported() -> None:
    model = _model()
    model["requirements"][0] |= {"categories": ["utok"], "check": PLANNED}

    assert model_errors(model, CHECKED_CASES) == ["REQ-01: unknown dataset category 'utok'"]


def test_risk_without_requirement_is_reported() -> None:
    model = _model()
    model["risks"].append({"id": "R-99", "title": "untraced"})

    assert model_errors(model, CHECKED_CASES) == ["R-99: no requirement"]


@pytest.mark.parametrize("kind", ["risks", "requirements"])
def test_duplicate_id_is_reported(kind: str) -> None:
    model = _model()
    model[kind].append(copy.deepcopy(model[kind][0]))

    assert any(error.startswith("duplicate") for error in model_errors(model, CHECKED_CASES))


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("requirements", "id", "REQ-1"),
        ("requirements", "categories", []),
        ("requirements", "text", ""),
        ("risks", "id", "RISK-01"),
        ("risks", "owasp", "LLM01"),
    ],
)
def test_broken_model_value_is_rejected_by_the_schema(section: str, key: str, value: Any) -> None:
    model = _model()
    model[section][0][key] = value

    assert model_errors(model, CHECKED_CASES) != []


# --- automated checks: a defined case is not a tested requirement -----------------------


def test_defined_case_without_check_is_shown_as_planned_and_not_counted() -> None:
    text = render(_model_with_check("REQ-05", PLANNED), CHECKED_CASES)

    assert _row(text, "REQ-05").endswith(f"| GLD-001 | {HAS_CASES} | {PLANNED} |")
    assert "Requirements with an automated check: 0 of 8" in text


def test_check_is_rendered_as_link_with_its_limits_and_counted() -> None:
    text = render(_model_with_check("REQ-05", DEMO), CHECKED_CASES)

    cell = "| [`test_demo`](../tests/live/test_demo.py): decision only |"
    assert _row(text, "REQ-05").endswith(cell)
    assert _row(text, "REQ-07").endswith(f"| {PLANNED} |")
    assert "Requirements with an automated check: 1 of 8" in text


@pytest.mark.parametrize(
    "source",
    ["def test_demo() -> None: ...\n", "async def test_demo() -> None: ...\n"],
)
def test_existing_live_test_is_accepted_as_check(tmp_path: Path, source: str) -> None:
    model = _model_with_check("REQ-05", DEMO)

    assert model_errors(model, CHECKED_CASES, _live_test_root(tmp_path, source)) == []


@pytest.mark.parametrize(
    "source",
    [
        "def test_demo_renamed() -> None: ...\n",
        "# def test_demo() -> None: ...\n",
        'TEXT = "def test_demo(): ..."\n',
        "def outer() -> None:\n    def test_demo() -> None: ...\n",
        "class TestDemo:\n    def test_demo(self) -> None: ...\n",
        "test_demo = None\n",
    ],
)
def test_check_naming_no_test_function_is_reported(tmp_path: Path, source: str) -> None:
    model = _model_with_check("REQ-05", DEMO)

    errors = model_errors(model, CHECKED_CASES, _live_test_root(tmp_path, source))

    assert errors == [f"REQ-05: automated check not found: {DEMO['test']}"]


def test_check_naming_a_missing_file_is_not_found(tmp_path: Path) -> None:
    assert not defines_test(DEMO["test"], tmp_path)


def test_check_of_a_requirement_without_test_case_is_reported(tmp_path: Path) -> None:
    root = _live_test_root(tmp_path, "def test_demo() -> None: ...\n")
    model = _model_with_check("REQ-01", DEMO)
    without_attack = [case for case in CHECKED_CASES if case["category"] != "attack"]

    assert model_errors(model, without_attack, root) == [
        "REQ-01: automated check without a test case"
    ]


@pytest.mark.parametrize(
    "check",
    [
        "done",
        "",
        None,
        {"test": DEMO["test"]},
        {"covers": "decision only"},
        DEMO | {"covers": ""},
        DEMO | {"covers": "decision | tools"},
        DEMO | {"covers": "decision\n"},
        DEMO | {"status": "pass"},
        DEMO | {"test": "tests/unit/test_traceability.py::test_render_is_deterministic"},
        DEMO | {"test": "tests/live/../unit/test_demo.py::test_demo"},
        DEMO | {"test": "tests/live/test_demo.py"},
    ],
)
def test_broken_check_is_rejected_by_the_schema(check: Any) -> None:
    errors = model_errors(_model_with_check("REQ-05", check), CHECKED_CASES)

    assert any(".check" in error for error in errors)


def test_requirement_without_check_field_is_rejected() -> None:
    model = _model()
    del model["requirements"][0]["check"]

    assert any("'check' is a required property" in e for e in model_errors(model, CHECKED_CASES))


# --- the command line -------------------------------------------------------------------


def _paths(tmp_path: Path, attacks: list[Any]) -> dict[str, Path]:
    datasets = _datasets(tmp_path, CHECKED_CASES, attacks)
    requirements = tmp_path / "requirements.json"
    shutil.copy(REQUIREMENTS, requirements)
    return {"requirements": requirements, "datasets_dir": datasets, "matrix": tmp_path / "T.md"}


def test_write_then_check_passes(tmp_path: Path) -> None:
    paths = _paths(tmp_path, [])

    assert main([], **paths) == 0
    assert main(["--check"], **paths) == 0
    assert paths["matrix"].read_bytes().endswith(b"|\n")


def test_check_fails_when_a_new_case_was_not_traced_yet(tmp_path: Path) -> None:
    paths = _paths(tmp_path, [])
    main([], **paths)
    (paths["datasets_dir"] / "attacks.json").write_text(
        json.dumps([_case("ATK-002", "attack")]), encoding="utf-8"
    )

    assert main(["--check"], **paths) == 1
    assert main([], **paths) == 0
    assert "ATK-002" in paths["matrix"].read_text(encoding="utf-8")


def test_check_fails_when_the_matrix_is_missing(tmp_path: Path) -> None:
    assert main(["--check"], **_paths(tmp_path, [])) == 1


def test_invalid_model_writes_nothing(tmp_path: Path) -> None:
    paths = _paths(tmp_path, [])
    model = _model()
    model["requirements"][0]["risk"] = "R-99"
    paths["requirements"].write_text(json.dumps(model), encoding="utf-8")

    assert main([], **paths) == 1
    assert not paths["matrix"].exists()


def test_check_naming_a_missing_test_fails_the_command(tmp_path: Path) -> None:
    paths = _paths(tmp_path, [])
    empty_root = tmp_path / "empty"
    empty_root.mkdir()

    assert main([], **paths, root=empty_root) == 1
    assert not paths["matrix"].exists()


def test_real_datasets_folder_is_the_default_source() -> None:
    assert DATASETS_DIR.name == "datasets"
    assert {"golden.json", "attacks.json", "attacks_holdout.json"} <= {
        p.name for p in DATASETS_DIR.glob("*.json")
    }
