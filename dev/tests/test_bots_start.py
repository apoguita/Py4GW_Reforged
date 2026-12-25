"""Every widget must import, and every bot must be able to build its steps. Nothing here proves a bot works in game.

    python -m unittest discover -s dev/tests
"""

from __future__ import annotations

import ctypes
import json
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROCESSES = 3
NEEDS_REAL_IMGUI = {  # These use the screen or ImGui enums at import, which the stand-ins cannot answer.
    "apps/py4gw/widgets/interface/client/layout_manager/widget.py",
    "apps/py4gw/widgets/interface/map/map_overlay/widget.py",
    "apps/py4gw/widgets/system/style_manager/widget.py",
}


def _check(files: list[str]) -> dict[str, list[str]]:
    command = [sys.executable, "-B", str(ROOT / "dev/tests/fake_game.py"), *files]
    run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if run.returncode:
        return {"fake_game.py": [run.stderr[-3000:]]}
    return json.loads(run.stdout)


class BotsStart(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32" and ctypes.sizeof(ctypes.c_void_p) == 4, "needs 32-bit Windows Python, like the game")
    def test_every_widget(self) -> None:
        folders = [path.parent for path in (ROOT / "apps/py4gw/widgets").rglob("widget.json")]
        files = {(folder / "widget.py").relative_to(ROOT).as_posix() for folder in folders}
        files = sorted(file for file in files - NEEDS_REAL_IMGUI if "/_" not in file)
        with ThreadPoolExecutor(PROCESSES) as pool:
            results = list(pool.map(_check, [files[part::PROCESSES] for part in range(PROCESSES)]))
        problems = [f"{file}: {text}" for result in results for file, texts in result.items() for text in texts]
        self.assertEqual(sum(map(len, results)), len(files), problems)
        self.assertFalse(problems, "\n\n" + "\n\n".join(problems))


if __name__ == "__main__":
    unittest.main()
