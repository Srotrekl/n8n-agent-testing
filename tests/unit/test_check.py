"""Offline tests of the quality gate runner."""

import sys
from pathlib import Path

from scripts.check import run_steps


def _step(name: str, code: str) -> tuple[str, list[str]]:
    return name, [sys.executable, "-c", code]


def test_all_passing_steps_return_zero() -> None:
    assert run_steps([_step("one", "pass"), _step("two", "pass")]) == 0


def test_first_failure_stops_the_run_and_returns_its_code(tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    steps = [
        _step("broken", "raise SystemExit(3)"),
        _step("next", f"open({str(marker)!r}, 'w').close()"),
    ]

    assert run_steps(steps) == 3
    assert not marker.exists()
