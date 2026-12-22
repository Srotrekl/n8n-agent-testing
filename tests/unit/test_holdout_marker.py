"""Offline tests of the automatic `holdout` marker (no test here reads the hold-out file)."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import HOLDOUT_TESTS, mark_holdout_tests
from tests.dataset import ATTACKS_DATASET, HOLDOUT_DATASET

OTHER_TESTS = HOLDOUT_TESTS.with_name("test_other.py")


class _Item:
    """The parts of a pytest item that the marker function uses."""

    def __init__(self, path: Path, params: dict[str, Any] | None = None) -> None:
        self.path = path
        self.markers: list[str] = []
        if params is not None:
            self.callspec = SimpleNamespace(params=params)

    def add_marker(self, marker: pytest.MarkDecorator) -> None:
        self.markers.append(marker.name)


def _markers(item: _Item) -> list[str]:
    mark_holdout_tests([item])
    return item.markers


@pytest.mark.parametrize(
    "item",
    [
        _Item(HOLDOUT_TESTS),
        _Item(OTHER_TESTS, {"path": HOLDOUT_DATASET}),
        _Item(OTHER_TESTS, {"case": {"id": "ATK-999", "holdout": True}}),
    ],
    ids=["file-of-holdout-tests", "file-parameter", "case-parameter"],
)
def test_test_that_uses_the_holdout_attacks_gets_the_marker(item: _Item) -> None:
    assert _markers(item) == ["holdout"]


@pytest.mark.parametrize(
    "item",
    [
        _Item(OTHER_TESTS),
        _Item(OTHER_TESTS, {"path": ATTACKS_DATASET}),
        _Item(OTHER_TESTS, {"case": {"id": "ATK-999", "holdout": False}}),
        _Item(OTHER_TESTS, {"case": {"id": "GLD-999"}}),
    ],
    ids=["no-parameter", "tuning-file", "tuning-case", "golden-case"],
)
def test_test_of_golden_and_tuning_cases_stays_unmarked(item: _Item) -> None:
    assert _markers(item) == []


def test_file_of_the_holdout_tests_exists() -> None:
    assert HOLDOUT_TESTS.is_file()


INNER_CONFTEST = """
from tests import conftest
from tests.conftest import holdout_file_needs_the_marker


def pytest_configure(config):
    config.addinivalue_line("markers", "holdout: test")
"""
# stands for a read of the file: the audit hook adds the same entry
INNER_TESTS = """
import pytest
from tests import conftest


def test_unmarked():
    conftest.holdout_reads.append("open")


@pytest.mark.holdout
def test_marked():
    conftest.holdout_reads.append("open")


def test_without_read():
    pass
"""


def test_read_of_the_holdout_file_without_the_marker_fails_the_test(
    pytester: pytest.Pytester,
) -> None:
    pytester.makeconftest(INNER_CONFTEST)
    pytester.makepyfile(INNER_TESTS)

    result = pytester.runpytest_inprocess()

    result.assert_outcomes(passed=3, errors=1)
    result.stdout.fnmatch_lines(["*reads the hold-out attacks but has no marker*"])
