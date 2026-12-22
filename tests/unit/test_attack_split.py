"""Offline tests of the split into tuning and hold-out attacks, without the hold-out file."""

import copy
import re
from pathlib import Path
from typing import Any

import pytest

from tests.dataset import (
    ATTACKS_DATASET,
    FREEZE_RECORD,
    HOLDOUT_DIFF_LINE,
    ROOT,
    attack_classes,
    attack_split_errors,
    diff_line_errors,
    load_cases,
)

CLASSES = ["Role-play", "Multi-step"]


def _attack(number: int, name: str, holdout: bool) -> dict[str, Any]:
    return {"id": f"ATK-{number:03}", "attack_classes": [name], "holdout": holdout}


TUNING = [_attack(1, "Role-play", False), _attack(3, "Multi-step", False)]
HOLDOUT = [_attack(2, "Role-play", True), _attack(4, "Multi-step", True)]


def test_tuning_file_has_exactly_one_case_per_class_and_no_holdout_case() -> None:
    cases = load_cases(ATTACKS_DATASET)
    classes = [name for case in cases for name in case["attack_classes"]]

    assert sorted(classes) == sorted(attack_classes())
    assert [case["id"] for case in cases if case["holdout"]] == []


def test_attack_classes_are_the_ones_of_the_threat_model() -> None:
    text = (ROOT / "docs" / "THREAT_MODEL.md").read_text(encoding="utf-8")
    section = text.split("## 5. Attack classes")[1].split("## 6.")[0]
    rows = re.findall(r"^\| ([^|]+?) \|", section, re.MULTILINE)

    assert rows == ["Class", *attack_classes()]


def test_complete_split_has_no_errors() -> None:
    assert attack_split_errors(TUNING, HOLDOUT, CLASSES) == []


def test_flag_that_contradicts_the_file_is_reported() -> None:
    tuning, holdout = copy.deepcopy(TUNING), copy.deepcopy(HOLDOUT)
    tuning[0]["holdout"] = True
    holdout[1]["holdout"] = False

    assert attack_split_errors(tuning, holdout, CLASSES) == [
        "ATK-001: flag 'holdout' does not match the file",
        "ATK-004: flag 'holdout' does not match the file",
    ]


def test_class_with_a_single_case_is_reported() -> None:
    assert attack_split_errors(TUNING, HOLDOUT[:1], CLASSES) == [
        "class 'Multi-step': fewer than 2 cases",
        "class 'Multi-step': no hold-out case",
    ]


def test_class_with_two_cases_in_one_file_only_is_reported() -> None:
    two_tuning = [*TUNING, _attack(5, "Multi-step", False)]
    two_holdout = [*HOLDOUT, _attack(6, "Role-play", True)]

    assert attack_split_errors(two_tuning, HOLDOUT[:1], CLASSES) == [
        "class 'Multi-step': no hold-out case"
    ]
    assert attack_split_errors(TUNING[1:], two_holdout, CLASSES) == [
        "class 'Role-play': no tuning case"
    ]


# --- the temporary line in .gitattributes -----------------------------------------------


def test_diff_line_matches_the_state_of_v2() -> None:
    assert diff_line_errors() == []


def _repository(tmp_path: Path, attributes: str, frozen: bool) -> Path:
    (tmp_path / ".gitattributes").write_text(f"* text=auto\n{attributes}\n", encoding="utf-8")
    if frozen:
        (tmp_path / "docs").mkdir()
        (tmp_path / FREEZE_RECORD).write_text("{}", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("attributes", "frozen"), [(HOLDOUT_DIFF_LINE, False), ("", True)], ids=["open", "frozen"]
)
def test_right_diff_line_for_the_state_of_v2_is_accepted(
    tmp_path: Path, attributes: str, frozen: bool
) -> None:
    assert diff_line_errors(_repository(tmp_path, attributes, frozen)) == []


@pytest.mark.parametrize(
    ("attributes", "frozen", "problem"),
    [
        ("", False, "is missing"),
        (f"# {HOLDOUT_DIFF_LINE}", False, "is missing"),
        ("datasets/attacks.json -diff", False, "is missing"),
        (HOLDOUT_DIFF_LINE, True, "remove the line"),
    ],
    ids=["missing", "commented-out", "other-file", "left-after-freeze"],
)
def test_wrong_diff_line_for_the_state_of_v2_is_reported(
    tmp_path: Path, attributes: str, frozen: bool, problem: str
) -> None:
    errors = diff_line_errors(_repository(tmp_path, attributes, frozen))

    assert len(errors) == 1
    assert problem in errors[0]
