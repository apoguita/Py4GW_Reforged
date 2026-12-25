"""Runs a mission written as a JSON recipe."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.modular import CompiledRecipeStep
from py4gw.engine.bot_building.modular import compile_recipe_step_to_bt
from py4gw.engine.bot_building.modular import compile_recipe_steps_to_bt
from py4gw.engine.bot_building.modular import load_recipe


def build_tree(bot_name: str, title: str, path: Path) -> BottingTree:
    """A bot that plays the recipe, set up as ``BTRecipeRunner`` does; that one has no window."""
    compiled = compile_recipe_steps_to_bt(load_recipe(path), recipe_name=title)
    tree = BottingTree(bot_name, pause_on_combat=False, isolation_enabled=False)
    tree.SetNamedPlannerSteps(
        [(f"{number:03d} {step.metadata.title}", _builder(step)) for number, step in enumerate(compiled, start=1)],
        name=title,
    )
    return tree


def _builder(step: CompiledRecipeStep) -> Callable[[], BehaviorTree]:
    """Compiled again each time, so a restart gets fresh nodes and the current hero choice."""
    return lambda: compile_recipe_step_to_bt(dict(step.source_step), step.context)
