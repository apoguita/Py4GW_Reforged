# Gadget interactions

Status: current
Scope: `BTAgents.MoveAndInteractWithGadget` and its HeroAI hold
Authority: owning library implementation and offline tests; no injected-game validation yet

## Purpose and owner

`BTAgents.MoveAndInteractWithGadget` (`apps/py4gw/engine/bot_building/steps/behaviour_trees/agents.py`)
finds a gadget such as a lever, lock or chest, walks to it and interacts with it,
optionally followed by the other accounts in the same map instance. The caller
supplies the gadget data and checks the resulting world state.

```python
from py4gw.engine.bot_building.steps.behaviour_trees.agents import BTAgents
from py4gw.engine.game.native.internals.types import Vec2f

interaction = BTAgents.MoveAndInteractWithGadget(
    gadget_id=known_gadget_id,
    pos=Vec2f(*captured_object_xy),
    search_distance=captured_search_radius,
)
```

`gadget_id` is the gadget identity, not a runtime agent id. `pos` anchors the
search; it does not prove the selected object is the right one.

## HeroAI hold

With the default `suspend_hero_ai=True`, the node switches local HeroAI off when
it arrives at the gadget and back on after the local interaction, so HeroAI
cannot pull the character away mid-interaction.

The hold is a lease owned by Messaging (`AcquireHeroAIHold` with an owner and
`lease_ms`). The node renews it every tick and releases it when it finishes,
fails, times out, raises or is `reset()`. If the node stops being ticked
without cleaning up (script toggled off, crash), Messaging restores HeroAI by
itself once the lease runs out (3 s). A failed release is retried the same way.

The hold shares Messaging's single HeroAI snapshot with the other holds, such as
the bot operator pause and follower commands, so HeroAI returns only when the
last of them is released. Messaging switches off Following, Avoidance, Looting,
Targeting and Combat; per-skill toggles are left unchanged.

## Multiple accounts

Set `multi_account=True` to have each other account in the same map instance
interact after the local account, one at a time. Each follower handles its own
HeroAI through the `InteractWithTarget` command.

## Dispatch is not world-state proof

`SUCCESS` means the interactions were sent and the settle time passed. It does
not prove a door opened, a lock was used or a chest dropped loot. Check that in
the caller's next step.

## Evidence and limits

`dev/library_tests/test_gadget_interaction.py` runs the
real node and the real Messaging hold functions against faked game and shared
memory: completion, reset, exception, lease expiry, renewal, release retry and
sharing with other holds. This is offline evidence only; live behaviour in the
client has not been verified.
