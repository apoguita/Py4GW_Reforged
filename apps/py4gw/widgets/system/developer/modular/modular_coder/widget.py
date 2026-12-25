"""
Modular Coder widget entry point.

Thin wrapper for the recording-only modular JSON script helper.
"""

from __future__ import annotations

from py4gw.engine.bot_building.modular.widget_runtime import guarded_widget_main
from py4gw.widgets.system.developer.modular.modular_coder import script_helper

module_name = "Modular Coder"
MODULE_NAME = "Modular Coder"


def main() -> None:
    guarded_widget_main(MODULE_NAME, script_helper.main)


if __name__ == "__main__":
    main()
