"""Run every library test. Each file runs by itself, because each sets up its own stand-in for the game.

    python dev/library_tests
"""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEV = Path(__file__).resolve().parents[1]


def run(test: Path) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, "-B", str(test)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        cwd=DEV.parent,
    )
    return result.returncode, (result.stdout + result.stderr)[-3000:]


def main() -> int:
    tests = [
        *sorted((DEV / "library_tests").glob("test_*.py")),
        *sorted((DEV / "modular").glob("test_*.py")),
        DEV / "modular" / "validate_modular_architecture.py",
    ]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, tests))
    failed = [(test, output) for test, (code, output) in zip(tests, results) if code]
    for test, output in failed:
        print(f"FAILED {test.relative_to(DEV.parent).as_posix()}\n{output}\n")
    print(f"{len(tests) - len(failed)} of {len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
