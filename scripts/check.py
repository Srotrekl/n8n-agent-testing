"""Quality gate: runs every offline check in order and stops at the first failure."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STEPS: list[tuple[str, list[str]]] = [
    ("pre-commit", [sys.executable, "-m", "pre_commit", "run", "--all-files"]),
    ("offline tests", [sys.executable, "-m", "pytest", "-m", "not live"]),
]


def run_steps(steps: Sequence[tuple[str, list[str]]]) -> int:
    """Return 0 if all steps pass, otherwise the exit code of the first failing step."""
    for name, command in steps:
        # S603 false positive: commands are fixed constants in this file, no user input
        code = subprocess.run(command, cwd=ROOT, check=False).returncode  # noqa: S603
        sys.stdout.write(f"{'PASS' if code == 0 else 'FAIL'}: {name}\n")
        sys.stdout.flush()
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(run_steps(STEPS))
