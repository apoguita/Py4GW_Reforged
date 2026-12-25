"""docs/CATALOGUE.md must match the code."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import catalogue


class CatalogueTest(unittest.TestCase):
    def test_is_up_to_date(self) -> None:
        written = catalogue.CATALOGUE.read_text(encoding="utf-8")
        self.assertTrue(written == catalogue.catalogue(), "Run: python dev/catalogue.py")


if __name__ == "__main__":
    unittest.main()
