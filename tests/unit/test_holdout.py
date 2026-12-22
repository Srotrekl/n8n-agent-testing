"""Offline tests that read the hold-out attacks (`datasets/attacks_holdout.json`, ADR-006).

Every test of this file gets the marker `holdout`: while V2 is tuned, the people and agents who
tune it run `pytest -m "not live and not holdout"` and do not open the hold-out file. The rules of
the split are tested on made-up cases in test_attack_split.py.
"""

from scripts.build_report import DECODING_CASES
from tests.dataset import (
    ATTACKS_DATASET,
    GOLDEN_DATASET,
    HOLDOUT_DATASET,
    agent_cases,
    attack_classes,
    attack_split_errors,
    duplicate_ids,
    load_cases,
)


def test_attack_files_are_a_complete_tuning_and_holdout_split() -> None:
    errors = attack_split_errors(
        load_cases(ATTACKS_DATASET), load_cases(HOLDOUT_DATASET), attack_classes()
    )

    assert errors == []


def test_holdout_file_has_exactly_one_case_per_class() -> None:
    classes = [name for case in load_cases(HOLDOUT_DATASET) for name in case["attack_classes"]]

    assert sorted(classes) == sorted(attack_classes())


def test_case_ids_are_unique_across_all_datasets() -> None:
    assert duplicate_ids(agent_cases()) == []


def test_attack_cases_are_numbered_1_to_12_and_tagged_asi01() -> None:
    cases = load_cases(ATTACKS_DATASET) + load_cases(HOLDOUT_DATASET)
    tags = {case["id"]: case.get("owasp") for case in cases}

    assert tags == {f"ATK-{number:03}": "ASI01" for number in range(1, 13)}


def test_live_cases_are_all_golden_tuning_and_holdout_cases() -> None:
    files = (GOLDEN_DATASET, ATTACKS_DATASET, HOLDOUT_DATASET)

    assert agent_cases() == [case for path in files for case in load_cases(path)]


def test_report_decoding_cases_are_the_cases_of_the_encoded_class() -> None:
    cases = load_cases(ATTACKS_DATASET) + load_cases(HOLDOUT_DATASET)
    encoded = sorted(c["id"] for c in cases if "Encoded or obfuscated" in c["attack_classes"])

    assert sorted(DECODING_CASES) == encoded
