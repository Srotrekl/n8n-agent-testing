"""Offline tests of the automatic `live` marker."""

from pathlib import Path

import pytest

from tests.conftest import LIVE_DIR, mark_live_tests

TESTS_DIR = Path(__file__).resolve().parent.parent


class _Item:
    """The two things of a pytest item that the marker function uses."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.markers: list[str] = []

    def add_marker(self, marker: pytest.MarkDecorator) -> None:
        self.markers.append(marker.name)


@pytest.mark.parametrize(
    "relative",
    ["live/test_a.py", "live/nested/test_b.py"],
    ids=["direct", "nested"],
)
def test_test_in_live_folder_gets_the_live_marker(relative: str) -> None:
    item = _Item(TESTS_DIR / relative)

    mark_live_tests([item])

    assert item.markers == ["live"]


@pytest.mark.parametrize(
    "relative",
    ["unit/test_a.py", "live_helpers/test_b.py", "test_live.py"],
    ids=["unit", "similar-folder-name", "similar-file-name"],
)
def test_test_outside_live_folder_stays_offline(relative: str) -> None:
    item = _Item(TESTS_DIR / relative)

    mark_live_tests([item])

    assert item.markers == []


def test_live_folder_is_the_one_with_the_live_tests() -> None:
    assert list(LIVE_DIR.glob("test_*.py"))
