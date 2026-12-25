# Modular Action Smoke Tests

Runtime runner:

```powershell
python dev\modular\run_modular_action_smoke_tests.py
```

List all cases:

```powershell
python dev\modular\run_modular_action_smoke_tests.py --list
```

Run one case:

```powershell
python dev\modular\run_modular_action_smoke_tests.py --case wait.wait
```

Useful targeted runs:

```powershell
python dev\modular\run_modular_action_smoke_tests.py --case interact.npc
python dev\modular\run_modular_action_smoke_tests.py --case interact.gadget
python dev\modular\run_modular_action_smoke_tests.py --case interact.item
python dev\modular\run_modular_action_smoke_tests.py --case interact.dialog --dialog-id 0x86
python dev\modular\run_modular_action_smoke_tests.py --case interact.auto_dialog --dialog-button 1
python dev\modular\run_modular_action_smoke_tests.py --case interact.drop_bundle
```

Guarded cases are skipped by default:

```powershell
python dev\modular\run_modular_action_smoke_tests.py --include-combat
python dev\modular\run_modular_action_smoke_tests.py --include-party
python dev\modular\run_modular_action_smoke_tests.py --include-consumables
python dev\modular\run_modular_action_smoke_tests.py --include-risky
```

Detection is based on the compiled BehaviorTree returning `SUCCESS` or `FAILURE`.
Some actions only confirm that the BT action dispatched successfully; game-side
effects such as chat emotes, inventory use, resign, and abandon quest are not
independently verified.
