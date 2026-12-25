# Modular JSON BT Architecture

Modular JSON now compiles directly into `BehaviorTree` trees. The runtime path is intentionally short:

```text
recipe JSON (apps/py4gw/widgets/campaigns/<campaign>/missions/<number>_<mission>/recipe.json, apps/py4gw/engine/bot_building/modular/recipes/)
  -> py4gw.engine.bot_building.modular.compile_recipe_steps_to_bt
  -> BTRecipeRunner facade
  -> py4gw.engine.bot_building.botting_tree.BottingTree planner/services
  -> py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees.BT
```

`BottingTree` is the runtime owner for planner ticking, blackboard state, HeroAI integration,
movement pause flags, services, and recovery. The modular runner must not tick compiled recipe
trees directly.

There is no `ModularBot`, `Phase`, action registry, `@modular_step`, or `modular_core` execution path.

## Public Surface

Supported callers should import from `py4gw.engine.bot_building.modular`:

- `compile_recipe_to_bt`
- `compile_recipe_steps_to_bt`
- `compile_recipe_step_to_bt`
- `compile_step_to_bt`
- `compile_file_to_bt`
- `load_recipe`
- `audit_recipe_vocabulary`
- `BTRecipeRunner`

The only supported JSON step types:

| `type` | Chooses with | Values | Main fields |
|---|---|---|---|
| `route` | `mode` | `move` (default), `kill`, `exit`, `nudge`, `target` | `points` as `[[x, y], ...]`; `exit` and `nudge` take one `point`; `target` takes a selector; `target_map_id` for `exit`; `tolerance`, `pause_on_combat` |
| `interact` | `action` | `target` (default), `dialog`, `auto_dialog`, `drop_bundle` | `target`: `npc` (default), `gadget` or `item`, plus a selector; `id` for `dialog`; `button` for `auto_dialog` |
| `map` | `action` | `travel` (default), `enter_challenge`, `wait_for_map_load` | `target_map_id`, `timeout_ms` |
| `party` | `action` | `load`, `flag_heroes`, `unflag_heroes`, `force_hero_state`, `resign`, `abandon_quest` | `load`: `max_heroes`, `hero_ids`, `henchman_ids`; `point`, `state` or `quest_id` for the others |
| `behavior` | `action` | `enemy_blacklist` | `enemy` (a name), `mode`: `add` (default) or `remove` |
| `inventory` | `action` | `use_consumables` (default), `broadcast_summoning_stone` | `mode`, `multibox` for `use_consumables` |
| `wait` | `action` | `wait` (default), `emote` | `ms`; `command` for `emote` |

A recipe is `{"name": "Borlis Pass", "steps": [...]}`. Both are required: the Missions bot lists it by its `name`.

A selector says who: `point`, `model_id`, `"nearest": true`, or a name from
`apps/py4gw/engine/bot_building/modular/domain/target_registry.py` such as `"gadget": "STORM_BEACON"`. In a `route` step with
`"mode": "target"`, `point` and `nearest` also need `"target": "npc"` or `"gadget"`, because the default is `enemy`.

Any step can also have `name`, `repeat`, `anchor` and `ms` (wait this long afterwards). Copy a working recipe to start:
`apps/py4gw/widgets/campaigns/prophecies/missions/05_borlis_pass/recipe.json`. The full field list is `json_bt_compiler.py`.

## Package Shape

```text
apps/py4gw/engine/bot_building/modular/
  json_bt_compiler.py       JSON validation and BT construction
  runner.py                 BottingTree-backed wrapper for compiled recipe groups
  paths.py                  Project/data/settings path helpers
  hero_setup_model.py       Account-scoped hero team setup data
  widget_runtime.py, ui_scope.py   What the recipe windows in apps/py4gw/widgets/system/developer/modular share
  domain/target_registry.py Named NPC/enemy/gadget definitions
```

## JSON Data

A mission's recipe lives in its folder in `apps/py4gw/widgets/campaigns/<campaign>/missions/`. Quests, farms, routes and dungeons
are in `apps/py4gw/engine/bot_building/modular/recipes/`. The Python tools remain under `dev/modular`. Recipes use the 7 smart node types only. Historical names such as `quest`, `move`, `dialog`, `auto_path`, `wait_map_load`, and `set_auto_behavior` are migration-only vocabulary and are rejected by the compiler.

## Validation

Use focused checks:

```powershell
python -m py_compile <changed python files>
python dev/modular/audit_json_bt_vocabulary.py --fail-on-issues
python dev/modular/test_json_bt_compiler_contract.py
python dev/modular/validate_modular_architecture.py
python dev/library_tests
```

`dev/modular/compile_json_bt_recipes.py` imports Py4GW runtime bindings and is only expected to pass inside a runtime environment where those bindings are available.
