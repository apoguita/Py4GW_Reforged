"""Open the locked chests a `BottingTree` bot passes on its route."""

from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.model_enums import GadgetModelID

# Chests without a name in GadgetModelID. The log names the models that were in range, so add new ones from there.
UNNAMED_CHESTS = {44}
CHESTS = {gadget.value for gadget in GadgetModelID if gadget.name.startswith("CHEST_")} | UNNAMED_CHESTS


def chest_detour(bot_name: str, opened: set[int], radius: int = 4500) -> BehaviorTree:
    """Go to the nearest chest within `radius` and interact with it; without one, carry on.

    Put it between the legs of a route. Each chest is tried once: its agent id goes into `opened`, which the bot
    clears when it enters a new instance. The lockpick question is answered by the "auto open locked chest"
    option of the System Settings.
    """
    chest = 0

    def find_chest() -> BehaviorTree.NodeState:
        try:
            return look_for_chest()
        except Exception as error:  # A chest is a bonus: failing to read one must not stop the route.
            ConsoleLog(bot_name, f"Could not look for chests: {error}", Console.MessageType.Warning)
            return BehaviorTree.NodeState.FAILURE

    def look_for_chest() -> BehaviorTree.NodeState:
        nonlocal chest
        position = Player.GetXY()
        gadgets = AgentArray.Filter.ByDistance(AgentArray.GetGadgetArray(), position, radius)
        gadgets = AgentArray.Sort.ByDistance(gadgets, position)
        chests = [int(gadget) for gadget in gadgets if int(Agent.GetGadgetID(gadget)) in CHESTS]
        chest = next((gadget for gadget in chests if gadget not in opened), 0)
        if chest:
            return BehaviorTree.NodeState.SUCCESS
        models = sorted({int(Agent.GetGadgetID(gadget)) for gadget in gadgets})
        ConsoleLog(
            bot_name,
            f"No new chest within {radius}. Gadget models seen: {models or 'none'}; chests already opened: {len(chests)}",
            Console.MessageType.Info,
        )
        return BehaviorTree.NodeState.FAILURE

    def go_to_chest(_node: BehaviorTree.Node) -> BehaviorTree:
        return BT.MoveAndInteractWithGadget(Agent.GetXY(chest), log=True)

    def remember_chest() -> BehaviorTree.NodeState:
        # Not reached when the way there fails, so the next detour tries that chest again.
        opened.add(chest)
        return BehaviorTree.NodeState.SUCCESS

    return BT.Selector(
        name="Chest Watchdog",
        children=[
            BT.Sequence(
                name="Detour To Locked Chest",
                children=[
                    BehaviorTree(BehaviorTree.ActionNode(name="Locked Chest Nearby?", action_fn=find_chest)),
                    BT.Subtree("Open Locked Chest", go_to_chest),
                    BehaviorTree(BehaviorTree.ActionNode(name="Remember Chest", action_fn=remember_chest)),
                ],
            ),
            BT.LogMessage("Chest Watchdog: no chest in range - continuing.", module_name=bot_name),
        ],
    )
