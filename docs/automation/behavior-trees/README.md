# Behavior-Tree Documentation Map

This folder contains behavior-tree authoring, runtime, and metadata-discovery
guidance. It is separate from gameplay-specific bot records and from the
agent-workflow research documents.

## Authority and status

- `bottingtree-and-bt-routines-guide.md` describes the current relationship
  between `BehaviorTree`, `RoutinesBT`, `BottingTree`, and the ready-made step wrappers.
- `behavior-tree-metadata-preparation-guide.md` records the metadata contract
  prepared for discovery/configurator tooling without redesigning runtime
  execution.
- `bot-factory-session-design.md` records the bot-authoring/configurator
  session that builds on the behavior-tree runtime and metadata work; it is a
  design/session record, not a replacement runtime implementation.
- `gwau3-to-bottingtree-conversion-guide.md` records lessons from porting GwAu3
  (AutoIt) mission scripts to BottingTree widgets; current, with each finding
  labelled source, observed, or fix unverified.
- Current source under `apps/py4gw/` outranks
  examples or historical parity references in the guides.
- The `C:\Users\Apo\Py4GW_python_files` paths in the BottingTree guide are
  legacy parity references, not current source paths.

## Related implementation

- `apps/py4gw/engine/basics/BehaviorTree.py` — core node/state/runtime
  semantics.
- `apps/py4gw/engine/bot_building/steps/behaviour_trees/BehaviourTrees.py` — reusable routine trees.
- `apps/py4gw/engine/bot_building/botting_tree/BottingTree.py` and `apps/py4gw/engine/bot_building/botting_tree/` —
  orchestration and script-facing control.
- `apps/py4gw/engine/bot_building/botting_tree/steps/wrappers.py` — ready-made steps that scripts import as `BT`.

## Review order

1. Read the runtime guide for ownership and lifecycle.
2. Read the metadata guide for discovery conventions.
3. Inspect the owning source and current script call sites.
4. Verify behavior with focused tree/runtime checks before changing semantics.
