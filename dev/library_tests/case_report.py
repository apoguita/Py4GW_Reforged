"""Prints one line per case for the tests that run as plain scripts, and the exit code at the end."""

from __future__ import annotations

import sys
from typing import Any
from typing import NoReturn

_failed: list[str] = []


def check(label: str, expected: Any, observed: Any) -> None:
    ok = expected == observed
    print("[%s] %s" % ("PASS" if ok else "FAIL", label))
    if not ok:
        _failed.append(label)
        print("      expected: %r" % (expected,))
        print("      observed: %r" % (observed,))


def finish() -> NoReturn:
    print("=" * 68)
    print("%d case(s) failed" % len(_failed))
    sys.exit(1 if _failed else 0)
