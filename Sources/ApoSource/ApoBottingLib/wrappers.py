from dataclasses import dataclass
import math
import time

from Py4GWCoreLib.routines_src.behaviourtrees_src.movement import BTMovement
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence as SequenceABC
from typing import Any, cast
import PySystem
from .helpers import _capture_current_target
from .helpers import _coerce_vanquish_step
from .helpers import _final_point
from .helpers import _movement_with_runtime_pause
from .helpers import _pause_heroai_for_action
from .helpers import _POST_MOVEMENT_SETTLE_MS
from .helpers import _send_multibox_auto_dialog
from .helpers import _send_multibox_get_blessing_with_target
from .helpers import _send_multibox_dialog_to_target
from .helpers import _send_multibox_manual_dialog
from .helpers import _send_multibox_take_dialog_with_target
from .helpers import _wait_special
from .helpers import _wait_until_player_stops_moving
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Py4GWCoreLib.routines_src.BehaviourTrees import BT as RoutinesBT
from Py4GWCoreLib.routines_src.behaviourtrees_src.player import BT
from Py4GWCoreLib.routines_src.behaviourtrees_src.local_avoidance import CircularObstacle

ObstacleSource = Callable[[], SequenceABC[CircularObstacle]]

def Node(tree_or_node) -> BehaviorTree.Node:
    return BehaviorTree.Node._coerce_node(tree_or_node)

from Py4GWCoreLib.native_src.internals.types import PointPath
from Py4GWCoreLib.native_src.internals.types import PointOrPath
from Py4GWCoreLib.enums import PlayerStatus
from Py4GWCoreLib.enums import Range
from Py4GWCoreLib.enums_src.Multiboxing_enums import SharedCommandType
from Py4GWCoreLib.enums_src.IO_enums import Key
from Py4GWCoreLib.enums_src.UI_enums import ControlAction
#region nodes

def Sequence(name: str, 
             map_id_or_name: int | str = 0,
             map_prep: BehaviorTree | BehaviorTree.Node | None = None,
             children: SequenceABC[BehaviorTree | BehaviorTree.Node] | None = None,
             random_travel: bool = False,
             region_pool: str = "eu",
             hard_mode: bool | None = None,
             ) -> BehaviorTree:
    """
    Build a sequence wrapper with an optional leading map-travel step.

    Parameters
    ----------
    name
        Name assigned to the underlying `BehaviorTree.SequenceNode`.
    map_id_or_name
        Optional outpost destination to prepend before `children`.
        Pass `0` or `""` to skip travel.
        Pass an `int` to travel by map id.
        Pass a `str` to travel by map name.
    map_prep
        Optional node or tree to run immediately after the optional travel step
        and before `children`.
    children
        Child nodes run after the optional travel step.
        If omitted, a single `SucceederNode` is used so the wrapper still
        produces a valid sequence.
    random_travel
        When `True`, use random-district travel for the prepended travel step.
    region_pool
        Region pool forwarded to random travel.
    hard_mode
        Optional party difficulty applied after the prepended travel step.
        Pass `True` for hard mode, `False` for normal mode, or `None` to skip.

    Returns
    -------
    BehaviorTree
        A sequence tree containing the optional travel node first, then
        `map_prep` when provided, followed by the provided `children`.
    """
    resolved_children = list(children) if children is not None else [Succeeder()]

    travel_child = [Travel(target_map_id=map_id_or_name if isinstance(map_id_or_name, int) else 0,
                           target_map_name=map_id_or_name if isinstance(map_id_or_name, str) else "",
                           random_travel=random_travel,
                           region_pool=region_pool,
                           hard_mode=hard_mode,
                          )] if map_id_or_name else []

    prep_child = [BehaviorTree(Node(map_prep))] if map_prep is not None else []

    resolved_children = travel_child + prep_child + resolved_children
    
    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name=name,
            children=resolved_children,
        )
    )
    

def Repeater(
    name: str,
    repeat_count: int = 1,
    children: SequenceABC[BehaviorTree | BehaviorTree.Node] | None = None,
) -> BehaviorTree:
    """
    Build a repeater wrapper that always repeats a sequence of children.

    Parameters
    ----------
    name
        Base name assigned to the repeater and its inner sequence.
    repeat_count
        Number of times to repeat the child sequence.
    children
        Child nodes run in order for each repetition. If omitted, a single
        `Succeeder` is used so the wrapper still produces a valid repeater.
    """
    sequence = Sequence(
        name=f'{name}Cycle',
        children=children,
    )
    return BehaviorTree(
        BehaviorTree.RepeaterNode(
            name=name,
            repeat_count=repeat_count,
            child=Node(sequence),
        )
    )

def Subtree(name: str, subtree_fn: Callable[[BehaviorTree.Node], BehaviorTree]) -> BehaviorTree:
    """
    Build a subtree wrapper that resolves its child at runtime.

    Parameters
    ----------
    name
        Name assigned to the subtree node.
    subtree_fn
        Function that takes the subtree node as an argument and returns the
        child tree or node to run.

    Returns
    -------
    BehaviorTree
        A subtree that runs the tree or node returned by `subtree_fn`.
    """
    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name=name,
            subtree_fn=subtree_fn,
        )
    )


def Succeeder(name: str = "Succeeder") -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SucceederNode(name=name)
    )
    
def Failer(name: str = "Failer") -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.FailerNode(name=name)
    )


def ActivateWidget(widget_name: str, name: str | None = None) -> BehaviorTree:
    return BottingTree.ActivateWidgetTree(widget_name, name=name)


def DeactivateWidget(widget_name: str, name: str | None = None) -> BehaviorTree:
    return BottingTree.DeactivateWidgetTree(widget_name, name=name)


def SetWidgetActive(widget_name: str, enabled: bool, name: str | None = None) -> BehaviorTree:
    return BottingTree.GetWidgetSetEnabledTree(widget_name, enabled, name=name)


def EnableAutoInventoryHandler(name: str | None = None) -> BehaviorTree:
    return BottingTree.EnableAutoInventoryHandlerTree() if name is None else BottingTree.GetAutoInventoryHandlerSetEnabledTree(True, name=name)


def DisableAutoInventoryHandler(name: str | None = None) -> BehaviorTree:
    return BottingTree.DisableAutoInventoryHandlerTree() if name is None else BottingTree.GetAutoInventoryHandlerSetEnabledTree(False, name=name)


def SetAutoInventoryHandlerActive(enabled: bool, name: str | None = None) -> BehaviorTree:
    return BottingTree.GetAutoInventoryHandlerSetEnabledTree(enabled, name=name)

def GetNodeByProfession(
    WarriorNode: BehaviorTree | BehaviorTree.Node | None = None,
    RangerNode: BehaviorTree | BehaviorTree.Node | None = None,
    MonkNode: BehaviorTree | BehaviorTree.Node | None = None,
    NecromancerNode: BehaviorTree | BehaviorTree.Node | None = None,
    MesmerNode: BehaviorTree | BehaviorTree.Node | None = None,
    ElementalistNode: BehaviorTree | BehaviorTree.Node | None = None,
    AssassinNode: BehaviorTree | BehaviorTree.Node | None = None,
    RitualistNode: BehaviorTree | BehaviorTree.Node | None = None,
    ParagonNode: BehaviorTree | BehaviorTree.Node | None = None,
    DervishNode: BehaviorTree | BehaviorTree.Node | None = None,
) -> BehaviorTree:
    """
    Select a profession-specific node at runtime from the blackboard.

    This helper reads `player_primary_profession_name` from the blackboard and
    returns the node mapped to that profession.

    Parameters
    ----------
    WarriorNode, RangerNode, MonkNode, NecromancerNode, MesmerNode,
    ElementalistNode, AssassinNode, RitualistNode, ParagonNode, DervishNode
        Optional node or tree to use for each primary profession.

    Returns
    -------
    BehaviorTree
        A wrapper sequence that resolves the matching node at tick time.

    Notes
    -----
    If the current profession has no supplied node, the helper returns a
    `Failer`.
    """
    def _profession_specific_node(node: BehaviorTree.Node) -> BehaviorTree:
        primary_profession = str(node.blackboard.get("player_primary_profession_name", "Warrior") or "Warrior")
        profession_nodes: dict[str, BehaviorTree | BehaviorTree.Node | None] = {
            "Warrior": WarriorNode,
            "Ranger": RangerNode,
            "Monk": MonkNode,
            "Necromancer": NecromancerNode,
            "Mesmer": MesmerNode,
            "Elementalist": ElementalistNode,
            "Assassin": AssassinNode,
            "Ritualist": RitualistNode,
            "Paragon": ParagonNode,
            "Dervish": DervishNode,
        }
        selected_node = profession_nodes.get(primary_profession)

        if selected_node is None:
            return Failer(name=f"GetNodeByProfession<{primary_profession}>")

        return BehaviorTree(Node(selected_node))

    return Sequence(
            name="GetNodeByProfession",
            children=[
                Subtree(
                    name="GetNodeByProfessionSubtree",
                    subtree_fn=_profession_specific_node,
                ),
            ],
        )

def SkipNodeByProfession(profession_name: str, NodeToRun: BehaviorTree) -> BehaviorTree:
    return Subtree(
        name=f"Skip {profession_name} Profession Specific Quests",
        subtree_fn=lambda node: Sequence(
            name=f"{profession_name} Profession Skip Decision",
            children=[
                NodeToRun
                if node.blackboard.get("player_primary_profession_name") != profession_name
                else Succeeder(name=f"Skip{profession_name}ProfessionSpecificQuests")
            ],
        ),
    )
    
def ExecuteIfProfession(profession_name: str, NodeToRun: BehaviorTree) -> BehaviorTree:
    return Subtree(
        name=f"ExecuteIf {profession_name} Profession Specific Quests",
        subtree_fn=lambda node: Sequence(
            name=f"{profession_name} Profession Execution Decision",
            children=[
                NodeToRun
                if node.blackboard.get("player_primary_profession_name") == profession_name
                else Succeeder(name=f"SkipNon{profession_name}ProfessionSpecificQuests")
            ],
        ),
    )
    

def GetValuesByProfession(
    profession_values: Mapping[str, object],
    target_key: str = "profession_value",
    fallback_profession: str = "Warrior",
) -> BehaviorTree:
    """
    Resolve a profession-specific value and store it on the blackboard.

    This helper reads `player_primary_profession_name`, looks up the value in
    `profession_values`, and writes the resolved value to `target_key`.

    Parameters
    ----------
    profession_values
        Mapping of profession name to value. Values are stored as-is on the
        blackboard and can be any object needed by later subtree nodes.
    target_key
        Blackboard key that will receive the resolved value.
    fallback_profession
        Fallback profession name used when the current profession is missing
        from `profession_values`.

    Returns
    -------
    BehaviorTree
        A wrapper sequence that writes the resolved value to the blackboard.

    Notes
    -----
    The helper fails if neither the current profession nor
    `fallback_profession` exists in `profession_values`.
    """
    def _store_profession_value(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        primary_profession = str(node.blackboard.get("player_primary_profession_name", fallback_profession) or fallback_profession)
        selected_value = profession_values.get(primary_profession, profession_values.get(fallback_profession))

        if selected_value is None:
            return BehaviorTree.NodeState.FAILURE

        node.blackboard[target_key] = selected_value
        return BehaviorTree.NodeState.SUCCESS

    return Sequence(
            name="GetValuesByProfession",
            children=[
                BehaviorTree.ActionNode(
                    name="GetValuesByProfessionAction",
                    action_fn=_store_profession_value,
                ),
            ],
        )


def BuyMaterialsByProfession(
    profession_materials: Mapping[str, list[tuple[int, int]]],
    *,
    rare_trader: bool = False,
    fallback_profession: str = "Warrior",
    log: bool = False,
    aftercast_ms: int = 125,
) -> BehaviorTree:
    def _buy_for_profession(node: BehaviorTree.Node) -> BehaviorTree:
        materials = cast(list[tuple[int, int]], node.blackboard["profession_buy_materials"])
        return BuyMaterialsFromList(
            materials=materials,
            rare_trader=rare_trader,
            log=log,
            aftercast_ms=aftercast_ms,
        )

    return Sequence(
        name="BuyMaterialsByProfession",
        children=[
            GetValuesByProfession(
                profession_values=profession_materials,
                target_key="profession_buy_materials",
                fallback_profession=fallback_profession,
            ),
            Subtree(
                name="BuyMaterialsByProfessionSubtree",
                subtree_fn=_buy_for_profession,
            ),
        ],
    )


def CraftItemsByProfession(
    profession_craft_steps: Mapping[str, list[tuple[int, int, list[int], list[int]]]],
    *,
    fallback_profession: str = "Warrior",
    equip_items: bool = True,
    craft_aftercast_ms: int = 350,
    equip_aftercast_ms: int = 250,
    equip_log: bool = False,
) -> BehaviorTree:
    def _craft_for_profession(node: BehaviorTree.Node) -> BehaviorTree:
        craft_steps = cast(list[tuple[int, int, list[int], list[int]]], node.blackboard["profession_craft_steps"])
        children: list[BehaviorTree | BehaviorTree.Node] = []

        for item_id, cost, trade_model_ids, quantity_list in craft_steps:
            children.append(
                CraftItem(
                    output_model_id=item_id,
                    cost=cost,
                    trade_model_ids=trade_model_ids,
                    quantity_list=quantity_list,
                    aftercast_ms=craft_aftercast_ms,
                )
            )
            if equip_items:
                children.append(
                    EquipItemByModelID(
                        item_id,
                        aftercast_ms=equip_aftercast_ms,
                        log=equip_log,
                    )
                )

        return Sequence(
            name="CraftItemsByProfessionSequence",
            children=children,
        )

    return Sequence(
        name="CraftItemsByProfession",
        children=[
            GetValuesByProfession(
                profession_values=profession_craft_steps,
                target_key="profession_craft_steps",
                fallback_profession=fallback_profession,
            ),
            Subtree(
                name="CraftItemsByProfessionSubtree",
                subtree_fn=_craft_for_profession,
            ),
        ],
    )
#region LOGGING

def LogMessage(message: str, 
               module_name: str = "ApobottingLib", 
               print_to_console: bool = True, 
               print_to_blackboard: bool = True) -> BehaviorTree:
    return RoutinesBT.Player.LogMessage(
        source=module_name,
        to_console=print_to_console,
        to_blackboard=print_to_blackboard,
        message=message,
    )
    
#region dialogs

def TargetAgentByName(agent_name: str,log: bool = False,) -> BehaviorTree:
    return RoutinesBT.Agents.TargetAgentByName(agent_name=agent_name,log=log,)

def TargetNearest(x: float, y: float, target_distance: float = Range.Nearby.value, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Agents.TargetNearestNPCXY(x=x,y=y,distance=target_distance,log=log)

def TargetNearestGadget(x: float, y: float, target_distance: float = Range.Nearby.value, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Agents.TargetNearestGadgetXY(x=x,y=y,distance=target_distance,log=log)

def TargetAgentByModelID(modelID_or_encStr: int | str, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Agents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log)

def InteractTarget(log: bool = False) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Player.InteractTarget(log=log),
        suspend_shared_options=True,
    )

def AutoDialog(buttons: int | list[int] = 0, log: bool = False, aftercast_ms: int = 200, multi_account: bool = False) -> BehaviorTree:
    if isinstance(buttons, int):
        buttons = [buttons]
    else:
        buttons = list(buttons)

    if multi_account:
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                *[
                    RoutinesBT.Composite.Sequence(
                        RoutinesBT.Player.SendAutomaticDialog(
                            button_number=int(button),
                            log=log,
                            aftercast_ms=aftercast_ms,
                        ),
                        _send_multibox_auto_dialog(
                            button_number=int(button),
                            log=log,
                            aftercast_ms=aftercast_ms,
                        ),
                        name=f"AutoDialogMultiboxStep_{int(button)}",
                    )
                    for button in buttons
                ],
                name="AutoDialogSequence",
            ),
            suspend_shared_options=True,
        )

    if len(buttons) == 1:
        return _pause_heroai_for_action(
            RoutinesBT.Player.SendAutomaticDialog(
                button_number=buttons[0],
                log=log,
                aftercast_ms=aftercast_ms,
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            *[
                RoutinesBT.Player.SendAutomaticDialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                for button in buttons
            ],
            name="AutoDialogSequence",
        ),
        suspend_shared_options=True,
    )


def InteractTargetAndAutoDialog(
    buttons: int | list[int] = 0,
    log: bool = False,
    aftercast_ms: int = 250,
    multi_account: bool = False,
) -> BehaviorTree:
    if isinstance(buttons, int):
        buttons = [buttons]
    else:
        buttons = list(buttons)

    if multi_account:
        steps: list[BehaviorTree | BehaviorTree.Node] = [
            RoutinesBT.Player.InteractTarget(log=log),
            _capture_current_target(),
        ]
        for idx, button in enumerate(buttons):
            local_step = RoutinesBT.Player.SendAutomaticDialog(
                button_number=int(button),
                log=log,
                aftercast_ms=aftercast_ms,
            )
            remote_step = (
                _send_multibox_take_dialog_with_target(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                if idx == 0
                else _send_multibox_auto_dialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
            )
            steps.append(
                RoutinesBT.Composite.Sequence(
                    local_step,
                    remote_step,
                    name=f"InteractTargetAndAutoDialogStep_{idx}",
                )
            )
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                *steps,
                name="InteractTargetAndAutoDialogSequence",
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Player.InteractTarget(log=log),
            *[
                RoutinesBT.Player.SendAutomaticDialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                for button in buttons
            ],
            name="InteractTargetAndAutoDialogSequence",
        ),
        suspend_shared_options=True,
    )


def InteractTargetAndSendDialog(dialog_id: int | str, log: bool = False, multi_account: bool = False) -> BehaviorTree:
    if multi_account:
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                RoutinesBT.Player.InteractTarget(log=log),
                _capture_current_target(),
                RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
                _send_multibox_dialog_to_target(dialog_id=dialog_id, log=log),
                name="InteractTargetAndSendDialogSequence",
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Player.InteractTarget(log=log),
            RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
            name="InteractTargetAndSendDialogSequence",
        ),
        suspend_shared_options=True,
    )


def TargetNearestAndInteract(
    pos: PointOrPath,
    target_distance: float = Range.Nearby.value,
    log: bool = False,
) -> BehaviorTree:
    point = _final_point(pos)
    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetNearestNPCXY(x=point.x, y=point.y, distance=target_distance, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            name="TargetNearestAndInteractSequence",
        ),
        suspend_shared_options=True,
    )


def TargetNearestAndAutoDialog(
    pos: PointOrPath,
    buttons: int | list[int] = 0,
    target_distance: float = Range.Nearby.value,
    log: bool = False,
    aftercast_ms: int = 250,
    multi_account: bool = False,
) -> BehaviorTree:
    point = _final_point(pos)
    if isinstance(buttons, int):
        buttons = [buttons]
    else:
        buttons = list(buttons)

    if multi_account:
        steps: list[BehaviorTree | BehaviorTree.Node] = [
            RoutinesBT.Agents.TargetNearestNPCXY(x=point.x, y=point.y, distance=target_distance, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            _capture_current_target(),
        ]
        for idx, button in enumerate(buttons):
            local_step = RoutinesBT.Player.SendAutomaticDialog(
                button_number=int(button),
                log=log,
                aftercast_ms=aftercast_ms,
            )
            remote_step = (
                _send_multibox_take_dialog_with_target(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                if idx == 0
                else _send_multibox_auto_dialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
            )
            steps.append(
                RoutinesBT.Composite.Sequence(
                    local_step,
                    remote_step,
                    name=f"TargetNearestAndAutoDialogStep_{idx}",
                )
            )
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                *steps,
                name="TargetNearestAndAutoDialogSequence",
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetNearestNPCXY(x=point.x, y=point.y, distance=target_distance, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            *[
                RoutinesBT.Player.SendAutomaticDialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                for button in buttons
            ],
            name="TargetNearestAndAutoDialogSequence",
        ),
        suspend_shared_options=True,
    )


def TargetNearestAndSendDialog(
    pos: PointOrPath,
    dialog_id: int | str,
    target_distance: float = Range.Nearby.value,
    log: bool = False,
    multi_account: bool = False,
) -> BehaviorTree:
    point = _final_point(pos)
    if multi_account:
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                RoutinesBT.Agents.TargetNearestNPCXY(x=point.x, y=point.y, distance=target_distance, log=log),
                RoutinesBT.Player.InteractTarget(log=log),
                _capture_current_target(),
                RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
                _send_multibox_dialog_to_target(dialog_id=dialog_id, log=log),
                name="TargetNearestAndSendDialogSequence",
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetNearestNPCXY(x=point.x, y=point.y, distance=target_distance, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
            name="TargetNearestAndSendDialogSequence",
        ),
        suspend_shared_options=True,
    )


def TargetNearestGadgetAndInteract(
    pos: PointOrPath,
    target_distance: float = Range.Nearby.value,
    log: bool = False,
) -> BehaviorTree:
    point = _final_point(pos)
    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetNearestGadgetXY(x=point.x, y=point.y, distance=target_distance, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            name="TargetNearestGadgetAndInteractSequence",
        ),
        suspend_shared_options=True,
    )


def TargetAgentByModelIDAndInteract(modelID_or_encStr: int | str, log: bool = False) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            name="TargetAgentByModelIDAndInteractSequence",
        ),
        suspend_shared_options=True,
    )


def TargetAgentByModelIDAndAutoDialog(
    modelID_or_encStr: int | str,
    buttons: int | list[int] = 0,
    log: bool = False,
    aftercast_ms: int = 250,
    multi_account: bool = False,
) -> BehaviorTree:
    if isinstance(buttons, int):
        buttons = [buttons]
    else:
        buttons = list(buttons)

    if multi_account:
        steps: list[BehaviorTree | BehaviorTree.Node] = [
            RoutinesBT.Agents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            _capture_current_target(),
        ]
        for idx, button in enumerate(buttons):
            local_step = RoutinesBT.Player.SendAutomaticDialog(
                button_number=int(button),
                log=log,
                aftercast_ms=aftercast_ms,
            )
            remote_step = (
                _send_multibox_take_dialog_with_target(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                if idx == 0
                else _send_multibox_auto_dialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
            )
            steps.append(
                RoutinesBT.Composite.Sequence(
                    local_step,
                    remote_step,
                    name=f"TargetAgentByModelIDAndAutoDialogStep_{idx}",
                )
            )
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                *steps,
                name="TargetAgentByModelIDAndAutoDialogSequence",
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            *[
                RoutinesBT.Player.SendAutomaticDialog(
                    button_number=int(button),
                    log=log,
                    aftercast_ms=aftercast_ms,
                )
                for button in buttons
            ],
            name="TargetAgentByModelIDAndAutoDialogSequence",
        ),
        suspend_shared_options=True,
    )


def TargetAgentByModelIDAndSendDialog(
    modelID_or_encStr: int | str,
    dialog_id: int | str,
    log: bool = False,
    multi_account: bool = False,
) -> BehaviorTree:
    if multi_account:
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                RoutinesBT.Agents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
                RoutinesBT.Player.InteractTarget(log=log),
                _capture_current_target(),
                RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
                _send_multibox_dialog_to_target(dialog_id=dialog_id, log=log),
                name="TargetAgentByModelIDAndSendDialogSequence",
            ),
            suspend_shared_options=True,
        )

    return _pause_heroai_for_action(
        RoutinesBT.Composite.Sequence(
            RoutinesBT.Agents.TargetAgentByModelID(modelID_or_encStr=modelID_or_encStr, log=log),
            RoutinesBT.Player.InteractTarget(log=log),
            RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
            name="TargetAgentByModelIDAndSendDialogSequence",
        ),
        suspend_shared_options=True,
    )

def SendDialog(dialog_id: int | str, log: bool = False, multi_account: bool = False) -> BehaviorTree:
    if multi_account:
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
                _send_multibox_manual_dialog(dialog_id=dialog_id, log=log),
                name="SendDialogMultibox",
            ),
            suspend_shared_options=True,
        )
    return _pause_heroai_for_action(
        RoutinesBT.Player.SendDialog(dialog_id=dialog_id, log=log),
        suspend_shared_options=True,
    )

def DialogAtXY(
    pos: PointOrPath,
    dialog_id: int | str,
    target_distance: float = 200.0,
    log: bool = False,
    multi_account: bool = False,
) -> BehaviorTree:
    return TargetNearestAndSendDialog(
        pos=pos,
        dialog_id=dialog_id,
        target_distance=target_distance,
        log=log,
        multi_account=multi_account,
    )
    
def InteractWithGadgetAtXY(pos: PointOrPath, target_distance: float = 200.0) -> BehaviorTree:
    return TargetNearestGadgetAndInteract(pos=pos, target_distance=target_distance, log=False)
    
def TargetAndDialogByModelID(
    modelID_or_encStr: int | str,
    dialog_id: int | str,
    log: bool = False,
    multi_account: bool = False,
) -> BehaviorTree:
    return TargetAgentByModelIDAndSendDialog(
        modelID_or_encStr=modelID_or_encStr,
        dialog_id=dialog_id,
        log=log,
        multi_account=multi_account,
    )


#region faction
def StoreFactionData(
    luxon_key: str = 'current_luxon_faction',
    kurzick_key: str = 'current_kurzick_faction',
    log: bool = False,
) -> BehaviorTree:
    from Py4GWCoreLib.Player import Player

    def _store(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        current_luxon = int(Player.GetLuxonData()[0] or 0)
        current_kurzick = int(Player.GetKurzickData()[0] or 0)
        node.blackboard[luxon_key] = current_luxon
        node.blackboard[kurzick_key] = current_kurzick
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='StoreFactionData',
            action_fn=_store,
        )
    )


NORN_HUNTING_PARTY_EFFECT_IDS: tuple[int, ...] = (
    2469, 2470, 2471, 2472, 2551, 2591, 2592, 2593, 2594, 2595,
)
_NORN_SEARCH_RADIUS = 350.0
_NORN_CHALLENGE_SEARCH_RADIUS = 1200.0
_NORN_NO_DIALOG_SETTLE_MS = 2_000
_NORN_DIALOG_TIMEOUT_MS = 8_000
_NORN_BUTTONLESS_SETTLE_MS = 6_000
_NORN_CHALLENGE_START_TIMEOUT_MS = 8_000
_NORN_CHALLENGE_TIMEOUT_MS = 90_000
_NORN_FRIENDLY_SETTLE_MS = 750


def _find_identity_agent(
    target_xy: tuple[float, float],
    encoded_name: str | None,
    model_id: int | None,
    radius: float,
) -> int:
    """Return the living agent nearest ``target_xy`` with the given identity, or 0.

    The encoded name wins when given; the model id is the fallback. Several
    Norn hunters share one model id, so a map-wide model lookup is not enough.
    """
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.AgentArray import AgentArray

    best_id, best_distance = 0, float(radius)
    for agent_id in AgentArray.GetAgentArray() or []:
        agent_id = int(agent_id)
        if agent_id <= 0 or not Agent.IsValid(agent_id) or not Agent.IsLiving(agent_id):
            continue
        if encoded_name:
            if Agent.GetEncNameStrByID(agent_id, literal=True) != encoded_name:
                continue
        elif int(Agent.GetModelID(agent_id) or 0) != int(model_id or 0):
            continue
        x, y = Agent.GetXY(agent_id)
        distance = ((x - target_xy[0]) ** 2 + (y - target_xy[1]) ** 2) ** 0.5
        if distance <= best_distance:
            best_id, best_distance = agent_id, distance
    return best_id


def _agent_is_hostile(agent_id: int) -> bool:
    from Py4GWCoreLib.Agent import Agent

    allegiance, _name = Agent.GetAllegiance(agent_id)
    return int(allegiance or 0) == 3


def _blessing_effect_signature(effect_ids: tuple[int, ...]) -> tuple[tuple[int, int], ...]:
    from Py4GWCoreLib.Effect import Effects
    from Py4GWCoreLib.Player import Player

    player_id = int(Player.GetAgentID() or 0)
    wanted = set(effect_ids)
    observed: set[tuple[int, int]] = set()
    for effect in [*(Effects.GetEffects(player_id) or []), *(Effects.GetBuffs(player_id) or [])]:
        skill_id = int(getattr(effect, 'skill_id', 0) or 0)
        if skill_id in wanted:
            observed.add((skill_id, int(getattr(effect, 'attribute_level', 0) or 0)))
    return tuple(sorted(observed))


def _take_norn_challenge_blessing(
    approach: PointOrPath,
    target_xy: tuple[float, float],
    encoded_name: str | None,
    model_id: int | None,
    effect_ids: tuple[int, ...],
    log: bool,
) -> BehaviorTree:
    """Talk to a Norn hunter; accept, fight, and talk again when challenged.

    No dialog after the first talk means nothing is left to do here (a later
    hunter, or the blessing is already held), so the step succeeds.
    """
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.UIManager import UIManager
    from Py4GWCoreLib.Py4GWcorelib import Utils

    state: dict[str, object] = {}
    hunter_key = 'norn_hunter_agent_id'
    outcome_key = 'norn_blessing_outcome'

    def _resolve(radius: float):
        def _fn(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            agent_id = _find_identity_agent(target_xy, encoded_name, model_id, radius)
            node.blackboard[hunter_key] = agent_id
            if agent_id <= 0:
                node.blackboard[outcome_key] = 'hunter_not_found'
                return BehaviorTree.NodeState.FAILURE
            return BehaviorTree.NodeState.SUCCESS
        return BehaviorTree(BehaviorTree.ActionNode(name='ResolveNornHunter', action_fn=_fn))

    def _talk(radius: float, name: str) -> BehaviorTree:
        return _pause_heroai_for_action(
            RoutinesBT.Composite.Sequence(
                _resolve(radius),
                Subtree(
                    name=f'{name}Target',
                    subtree_fn=lambda node: RoutinesBT.Player.ChangeTarget(
                        int(node.blackboard.get(hunter_key, 0) or 0), log=log,
                    ),
                ),
                RoutinesBT.Player.InteractTarget(log=log),
                name=name,
            ),
            suspend_shared_options=True,
        )

    def _wait_for_dialog(final: bool):
        def _fn(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            now = Utils.GetBaseTimestamp()
            started = int(cast(int, state.setdefault('dialog_started', now)))
            if not UIManager.IsNPCDialogVisible():
                state.pop('buttonless_since', None)
                if now - started >= _NORN_NO_DIALOG_SETTLE_MS:
                    node.blackboard[outcome_key] = 'no_dialog'
                    state.pop('dialog_started', None)
                    return BehaviorTree.NodeState.SUCCESS
                return BehaviorTree.NodeState.RUNNING
            if int(UIManager.GetDialogButtonCount() or 0) > 0:
                node.blackboard[outcome_key] = 'final_choice' if final else 'challenge_offered'
                state.pop('dialog_started', None)
                return BehaviorTree.NodeState.SUCCESS
            since = int(cast(int, state.setdefault('buttonless_since', now)))
            if now - since >= _NORN_BUTTONLESS_SETTLE_MS:
                node.blackboard[outcome_key] = 'buttonless_response'
                state.pop('dialog_started', None)
                state.pop('buttonless_since', None)
                return BehaviorTree.NodeState.SUCCESS
            return BehaviorTree.NodeState.RUNNING

        def _reset_and_wait(node: BehaviorTree.Node) -> BehaviorTree:
            state.pop('dialog_started', None)
            state.pop('buttonless_since', None)
            return BehaviorTree(BehaviorTree.WaitUntilNode(
                name='WaitForNornDialog',
                condition_fn=_fn,
                throttle_interval_ms=100,
                timeout_ms=_NORN_DIALOG_TIMEOUT_MS + _NORN_BUTTONLESS_SETTLE_MS,
            ))
        return Subtree(name='NornDialog', subtree_fn=_reset_and_wait)

    def _accept_challenge() -> BehaviorTree:
        return _pause_heroai_for_action(
            RoutinesBT.Player.SendAutomaticDialog(button_number=0, log=log),
            suspend_shared_options=True,
        )

    def _challenge_started(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if _blessing_effect_signature(effect_ids) != state.get('baseline_effects'):
            node.blackboard[outcome_key] = 'blessing_granted'
            return BehaviorTree.NodeState.SUCCESS
        agent_id = _find_identity_agent(target_xy, encoded_name, model_id, _NORN_SEARCH_RADIUS)
        if agent_id > 0 and _agent_is_hostile(agent_id):
            node.blackboard[outcome_key] = 'challenge_started'
            return BehaviorTree.NodeState.SUCCESS
        return BehaviorTree.NodeState.RUNNING

    def _challenge_finished(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        now = Utils.GetBaseTimestamp()
        agent_id = _find_identity_agent(target_xy, encoded_name, model_id, _NORN_CHALLENGE_SEARCH_RADIUS)
        if agent_id > 0 and not _agent_is_hostile(agent_id):
            since = int(cast(int, state.setdefault('friendly_since', now)))
            if now - since >= _NORN_FRIENDLY_SETTLE_MS:
                state.pop('friendly_since', None)
                return BehaviorTree.NodeState.SUCCESS
        else:
            state.pop('friendly_since', None)
        return BehaviorTree.NodeState.RUNNING

    def _move_to_hunter(node: BehaviorTree.Node) -> BehaviorTree:
        agent_id = _find_identity_agent(target_xy, encoded_name, model_id, _NORN_CHALLENGE_SEARCH_RADIUS)
        if agent_id <= 0:
            return Failer(name='NornHunterLostAfterChallenge')
        return Move(pos=Agent.GetXY(agent_id), ignore_destination_obstacles=True, log=log)

    def _final_talk() -> BehaviorTree:
        def _maybe_choose(node: BehaviorTree.Node) -> BehaviorTree:
            if node.blackboard.get(outcome_key) == 'final_choice':
                return _accept_challenge()
            return Succeeder(name='NornFinalTalkDone')
        return Sequence(
            name='NornFinalTalk',
            children=[
                Subtree(name='MoveToNornHunter', subtree_fn=_move_to_hunter),
                _talk(_NORN_CHALLENGE_SEARCH_RADIUS, 'TalkToNornHunterAgain'),
                _wait_for_dialog(final=True),
                Subtree(name='NornFinalChoice', subtree_fn=_maybe_choose),
            ],
        )

    def _after_challenge_start(node: BehaviorTree.Node) -> BehaviorTree:
        if node.blackboard.get(outcome_key) != 'challenge_started':
            return Succeeder(name='NornBlessingGrantedWithoutFight')
        return Sequence(
            name='NornChallengeFight',
            children=[
                LogMessage(message='Norn challenge accepted; fighting the hunter'),
                BehaviorTree(BehaviorTree.WaitUntilNode(
                    name='WaitForNornChallengeEnd',
                    condition_fn=_challenge_finished,
                    throttle_interval_ms=100,
                    timeout_ms=_NORN_CHALLENGE_TIMEOUT_MS,
                )),
                _final_talk(),
            ],
        )

    def _after_first_talk(node: BehaviorTree.Node) -> BehaviorTree:
        if node.blackboard.get(outcome_key) != 'challenge_offered':
            return Succeeder(name='NornNothingToChallenge')
        return Sequence(
            name='NornChallenge',
            children=[
                _accept_challenge(),
                BehaviorTree(BehaviorTree.WaitUntilNode(
                    name='WaitForNornChallengeStart',
                    condition_fn=_challenge_started,
                    throttle_interval_ms=100,
                    timeout_ms=_NORN_CHALLENGE_START_TIMEOUT_MS,
                )),
                Subtree(name='NornChallengeFightOrDone', subtree_fn=_after_challenge_start),
            ],
        )

    def _store_baseline(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        state.clear()
        state['baseline_effects'] = _blessing_effect_signature(effect_ids)
        node.blackboard.pop(outcome_key, None)
        return BehaviorTree.NodeState.SUCCESS

    return Sequence(
        name='Take Norn Blessing',
        children=[
            BehaviorTree(BehaviorTree.ActionNode(name='StoreNornBlessingBaseline', action_fn=_store_baseline)),
            Move(pos=approach, ignore_destination_obstacles=True, log=log),
            _wait_until_player_stops_moving(log=log),
            Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
            LogMessage(message='Obtaining Norn blessing'),
            _talk(_NORN_SEARCH_RADIUS, 'TalkToNornHunter'),
            _wait_for_dialog(final=False),
            Subtree(name='NornChallengeOrDone', subtree_fn=_after_first_talk),
        ],
    )


def TakeBlessing(
    pos: PointOrPath,
    faction: str | None = None,
    buttons: int | SequenceABC[int] = 0,
    blessing_dialog_id: int | str = 0x86,
    bribe_dialog_id: int | str = 0x84,
    multi_account: bool = False,
    log: bool = False,
    pre_dialog_wait_ms: int = 125,
    post_dialog_wait_ms: int = 125,
    *,
    norn_challenge: bool = False,
    target_xy: tuple[float, float] | None = None,
    encoded_name: str | None = None,
    model_id: int | None = None,
    effect_ids: SequenceABC[int] = NORN_HUNTING_PARTY_EFFECT_IDS,
) -> BehaviorTree:
    """Walk to ``pos``, talk to the blessing NPC there, and take its blessing.

    ``faction`` selects the Luxon/Kurzick priest flow. ``norn_challenge=True``
    selects the Norn hunter flow: ``pos`` is the approach point, the hunter is
    the agent matching ``encoded_name`` (or ``model_id``) nearest ``target_xy``,
    and an accepted challenge is fought by HeroAI before talking again.
    """
    if norn_challenge:
        if faction:
            raise ValueError('norn_challenge does not take a faction.')
        if not encoded_name and not model_id:
            raise ValueError('norn_challenge needs encoded_name or model_id.')
        return _take_norn_challenge_blessing(
            approach=pos,
            target_xy=target_xy if target_xy is not None else (_final_point(pos).x, _final_point(pos).y),
            encoded_name=encoded_name or None,
            model_id=int(model_id or 0) or None,
            effect_ids=tuple(int(effect_id) for effect_id in effect_ids),
            log=log,
        )

    faction_name = str(faction or '').strip().lower()
    if faction_name and faction_name not in {'luxon', 'kurzick'}:
        raise ValueError("faction must be 'luxon', 'kurzick', or empty.")

    if faction_name:
        bribe_key = f'{faction_name}_blessing_bribe_priest'

        def _set_bribe_flag(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            current_luxon = int(node.blackboard.get('current_luxon_faction', 0) or 0)
            current_kurzick = int(node.blackboard.get('current_kurzick_faction', 0) or 0)
            node.blackboard[bribe_key] = (
                current_kurzick >= current_luxon if faction_name == 'luxon' else current_luxon >= current_kurzick
            )
            return BehaviorTree.NodeState.SUCCESS

        def _maybe_bribe(node: BehaviorTree.Node) -> BehaviorTree:
            if bool(node.blackboard.get(bribe_key, False)):
                return InteractTargetAndSendDialog(
                    dialog_id=bribe_dialog_id,
                    log=log,
                    multi_account=multi_account,
                )
            return Succeeder(name=f'Skip{faction_name.title()}BlessingBribe')

        return Sequence(
            name=f'Take {faction_name.title()} Blessing',
            children=[
                StoreFactionData(log=log),
                BehaviorTree(
                    BehaviorTree.ActionNode(
                        name=f'Set{faction_name.title()}BlessingBribeFlag',
                        action_fn=_set_bribe_flag,
                    )
                ),
                MoveAndInteract(pos=pos, log=log),
                LogMessage(message=f"Obtaining {faction_name.title()} blessing"),
                Wait(pre_dialog_wait_ms, log=log),
                Subtree(name=f'MaybeBribe{faction_name.title()}Priest', subtree_fn=_maybe_bribe),
                InteractTargetAndSendDialog(
                    dialog_id=blessing_dialog_id,
                    log=log,
                    multi_account=multi_account,
                ),
                Wait(post_dialog_wait_ms, log=log),
            ],
        )

    return Sequence(
        name='Take Blessing',
        children=[
            MoveAndInteract(pos=pos, log=log),
            LogMessage(message='Obtaining blessing'),
            Wait(pre_dialog_wait_ms, log=log),
            _pause_heroai_for_action(
                RoutinesBT.Composite.Sequence(
                    *(
                        [
                            _capture_current_target(),
                            RoutinesBT.Composite.Sequence(
                                *[
                                    RoutinesBT.Player.SendAutomaticDialog(
                                        button_number=int(button),
                                        log=log,
                                    )
                                    for button in ([buttons] if isinstance(buttons, int) else list(buttons))
                                ],
                                _send_multibox_get_blessing_with_target(
                                    buttons=[buttons] if isinstance(buttons, int) else list(buttons),
                                    log=log,
                                ),
                                name='TakeBlessingMultiboxSequence',
                            ),
                        ]
                        if multi_account
                        else [
                            *[
                                RoutinesBT.Player.SendAutomaticDialog(
                                    button_number=int(button),
                                    log=log,
                                )
                                for button in ([buttons] if isinstance(buttons, int) else list(buttons))
                            ]
                        ]
                    ),
                    name='TakeBlessingDialogGuard',
                ),
                suspend_shared_options=True,
            ),
            Wait(post_dialog_wait_ms, log=log),
        ],
    )

def DonateFaction(
    faction: str = 'luxon',
    threshold: int = 10000,
    travel_map_id: int = 0,
    random_travel: bool = False,
    region_pool: str = 'eu',
    multi_account: bool = False,
    summon_accounts: bool = True,
    timeout_ms: int = 90000,
    poll_interval_ms: int = 100,
    log: bool = False,
) -> BehaviorTree:
    faction_name = str(faction or 'luxon').strip().lower()
    if faction_name not in {'luxon', 'kurzick'}:
        raise ValueError("faction must be 'luxon' or 'kurzick'.")
    donate_children: list[BehaviorTree | BehaviorTree.Node] = []
    if multi_account and summon_accounts:
        donate_children.append(
            RoutinesBT.Multibox.SummonAllAccounts(
                timeout_ms=15000,
                poll_interval_ms=poll_interval_ms,
                log=log,
            )
        )
        donate_children.append(Wait(duration_ms=1000, log=log))

    donate_children.append(
        RoutinesBT.Multibox.DonateFaction(
            faction=faction_name,
            threshold=threshold,
            refs_blackboard_key=f'{faction_name}_donation_message_refs',
            timeout_ms=timeout_ms,
            poll_interval_ms=poll_interval_ms,
            log=log,
        )
    )

    donate_sequence = Sequence(
        name=f'Donate{faction_name.title()}FactionSequence',
        map_id_or_name=int(travel_map_id) if travel_map_id else 0,
        random_travel=random_travel,
        region_pool=region_pool,
        children=donate_children,
    )

    if travel_map_id:
        return Sequence(
            name=f'Donate {faction_name.title()} Faction',
            children=[
                LeaveParty(),
                donate_sequence,
            ],
        )

    return donate_sequence

   

#region travel
def SetHardMode(hard_mode: bool = True, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Map.SetHardMode(hard_mode=hard_mode, log=log)


def Travel(
    target_map_id: int = 0,
    target_map_name: str = "",
    random_travel: bool = False,
    region_pool: str = "eu",
    hard_mode: bool | None = None,
    log: bool = False,
) -> BehaviorTree:
    travel_tree = (
        RoutinesBT.Map.TravelToRandomDistrict(
            target_map_id=target_map_id,
            target_map_name=target_map_name,
            region_pool=region_pool,
            log=log,
        )
        if random_travel
        else RoutinesBT.Map.TravelToOutpost(
            outpost_id=target_map_id,
            outpost_name=target_map_name,
            log=log,
        )
    )

    if hard_mode is None:
        return travel_tree

    return RoutinesBT.Composite.Sequence(
        travel_tree,
        SetHardMode(hard_mode=hard_mode, log=log),
        name="TravelAndSetHardMode",
    )

def TravelGH(
    log: bool = False,
    wait_time: int = 1000,
    timeout: int = 15000,
    *,
    skip_without_guild: bool = False,
    fail_on_timeout: bool = True,
) -> BehaviorTree:
    return RoutinesBT.Map.TravelGH(
        log=log,
        wait_time=wait_time,
        timeout=timeout,
        skip_without_guild=skip_without_guild,
        fail_on_timeout=fail_on_timeout,
    )

def LeaveGH() -> BehaviorTree:
    return RoutinesBT.Map.LeaveGH()

def TravelToRegion(
    outpost_id: int,
    region: int,
    district: int,
    language: int = 0,
    log: bool = False,
    timeout_ms: int = 10000,
) -> BehaviorTree:
    return RoutinesBT.Map.TravelToRegion(
        outpost_id=outpost_id,
        region=region,
        district=district,
        language=language,
        log=log,
        timeout=timeout_ms,
    )

def EnterChallenge(
    delay_ms: int = 3000,
    target_map_id: int = 0,
    target_map_name: str = "",
    confirm_extra: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Map.EnterChallenge(
        target_map_id=target_map_id,
        target_map_name=target_map_name,
        delay_ms=delay_ms,
        confirm_extra=confirm_extra,
    )

#region Waits
def Wait(duration_ms: int, log: bool = False, emote: bool | str = False, announce_delay: bool = False) -> BehaviorTree:
    
    emote_str = str(emote) if isinstance(emote, str) else None
    wait_tree = _wait_special(emote=emote_str, duration_ms=duration_ms, log=log) if emote else RoutinesBT.Player.Wait(duration_ms=duration_ms, log=log)
    if not announce_delay:
        return wait_tree

    wait_seconds = max(0.0, float(duration_ms) / 1000.0)
    return RoutinesBT.Composite.Sequence(
        LogMessage(
            message=f"Waiting for {wait_seconds:.1f}s",
            module_name="ApobottingLib",
            print_to_console=True,
            print_to_blackboard=True,
        ),
        wait_tree,
        name="WaitAnnounced",
    )

def WaitUntilOnExplorable(timeout_ms: int = 15000) -> BehaviorTree:
    return RoutinesBT.Map.WaitUntilOnExplorable(timeout_ms=timeout_ms,)

def WaitUntilOnOutpost(timeout_ms: int = 15000) -> BehaviorTree:
    return RoutinesBT.Map.WaitUntilOnOutpost(timeout_ms=timeout_ms,)


def WaitUntilOutOfCombat(range: float = Range.Earshot.value, timeout_ms: int = 60000) -> BehaviorTree:
    return RoutinesBT.Agents.WaitUntilOutOfCombat(range=range,timeout_ms=timeout_ms)

def WaitUntilOnCombat(range: float = Range.Earshot.value, timeout_ms: int = 60000) -> BehaviorTree:
    return RoutinesBT.Agents.WaitUntilOnCombat(range=range,timeout_ms=timeout_ms,)
    
def WaitForMapLoad(map_id: int = 0, timeout_ms: int = 30000, map_name: str = "") -> BehaviorTree:
    return RoutinesBT.Map.WaitforMapLoad(map_id=map_id, timeout=timeout_ms, map_name=map_name,
                                         player_instance_uptime_ms=500,
                                         throttle_interval_ms=250,
                                         post_arrival_wait_ms=0,
                                         log=bool(map_id or map_name),
    )

def WaitForMapToChange(map_id: int, timeout_ms: int = 30000, map_name: str = "") -> BehaviorTree:
    return WaitForMapLoad(map_id=map_id, timeout_ms=timeout_ms, map_name=map_name)


def RunUntilMapLoad(
    child: BehaviorTree | BehaviorTree.Node,
    map_id: int,
    timeout_ms: int = 120000,
    name: str = "RunUntilMapLoad",
) -> BehaviorTree:
    """
    Run `child` on the current map until `map_id` loads, then stop it and succeed.

    Use this around a route that a map transition ends, such as a quest that
    teleports the party out once it is completed. Without it, the rest of the
    route runs in the new map, walks toward coordinates of the old one, and
    fails the step.

    - `child` only ticks while the map it started on is loaded.
    - Once `map_id` (or a seasonal variant of it) is loaded, `child` is reset
      and the node succeeds. Follow it with `WaitForMapLoad` when the next step
      needs the party loaded.
    - If `child` finishes first, the node keeps waiting for `map_id` and fails
      after `timeout_ms`.
    - A failure of `child`, or a load into any other map, fails the node.
    """
    from Py4GWCoreLib.Map import Map
    from Py4GWCoreLib.py4gwcorelib_src.Utils import Utils

    child_node = Node(child)

    class _RunUntilMapLoadNode(BehaviorTree.Node):
        def __init__(self) -> None:
            super().__init__(name=name, node_type="RunUntilMapLoad", node_category="decorator")
            self.child: BehaviorTree.Node = child_node
            self._start_map_id: int = 0
            self._wait_started_ms: int | None = None

        def get_children(self) -> list[BehaviorTree.Node]:
            return [self.child]

        def reset(self) -> None:
            super().reset()
            self.child.reset()
            self._start_map_id = 0
            self._wait_started_ms = None

        def _finish(self, state: BehaviorTree.NodeState, message: str = "") -> BehaviorTree.NodeState:
            if message:
                PySystem.Console.Log(name, message, PySystem.Console.MessageType.Warning)
            self.reset()
            return state

        def _tick_impl(self) -> BehaviorTree.NodeState:
            current_map_id = int(Map.GetMapID() or 0)
            if current_map_id == 0:
                return BehaviorTree.NodeState.RUNNING

            if Map.IsMapIDMatch(current_map_id, map_id):
                return self._finish(BehaviorTree.NodeState.SUCCESS)

            if self._start_map_id == 0:
                self._start_map_id = current_map_id
            elif current_map_id != self._start_map_id:
                return self._finish(
                    BehaviorTree.NodeState.FAILURE,
                    f"Expected map {map_id} to load, but map {current_map_id} loaded instead.",
                )

            if self._wait_started_ms is None:
                self.child.blackboard = self.blackboard
                result = self.child.tick()
                if result == BehaviorTree.NodeState.FAILURE:
                    return self._finish(BehaviorTree.NodeState.FAILURE)
                if result == BehaviorTree.NodeState.RUNNING:
                    return BehaviorTree.NodeState.RUNNING
                self._wait_started_ms = int(Utils.GetBaseTimestamp())

            if int(Utils.GetBaseTimestamp()) - self._wait_started_ms >= timeout_ms:
                return self._finish(
                    BehaviorTree.NodeState.FAILURE,
                    f"Map {map_id} did not load within {timeout_ms}ms after the route finished.",
                )
            return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(_RunUntilMapLoadNode())


def WaitUntilCharacterSelect(timeout_ms: int = 45000) -> BehaviorTree:
    return RoutinesBT.Player.WaitUntilCharacterSelect(timeout_ms=timeout_ms,)

#region Movement
def Move(
    pos: PointOrPath,
    pause_on_combat: bool | None = None,
    tolerance: float = 200.0,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
    ignore_destination_obstacles: bool = False,
    destination_obstacle_ignore_distance: float = Range.Earshot.value,
    ignore_destination_npcs: bool = True,
    ignore_destination_gadgets: bool = True,
    avoid_obstacles: bool = True,
    extra_obstacles: ObstacleSource | None = None,
) -> BehaviorTree:
    return _movement_with_runtime_pause(
        "Move",
        lambda resolved_pause: RoutinesBT.Movement.MovePath(
            pos=pos,
            pause_on_combat=resolved_pause,
            tolerance=tolerance,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            ignore_destination_obstacles=ignore_destination_obstacles,
            destination_obstacle_ignore_distance=destination_obstacle_ignore_distance,
            ignore_destination_npcs=ignore_destination_npcs,
            ignore_destination_gadgets=ignore_destination_gadgets,
            avoid_obstacles=avoid_obstacles,
            log=log,
            extra_obstacles=extra_obstacles,
        ),
        pause_on_combat=pause_on_combat,
    )

def MoveDirect(pos: PointOrPath, pause_on_combat: bool | None = None, flag_heroes_to_waypoint: bool = False, log: bool = False, *, strict_path: bool = False) -> BehaviorTree:
    return _movement_with_runtime_pause(
        "MoveDirect",
        lambda resolved_pause: RoutinesBT.Movement.MoveDirect(
            PointPath.as_path(pos),
            pause_on_combat=resolved_pause,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            log=log,
            strict_path=strict_path,
        ),
        pause_on_combat=pause_on_combat,
    )

def MoveAndExitMap(
    pos: PointOrPath,
    target_map_id: int = 0,
    target_map_name: str = "",
    flag_heroes_to_waypoint: bool = False,
    timeout_ms: int = 30_000,
    destination_obstacle_ignore_distance: float = Range.Earshot.value,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        LogMessage("Exiting map..."),
        Move(
            pos=pos,
            tolerance=150.0,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            ignore_destination_obstacles=True,
            destination_obstacle_ignore_distance=destination_obstacle_ignore_distance,
            avoid_obstacles=False,
            log=log,
        ),
        WaitForMapLoad(
            map_id=target_map_id,
            map_name=target_map_name,
            timeout_ms=timeout_ms,
        ),
    )

def MoveAndKill(
    pos: PointOrPath,
    clear_area_radius: float = Range.Spirit.value,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    move_tolerance: float = 150.0,
    log: bool = False,
    avoid_obstacles: bool = True,
    extra_obstacles: ObstacleSource | None = None,
) -> BehaviorTree:
    return _movement_with_runtime_pause(
        "MoveAndKill",
        lambda resolved_pause: RoutinesBT.Movement.MoveAndKillPath(
            pos=pos,
            clear_area_radius=clear_area_radius,
            pause_on_combat=resolved_pause,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            move_tolerance=move_tolerance,
            avoid_obstacles=avoid_obstacles,
            log=log,
            extra_obstacles=extra_obstacles,
        ),
        pause_on_combat=pause_on_combat,
    )


def VanquishNode(
    steps: SequenceABC[object],
    clear_area_radius: float = Range.Spirit.value,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    name: str = 'VanquishNode',
    move_tolerance: float = 150.0,
    log: bool = False,
    avoid_obstacles: bool = True,
    extra_obstacles: ObstacleSource | None = None,
) -> BehaviorTree:
    resolved_children: list[BehaviorTree | BehaviorTree.Node] = []

    for step in steps:
        resolved_pos, step_clear_area_radius, step_pause_on_combat, step_flag_heroes_to_waypoint = _coerce_vanquish_step(
            step=step,
            clear_area_radius=clear_area_radius,
            pause_on_combat=pause_on_combat,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
        )

        resolved_children.append(
            MoveAndKill(
                pos=resolved_pos,
                clear_area_radius=step_clear_area_radius,
                pause_on_combat=step_pause_on_combat,
                flag_heroes_to_waypoint=step_flag_heroes_to_waypoint,
                move_tolerance=move_tolerance,
                avoid_obstacles=avoid_obstacles,
                log=log,
                extra_obstacles=extra_obstacles,
            )
        )

    if not resolved_children:
        return Succeeder(name=f'{name}Empty')

    return Sequence(
        name=name,
        children=resolved_children,
    )

def MoveAndTarget(
    pos: PointOrPath,
    target_distance: float = Range.Adjacent.value,
    move_tolerance: float = 150.0,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
) -> BehaviorTree:
    return _movement_with_runtime_pause(
        "MoveAndTarget",
        lambda resolved_pause: RoutinesBT.Movement.MoveAndTargetPath(
            pos=pos,
            target_distance=target_distance,
            move_tolerance=move_tolerance,
            pause_on_combat=resolved_pause,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            log=log,
        ),
        pause_on_combat=pause_on_combat,
    )

def MoveAndInteract(
    pos: PointOrPath,
    target_distance: float = Range.Area.value,
    move_tolerance: float = 150.0,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        Move(
            pos=pos,
            tolerance=move_tolerance,
            pause_on_combat=pause_on_combat,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            ignore_destination_obstacles=True,
            log=log,
        ),
        _wait_until_player_stops_moving(log=log),
        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
        TargetNearestAndInteract(pos=pos, target_distance=target_distance, log=log),
        name="MoveAndInteract",
    )

def MoveAndInteractWithGadget(
    pos: PointOrPath | None = None,
    gadget_id: int | None = None,
    search_distance: float = 5_000.0,
    interaction_distance: float = Range.Nearby.value,
    interaction_count: int = 1,
    interaction_interval_ms: int = 500,
    account_settle_ms: int = 5_000,
    timeout_ms: int = 90_000,
    pause_on_combat: bool | None = None,
    move_tolerance: float = 150.0,
    flag_heroes_to_waypoint: bool = False,
    multi_account: bool = False,
    include_self: bool = True,
    log: bool = False,
    ignore_destination_npcs: bool = False,
    ignore_destination_gadgets: bool = True,
    suspend_hero_ai: bool = True,
) -> BehaviorTree:
    """Move to a gadget while still avoiding destination-side NPCs by default.

    HeroAI is temporarily suspended on the local account during the actual
    interaction by default, then restored to its exact previous state.
    """

    def _build(resolved_pause: bool) -> BehaviorTree:
        interaction_tree = RoutinesBT.Agents.MoveAndInteractWithGadget(
            pos=pos,
            gadget_id=gadget_id,
            search_distance=search_distance,
            interaction_distance=interaction_distance,
            interaction_count=interaction_count,
            interaction_interval_ms=interaction_interval_ms,
            account_settle_ms=account_settle_ms,
            timeout_ms=timeout_ms,
            multi_account=multi_account,
            include_self=include_self,
            log=log,
            suspend_hero_ai=suspend_hero_ai,
        )

        if pos is None:
            return interaction_tree

        return RoutinesBT.Composite.Sequence(
            RoutinesBT.Movement.MovePath(
                pos=pos,
                pause_on_combat=resolved_pause,
                tolerance=move_tolerance,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                ignore_destination_obstacles=True,
                ignore_destination_npcs=ignore_destination_npcs,
                ignore_destination_gadgets=ignore_destination_gadgets,
                log=log,
            ),
            _wait_until_player_stops_moving(log=log),
            Wait(
                _POST_MOVEMENT_SETTLE_MS,
                log=log,
            ),
            interaction_tree,
            name="MoveAndInteractWithGadget",
        )

    return _movement_with_runtime_pause(
        "MoveAndInteractWithGadget",
        _build,
        pause_on_combat=pause_on_combat,
    )
        
def MoveAndAutoDialog(
    pos: PointOrPath,
    buttons: int | list[int] = 0,
    target_distance: float = Range.Nearby.value,
    move_tolerance: float = 150.0,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
    multi_account: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        Move(
            pos=pos,
            tolerance=move_tolerance,
            pause_on_combat=pause_on_combat,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            ignore_destination_obstacles=True,
            log=log,
        ),
        _wait_until_player_stops_moving(log=log),
        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
        TargetNearestAndAutoDialog(pos=pos, buttons=buttons, target_distance=target_distance, log=log, multi_account=multi_account),
        name="MoveAndAutoDialog",
    )

def MoveAndDialog(
    pos: PointOrPath,
    dialog_id: int | str,
    target_distance: float = Range.Nearby.value,
    move_tolerance: float = 150.0,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
    multi_account: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        Move(
            pos=pos,
            tolerance=move_tolerance,
            pause_on_combat=pause_on_combat,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            ignore_destination_obstacles=True,
            log=log,
        ),
        _wait_until_player_stops_moving(log=log),
        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
        TargetNearestAndSendDialog(pos=pos, dialog_id=dialog_id, target_distance=target_distance, log=log, multi_account=multi_account),
        name="MoveAndDialog",
    )
    
def MoveAndTargetByModelID(
    modelID_or_encStr: int | str,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
) -> BehaviorTree:
    return _movement_with_runtime_pause(
        "MoveAndTargetByModelID",
        lambda resolved_pause: RoutinesBT.Movement.MoveAndTargetByModelID(
            modelID_or_encStr=modelID_or_encStr,
            pause_on_combat=resolved_pause,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            log=log,
        ),
        pause_on_combat=pause_on_combat,
    )


def MoveToModelID(
    modelID_or_encStr: int | str,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    log: bool = False,
    ignore_destination_obstacles: bool = False,
) -> BehaviorTree:
    return _movement_with_runtime_pause(
        "MoveToModelID",
        lambda resolved_pause: RoutinesBT.Movement._move_to_model_id(
            modelID_or_encStr=modelID_or_encStr,
            pause_on_combat=resolved_pause,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            ignore_destination_obstacles=ignore_destination_obstacles,
            log=log,
        ),
        pause_on_combat=pause_on_combat,
    )
    
def MoveAndAutoDialogByModelID(modelID_or_encStr: int | str, button_number: int = 0, flag_heroes_to_waypoint: bool = False, log: bool = False, multi_account: bool = False) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        MoveToModelID(modelID_or_encStr=modelID_or_encStr, flag_heroes_to_waypoint=flag_heroes_to_waypoint, ignore_destination_obstacles=True, log=log),
        _wait_until_player_stops_moving(log=log),
        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
        TargetAgentByModelIDAndAutoDialog(modelID_or_encStr=modelID_or_encStr, buttons=button_number, log=log, multi_account=multi_account),
        name="MoveAndAutoDialogByModelID",
    )

def MoveAndDialogByModelID(modelID_or_encStr: int | str, dialog_id: int | str, flag_heroes_to_waypoint: bool = False, log: bool = False, multi_account: bool = False) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        MoveToModelID(modelID_or_encStr=modelID_or_encStr, flag_heroes_to_waypoint=flag_heroes_to_waypoint, ignore_destination_obstacles=True, log=log),
        _wait_until_player_stops_moving(log=log),
        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
        TargetAgentByModelIDAndSendDialog(modelID_or_encStr=modelID_or_encStr, dialog_id=dialog_id, log=log, multi_account=multi_account),
        name="MoveAndDialogByModelID",
    )

def MoveAndInteractByModelID(modelID_or_encStr: int | str, target_distance: float = Range.Nearby.value, flag_heroes_to_waypoint: bool = False, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        MoveToModelID(modelID_or_encStr=modelID_or_encStr, flag_heroes_to_waypoint=flag_heroes_to_waypoint, ignore_destination_obstacles=True, log=log),
        _wait_until_player_stops_moving(log=log),
        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
        TargetAgentByModelIDAndInteract(modelID_or_encStr=modelID_or_encStr, log=log),
        name="MoveAndInteractByModelID",
    )
    


def FollowModel(
    modelID_or_encStr: int | str,
    follow_range: float = Range.Area.value,
    timeout_ms: int = 30000,
    repath_interval_ms: int = 500,
    repath_distance: float = 200.0,
    exit_condition: Callable[[], bool] | None = None,
    exit_by_area: tuple[tuple[float, float], float] | None = None,
    log: bool = False,
) -> BehaviorTree:
    from Py4GWCoreLib.AgentArray import AgentArray
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.Player import Player
    from Py4GWCoreLib.Py4GWcorelib import Console
    from Py4GWCoreLib.Py4GWcorelib import ConsoleLog
    from Py4GWCoreLib.Py4GWcorelib import Utils
    from Py4GWCoreLib.routines_src.Checks import Checks

    state = {
        "started_ms": None,
        "approach_started_ms": None,
        "last_move_ms": 0,
        "last_target_xy": None,
        "last_status": "",
    }

    def _trace(message: str, message_type=Console.MessageType.Info, log: bool = False) -> None:
        ConsoleLog("FollowModel", message, message_type, log=log)

    def _resolve_agent_id() -> int:
        if isinstance(modelID_or_encStr, str):
            for aid in AgentArray.GetAgentArray():
                if Agent.GetEncNameStrByID(aid, literal=True) == modelID_or_encStr:
                    return int(aid)
            return 0

        model_id = int(modelID_or_encStr)
        for aid in AgentArray.GetAgentArray():
            if Agent.GetModelID(aid) == model_id:
                return int(aid)
        return 0

    def _follow(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        now = int(Utils.GetBaseTimestamp())
        if state["started_ms"] is None:
            state["started_ms"] = now
            _trace(
                f"Starting follow for model {modelID_or_encStr} with range={float(follow_range):.1f}, timeout_ms={int(timeout_ms)}.",
                log=log
            )

        if exit_condition is not None and exit_condition():
            if state["last_status"] != "exit":
                _trace("Exit condition satisfied.", log=log)
                state["last_status"] = "exit"
            return BehaviorTree.NodeState.SUCCESS

        if exit_by_area is not None:
            exit_point, exit_range = exit_by_area
            player_xy = Player.GetXY()
            exit_distance = float(Utils.Distance(player_xy, exit_point))
            if exit_distance <= float(exit_range):
                if state["last_status"] != "exit_area":
                    _trace(
                        f"Exit-by-area satisfied at distance {exit_distance:.1f} from {exit_point} within range {float(exit_range):.1f}.",
                        log=log,
                    )
                    state["last_status"] = "exit_area"
                return BehaviorTree.NodeState.SUCCESS

        if not Checks.Map.MapValid():
            if state["last_status"] != "invalid_map":
                _trace("Map became invalid while following target.", Console.MessageType.Warning, log=True)
                state["last_status"] = "invalid_map"
            return BehaviorTree.NodeState.FAILURE

        if Checks.Player.IsCasting():
            if state["last_status"] != "casting":
                _trace("Pausing follow while player is casting.", log=log)
                state["last_status"] = "casting"
            return BehaviorTree.NodeState.RUNNING

        if Checks.Player.IsDead():
            if state["last_status"] != "dead":
                _trace("Pausing follow while player is dead.", log=log)
                state["last_status"] = "dead"
            return BehaviorTree.NodeState.RUNNING

        agent_id = _resolve_agent_id()
        if agent_id == 0:
            if state["last_status"] != "waiting_agent":
                _trace(f"Waiting for model {modelID_or_encStr} to resolve via AgentArray.GetAgentArray().", log=log)
                state["last_status"] = "waiting_agent"
            return BehaviorTree.NodeState.RUNNING

        target_xy = Agent.GetXY(agent_id)
        player_xy = Player.GetXY()
        distance = float(Utils.Distance(player_xy, target_xy))
        node.blackboard["follow_model_last_agent_id"] = agent_id
        node.blackboard["follow_model_last_distance"] = distance
        node.blackboard["follow_model_last_xy"] = target_xy

        if distance <= float(follow_range):
            if state["approach_started_ms"] is not None:
                state["approach_started_ms"] = None
                state["last_target_xy"] = None
                state["last_move_ms"] = 0
            if state["last_status"] != "within_range":
                _trace(
                    f"Tracking agent {agent_id} at distance {distance:.1f}; within follow range, waiting for movement.",
                    log=log
                )
                state["last_status"] = "within_range"
            return BehaviorTree.NodeState.RUNNING

        if timeout_ms > 0 and state["approach_started_ms"] is not None and now - int(state["approach_started_ms"]) >= int(timeout_ms):
            if state["last_status"] != "timeout":
                _trace("Timed out during current approach step.", Console.MessageType.Warning, log=True)
                state["last_status"] = "timeout"
            return BehaviorTree.NodeState.FAILURE

        last_target_xy = state["last_target_xy"]
        target_moved = (
            last_target_xy is None
            or float(Utils.Distance(last_target_xy, target_xy)) >= float(repath_distance)
        )
        repath_due = now - int(state["last_move_ms"]) >= int(max(50, repath_interval_ms))

        if target_moved or repath_due:
            if state["approach_started_ms"] is None:
                state["approach_started_ms"] = now
                _trace(
                    f"Starting new approach to agent {agent_id} at distance {distance:.1f}.",
                    log=log,
                )
            Player.Move(float(target_xy[0]), float(target_xy[1]))
            state["last_move_ms"] = now
            state["last_target_xy"] = target_xy
            _trace(f"Chasing agent {agent_id} at {target_xy}; distance={distance:.1f}.", log=log)
            state["last_status"] = "chasing"

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=f"FollowModel({modelID_or_encStr})",
            action_fn=_follow,
        )
    )
    
def MoveAndCraftItem(pos: PointOrPath, output_model_id: int,cost: int,trade_model_ids: list[int],quantity_list: list[int]) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        MoveAndInteract(pos=pos),
        _pause_heroai_for_action(
            RoutinesBT.Items.CraftItem(output_model_id=output_model_id,cost=cost,trade_model_ids=trade_model_ids,quantity_list=quantity_list,)
         ),
        name="MoveAndCraftItem",
     )
    
def MoveAndBuyMaterials(pos: PointOrPath, model_id: int, batches:int = 1, log: bool = False, aftercast_ms: int = 350) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        MoveAndInteract(pos=pos),
        _pause_heroai_for_action(
            RoutinesBT.Items.BuyMaterials(model_id=model_id, batches=batches, log=log, aftercast_ms=aftercast_ms)
        ),
        name="MoveAndBuyMaterials",
    )

def MoveAndBuyMerchantItem(pos: PointOrPath, model_id: int, quantity: int = 1, log: bool = False, aftercast_ms: int = 350) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        MoveAndInteract(pos=pos),
        _pause_heroai_for_action(
            RoutinesBT.Items.BuyMerchantItem(model_id=model_id, quantity=quantity, log=log, aftercast_ms=aftercast_ms)
        ),
        name="MoveAndBuyMerchantItem",
    )


#region ClearEnemies
def ClearEnemiesInArea(pos: PointOrPath, radius: float = Range.Spirit.value, allowed_alive_enemies: int = 0, log=False) -> BehaviorTree:
    point = _final_point(pos)
    return RoutinesBT.Agents.ClearEnemiesInArea(x=point.x,y=point.y,radius=radius,allowed_alive_enemies=allowed_alive_enemies,log=log)

def WaitForClearEnemiesInArea(x: float,y: float,radius: float = Range.Earshot.value,allowed_alive_enemies: int = 0,interact_interval_ms: int = 750,stable_clear_ms: int = 0,keep_player_near_center: bool = False,center_tolerance: float = 750.0,log: bool = False,) -> BehaviorTree:
    return RoutinesBT.Agents.WaitForClearEnemiesInArea(x=x,y=y,radius=radius,allowed_alive_enemies=allowed_alive_enemies,interact_interval_ms=interact_interval_ms,stable_clear_ms=stable_clear_ms,keep_player_near_center=keep_player_near_center,center_tolerance=center_tolerance,log=log,)     

#region Items
def IsItemInInventoryBags(modelID_or_encStr: int | str) -> BehaviorTree:
    return RoutinesBT.Items.IsItemInInventoryBags(modelID_or_encStr=modelID_or_encStr)

def IsItemEquipped(modelID_or_encStr: int | str) -> BehaviorTree:
    return RoutinesBT.Items.IsItemEquipped(modelID_or_encStr=modelID_or_encStr)

def EquipItemByModelID(modelID_or_encStr: int | str, aftercast_ms: int = 250, log: bool = False) -> BehaviorTree:
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib import GLOBAL_CACHE
    from Py4GWCoreLib.py4gwcorelib_src.Console import Console
    from Py4GWCoreLib.py4gwcorelib_src.Console import ConsoleLog
    verify_aftercast_ms = max(250, int(aftercast_ms))

    def _is_item_equipped() -> BehaviorTree.NodeState:
        resolved_model_id = (
            Agent.GetModelIDByEncString(modelID_or_encStr)
            if isinstance(modelID_or_encStr, str)
            else int(modelID_or_encStr)
        )
        equipped_count = GLOBAL_CACHE.Inventory.GetModelCountInEquipped(resolved_model_id)
        inventory_count = GLOBAL_CACHE.Inventory.GetModelCount(resolved_model_id)
        ConsoleLog(
            "EquipItemByModelID",
            (
                f"Verify model {resolved_model_id}: "
                f"inventory_count={inventory_count}, equipped_count={equipped_count}."
            ),
            Console.MessageType.Info,
            log=log,
        )
        return (
            BehaviorTree.NodeState.SUCCESS
            if GLOBAL_CACHE.Inventory.GetModelCountInEquipped(resolved_model_id) > 0
            else BehaviorTree.NodeState.RUNNING
        )

    return BehaviorTree(
        BehaviorTree.SelectorNode(
            name=f"Equip Weapon {modelID_or_encStr}",
            children=[
                IsItemEquipped(modelID_or_encStr),
                BehaviorTree.SequenceNode(
                    name=f"EquipAndVerify {modelID_or_encStr}",
                    children=[
                        RoutinesBT.Items.EquipItemByModelID(
                            modelID_or_encStr=modelID_or_encStr,
                            aftercast_ms=aftercast_ms,
                            log=log,
                        ),
                        BehaviorTree.WaitUntilNode(
                            name=f"WaitUntilEquipped({modelID_or_encStr})",
                            condition_fn=_is_item_equipped,
                            throttle_interval_ms=100,
                            timeout_ms=verify_aftercast_ms + 1250,
                        ),
                    ],
                ),
            ],
        )
    )

def EquipInventoryBag(modelID_or_encStr: int | str,target_bag: int,timeout_ms: int = 2500,poll_interval_ms: int = 125,log: bool = False,) -> BehaviorTree:
    return RoutinesBT.Items.EquipInventoryBag(modelID_or_encStr=modelID_or_encStr,target_bag=target_bag,timeout_ms=timeout_ms,poll_interval_ms=poll_interval_ms,log=log,)

def DestroyItems(model_ids: list[int], log: bool = False, aftercast_ms: int = 75) -> BehaviorTree:
    return RoutinesBT.Items.DestroyItems(model_ids=model_ids,log=log,aftercast_ms=aftercast_ms,)
    
def DestroyBonusItems(exclude_list: list[int] = [], log: bool = False, aftercast_ms: int = 75) -> BehaviorTree:
    return RoutinesBT.Items.DestroyBonusItems(exclude_list=exclude_list,log=log,aftercast_ms=aftercast_ms,)
    
def SpawnBonusItems(log: bool = False, spawn_settle_ms: int = 50) -> BehaviorTree:
    return RoutinesBT.Items.SpawnBonusItems(log=log, aftercast_ms=spawn_settle_ms)

def SpawnAndDestroyBonusItems(exclude_list: list[int] = [], log: bool = False) -> BehaviorTree:
    return RoutinesBT.Items.SpawnAndDestroyBonusItems(exclude_list=exclude_list,log=log,)

def AddModelToLootWhitelist(model_id: int) -> BehaviorTree:
    return RoutinesBT.Items.AddModelToLootWhitelist(model_id=model_id,)

def LootItems(distance: float = Range.Earshot.value, timeout_ms: int = 10000) -> BehaviorTree:
    return RoutinesBT.Items.LootItems(distance=distance,timeout_ms=timeout_ms,)

def RestockItems(model_id: int, desired_quantity: int, allow_missing: bool = False) -> BehaviorTree:
    return RoutinesBT.Items.RestockItems(
        model_id=model_id,
        desired_quantity=desired_quantity,
        allow_missing=allow_missing,
    )

def RestockItemsFromList(items: SequenceABC[tuple[int, int]], allow_missing: bool = False) -> BehaviorTree:
    return RoutinesBT.Items.RestockItemsFromList(
        items=items,
        allow_missing=allow_missing,
    )

def HasItemQuantity(model_id: int, quantity: int) -> BehaviorTree:
    return RoutinesBT.Items.HasItemQuantity(model_id=model_id, quantity=quantity)

def DepositModelToStorage(model_id: int, aftercast_ms: int = 150) -> BehaviorTree:
    return RoutinesBT.Items.DepositModelToStorage(model_id=model_id,aftercast_ms=aftercast_ms,)

def DepositGoldKeep(gold_amount_to_leave_on_character: int = 0, aftercast_ms: int = 150) -> BehaviorTree:
    return RoutinesBT.Items.DepositGoldKeep(gold_amount_to_leave_on_character=gold_amount_to_leave_on_character,aftercast_ms=aftercast_ms,)

def EqualizeGold(target_gold: int, deposit_all: bool = True, log: bool = False, aftercast_ms: int = 150) -> BehaviorTree:
    return RoutinesBT.Items.EqualizeGold(
        target_gold=target_gold,
        deposit_all=deposit_all,
        log=log,
        aftercast_ms=aftercast_ms,
    )

def BuyMaterial(model_id: int, rare_trader: bool = False, log: bool = False, aftercast_ms: int = 125) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.BuyMaterial(
            model_id=model_id,
            rare_trader=rare_trader,
            log=log,
            aftercast_ms=aftercast_ms,
        )
    )

def BuyMaterials(
    model_id: int,
    batches: int = 1,
    rare_trader: bool = False,
    log: bool = False,
    aftercast_ms: int = 125,
) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.BuyMaterials(
            model_id=model_id,
            batches=batches,
            rare_trader=rare_trader,
            log=log,
            aftercast_ms=aftercast_ms,
        )
    )

def BuyMaterialsFromList(
    materials: list[tuple[int, int]],
    rare_trader: bool = False,
    log: bool = False,
    aftercast_ms: int = 125,
) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.BuyMaterialsFromList(
            materials=materials,
            rare_trader=rare_trader,
            log=log,
            aftercast_ms=aftercast_ms,
        )
    )

def BuyMerchantItem(model_id: int, quantity: int = 1, log: bool = False, aftercast_ms: int = 350) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.BuyMerchantItem(
            model_id=model_id,
            quantity=quantity,
            log=log,
            aftercast_ms=aftercast_ms,
        )
    )

def ExchangeCollectorItem(output_model_id: int,trade_model_ids: list[int],quantity_list: list[int],cost: int = 0,aftercast_ms: int = 150,) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.ExchangeCollectorItem(output_model_id=output_model_id,trade_model_ids=trade_model_ids,quantity_list=quantity_list,cost=cost,aftercast_ms=aftercast_ms,)    
    )

def CraftItem(output_model_id: int,cost: int,trade_model_ids: list[int],quantity_list: list[int],aftercast_ms: int = 350,) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.CraftItem(output_model_id=output_model_id,cost=cost,trade_model_ids=trade_model_ids,quantity_list=quantity_list,aftercast_ms=aftercast_ms,)
    )
     
def NeedsInventoryCleanup(exclude_models: list[int] | None = None) -> BehaviorTree:
    return RoutinesBT.Items.NeedsInventoryCleanup(exclude_models=exclude_models)

def SellInventoryItems(exclude_models: list[int] | None = None,log: bool = False,) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.SellInventoryItems(exclude_models=exclude_models,log=log,)
    ) 
    
def DestroyZeroValueItems(exclude_models: list[int] | None = None,log: bool = False,aftercast_ms: int = 100,) -> BehaviorTree:
    return RoutinesBT.Items.DestroyZeroValueItems(exclude_models=exclude_models,log=log,aftercast_ms=aftercast_ms,)

def CustomizeWeapon(
        frame_label: str = "Merchant.CustomizeWeaponButton",
        aftercast_ms: int = 500,
    ) -> BehaviorTree:
    return _pause_heroai_for_action(
        RoutinesBT.Items.CustomizeWeapon(frame_label=frame_label,aftercast_ms=aftercast_ms,)
    )

#region skills
def LoadSkillbar(template: str, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Skills.LoadSkillbar(template=template,log=log,)

def LoadSkillbarFromMap(
    profession_level_skillbars: Mapping[str, SequenceABC[tuple[int | None, str]]],
    default_template: str = "",
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Skills.LoadSkillbarFromMap(
        profession_level_skillbars=profession_level_skillbars,
        default_template=default_template,
        log=log,
    )

def LoadHeroSkillbar(hero_index: int, template: str, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Skills.LoadHeroSkillbar(hero_index=hero_index,template=template,log=log,)

def CastSkillID(skill_id: int,
                target_agent_id: int = 0,
                extra_condition: bool = True,
                aftercast_delay_ms: int = 50,
                log: bool = False
) -> BehaviorTree:
    return RoutinesBT.Skills.CastSkillID(
        skill_id=skill_id,
        target_agent_id=target_agent_id,
        extra_condition=extra_condition,
        aftercast_delay=aftercast_delay_ms,
        log=log,
    )
RoutinesBT.Skills.CastSkillID

#region Party
def ToggleHeroPanel() -> BehaviorTree:
    return PressKeybind(Key.H.value)

def ToggleSkillsAndAttributes() -> BehaviorTree:
    return PressKeybind(ControlAction.ControlAction_OpenSkillsAndAttributes.value)

def PressEsc() -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="PressEsc",
            children=[
                Wait(duration_ms=250, log=False),
                PressKeybind(Key.Escape.value),
            ],
        )
    )


def LeaveParty() -> BehaviorTree:
    def _log_disbanding_if_needed(_node: BehaviorTree.Node) -> BehaviorTree:
        from Py4GWCoreLib import Party

        if Party.IsPartyLoaded() and int(Party.GetPlayerCount() or 0) > 1:
            return LogMessage(message="disbanding")
        return BehaviorTree(
            BehaviorTree.SucceederNode(name="SkipDisbandingLog")
        )

    return RoutinesBT.Composite.Sequence(
        BehaviorTree.SubtreeNode(
            name="LogDisbandingIfNeeded",
            subtree_fn=_log_disbanding_if_needed,
        ),
        RoutinesBT.Multibox.KickAllAccounts(
            timeout_ms=15000,
            poll_interval_ms=100,
            log=False,
            aftercast_ms=250,
        ),
        RoutinesBT.Party.LeaveParty(aftercast_ms=600,),
        name="LeaveParty",
    )


def Resign(
    wait_for_map_load: bool = False,
    target_map_id: int | None = None,
    target_map_name: str | None = None,
    multi_account: bool = False,
    timeout_ms: int = 30000,
    poll_interval_ms: int = 100,
    aftercast_ms: int = 250,
    log: bool = False,
) -> BehaviorTree:
    def _set_wipe_recovery_suppressed(value: bool) -> BehaviorTree:
        def _set(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            node.blackboard['party_wipe_recovery_suppressed'] = bool(value)
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name='SuppressPartyWipeRecovery' if value else 'UnsuppressPartyWipeRecovery',
                action_fn=_set,
                aftercast_ms=0,
            )
        )

    resign_steps: list[BehaviorTree | BehaviorTree.Node] = []
    if multi_account:
        resign_steps.append(
            RoutinesBT.Multibox.ResignAllAccounts(
                refs_blackboard_key='__resign_message_refs',
                timeout_ms=timeout_ms,
                poll_interval_ms=poll_interval_ms,
                log=log,
                aftercast_ms=aftercast_ms,
            )
        )
    resign_steps.append(
        RoutinesBT.Shared.SendAndWait(
            command=SharedCommandType.Resign,
            include_self=True,
            refs_blackboard_key='__self_resign_message_refs',
            timeout_ms=timeout_ms,
            poll_interval_ms=poll_interval_ms,
            log=log,
            aftercast_ms=aftercast_ms,
        )
    )
    if wait_for_map_load:
        resign_steps.append(
            WaitForMapLoad(
                map_id=0 if target_map_id is None else int(target_map_id),
                timeout_ms=timeout_ms,
                map_name='' if target_map_name is None else str(target_map_name),
            )
        )

    # The suppression flag must be released on failure too: a failed resign
    # that left it set would silence PartyWipeRecoveryService for every later
    # run until the planner restarted, so a real wipe went unhandled.
    return Sequence(
        name="Resign",
        children=[
            LogMessage(message="Resign initiated"),
            _set_wipe_recovery_suppressed(True),
            Selector(
                name="ResignOrReleaseSuppression",
                children=[
                    Sequence(name="ResignSteps", children=resign_steps),
                    Sequence(
                        name="ResignFailed",
                        children=[
                            _set_wipe_recovery_suppressed(False),
                            LogMessage(message="Resign failed; party wipe recovery re-enabled"),
                            Failer(name="ResignFailed"),
                        ],
                    ),
                ],
            ),
            _set_wipe_recovery_suppressed(False),
            LogMessage(message="Resign completed"),
        ],
    )

def _flag_heroai_accounts_by_party_position(
    party_positions: list[int] | None,
    x: float,
    y: float,
    *,
    flag_all: bool = False,
    aftercast_ms: int = 125,
) -> BehaviorTree:
    resolved_positions = [int(pos) for pos in (party_positions or []) if int(pos) >= 0]

    def _apply_flag(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        from Py4GWCoreLib import GLOBAL_CACHE, Agent, Party

        party_id = int(GLOBAL_CACHE.Party.GetPartyID() or 0)
        leader_id = int(GLOBAL_CACHE.Party.GetPartyLeaderID() or 0)
        facing_angle = float(Agent.GetRotationAngle(leader_id) if leader_id > 0 else 0.0)

        if flag_all:
            leader_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsByPartyNumber(0)
            if leader_options is not None:
                leader_options.AllFlag.x = float(x)
                leader_options.AllFlag.y = float(y)
                leader_options.IsFlagged = True
                leader_options.FlagFacingAngle = facing_angle
            return BehaviorTree.NodeState.SUCCESS

        target_positions = set(resolved_positions)
        if not target_positions:
            return BehaviorTree.NodeState.SUCCESS

        for account, options in GLOBAL_CACHE.ShMem.GetAllActiveAccountHeroAIPairs(sort_results=False):
            if (
                not account
                or options is None
                or not account.IsSlotActive
                or account.IsHero
                or int(account.AgentPartyData.PartyID or 0) != party_id
            ):
                continue

            party_position = int(account.AgentPartyData.PartyPosition or -1)
            if party_position not in target_positions:
                continue

            options.FlagPos.x = float(x)
            options.FlagPos.y = float(y)
            options.IsFlagged = True
            options.FlagFacingAngle = facing_angle

        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name="FlagHeroAIAccounts",
            action_fn=_apply_flag,
            aftercast_ms=max(0, int(aftercast_ms)),
        )
    )


def _unflag_heroai_accounts(*, aftercast_ms: int = 125) -> BehaviorTree:
    def _clear_flags(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        from Py4GWCoreLib import GLOBAL_CACHE

        party_id = int(GLOBAL_CACHE.Party.GetPartyID() or 0)
        for account, options in GLOBAL_CACHE.ShMem.GetAllActiveAccountHeroAIPairs(sort_results=False):
            if (
                not account
                or options is None
                or not account.IsSlotActive
                or int(account.AgentPartyData.PartyID or 0) != party_id
            ):
                continue

            options.IsFlagged = False
            options.FlagPos.x = 0.0
            options.FlagPos.y = 0.0
            options.AllFlag.x = 0.0
            options.AllFlag.y = 0.0
            options.FlagFacingAngle = 0.0

        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name="UnflagHeroAIAccounts",
            action_fn=_clear_flags,
            aftercast_ms=max(0, int(aftercast_ms)),
        )
    )


def FlagHero(hero_position: int, x: float, y: float) -> BehaviorTree:
    resolved_position = int(hero_position)

    def _subtree(_node: BehaviorTree.Node) -> BehaviorTree:
        from Py4GWCoreLib import GLOBAL_CACHE

        hero_count = int(GLOBAL_CACHE.Party.GetHeroCount() or 0)
        if 0 < resolved_position <= hero_count:
            return RoutinesBT.Party.FlagHero(hero_position=resolved_position, x=x, y=y)
        return _flag_heroai_accounts_by_party_position([resolved_position], x, y)

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name="FlagHeroOrAccount",
            subtree_fn=_subtree,
        )
    )


def FlagAllHeroes(x: float, y: float) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        RoutinesBT.Party.FlagAllHeroes(x=x, y=y),
        _flag_heroai_accounts_by_party_position(None, x, y, flag_all=True),
        name="FlagAllHeroes",
    )


def FlagHeroesFromList(hero_positions: list[int | str] | None, x: float, y: float, flag_all: bool = False) -> BehaviorTree:
    if flag_all:
        return FlagAllHeroes(x=x, y=y)

    raw_positions = list(hero_positions or [])

    def _subtree(_node: BehaviorTree.Node) -> BehaviorTree:
        from Py4GWCoreLib import GLOBAL_CACHE

        hero_count = int(GLOBAL_CACHE.Party.GetHeroCount() or 0)
        resolved_positions: list[int] = []
        for value in raw_positions:
            try:
                resolved = int(value)
            except Exception:
                continue
            if resolved > 0 and resolved not in resolved_positions:
                resolved_positions.append(resolved)

        hero_positions_only = [pos for pos in resolved_positions if pos <= hero_count]
        account_positions_only = [pos for pos in resolved_positions if pos > hero_count]

        children: list[BehaviorTree | BehaviorTree.Node] = [
            RoutinesBT.Party.FlagHero(hero_position=pos, x=x, y=y)
            for pos in hero_positions_only
        ]
        if account_positions_only:
            children.append(_flag_heroai_accounts_by_party_position(account_positions_only, x, y))

        if not children:
            return BehaviorTree(BehaviorTree.SucceederNode(name="FlagHeroesFromListEmpty"))

        return RoutinesBT.Composite.Sequence(
            *children,
            name="FlagHeroesFromList",
        )

    return BehaviorTree(
        BehaviorTree.SubtreeNode(
            name="FlagHeroesOrAccountsFromList",
            subtree_fn=_subtree,
        )
    )


def UnflagAllHeroes(log: bool = False, aftercast_ms: int = 125) -> BehaviorTree:
    return RoutinesBT.Composite.Sequence(
        RoutinesBT.Party.UnflagAllHeroes(log=log, aftercast_ms=aftercast_ms),
        _unflag_heroai_accounts(aftercast_ms=aftercast_ms),
        name="UnflagAllHeroes",
    )

def DropBundle(log: bool = False) -> BehaviorTree:
    return RoutinesBT.Party.DropBundle(log=log)

def WaitForActiveQuest(quest_id: int, timeout_ms: int = 1500, throttle_interval_ms: int = 150) -> BehaviorTree:
    return RoutinesBT.Party.WaitForActiveQuest(quest_id=quest_id,timeout_ms=timeout_ms,throttle_interval_ms=throttle_interval_ms,)

def WaitForQuestCleared(quest_id: int, timeout_ms: int = 1500, throttle_interval_ms: int = 150) -> BehaviorTree:
    return RoutinesBT.Party.WaitForActiveQuestCleared(quest_id=quest_id,timeout_ms=timeout_ms,throttle_interval_ms=throttle_interval_ms,)

def WaitForQuestState(quest_id: int,state: str,timeout_ms: int = 10000,throttle_interval_ms: int = 250,log: bool = False,) -> BehaviorTree:
    return RoutinesBT.Party.WaitForQuestState(quest_id=quest_id,state=state,timeout_ms=timeout_ms,throttle_interval_ms=throttle_interval_ms,log=log,)

def AbandonQuest(quest_id: int,multi_account: bool = False,include_self: bool = True,timeout_ms: int = 10_000,aftercast_ms: int = 250,log: bool = False,) -> BehaviorTree:
    return RoutinesBT.Party.AbandonQuest(quest_id=quest_id,multi_account=multi_account,include_self=include_self,timeout_ms=timeout_ms,aftercast_ms=aftercast_ms,log=log,)


def LogoutToCharacterSelect() -> BehaviorTree:
    return RoutinesBT.Player.LogoutToCharacterSelect()


def SummonAccountByEmail(
    account_email: str,
    timeout_ms: int = 15000,
    poll_interval_ms: int = 100,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Multibox.SummonAccountByEmail(
        account_email=account_email,
        timeout_ms=timeout_ms,
        poll_interval_ms=poll_interval_ms,
        log=log,
    )


def InviteAccountByEmail(
    account_email: str,
    timeout_ms: int = 15000,
    poll_interval_ms: int = 100,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Multibox.InviteAccountByEmail(
        account_email=account_email,
        timeout_ms=timeout_ms,
        poll_interval_ms=poll_interval_ms,
        log=log,
    )



def CreateParty(
    hero_ids: list[int] | None = None,
    henchman_ids: list[int] | None = None,
    multibox_invite: bool = False,
    timeout_ms: int = 15000,
    poll_interval_ms: int = 100,
    aftercast_ms: int = 250,
    log: bool = False,
) -> BehaviorTree:
    hero_ids = list(hero_ids or [])
    henchman_ids = list(henchman_ids or [])

    def _conditional_log_subtree(
        name: str,
        message: str,
        predicate: Callable[[], bool],
    ) -> BehaviorTree.Node:
        def _subtree(_node: BehaviorTree.Node) -> BehaviorTree:
            if predicate():
                return LogMessage(message=message)
            return BehaviorTree(BehaviorTree.SucceederNode(name=f"Skip{name}"))

        return BehaviorTree.SubtreeNode(
            name=name,
            subtree_fn=_subtree,
        )

    def _conditional_tree_subtree(
        name: str,
        predicate: Callable[[], bool],
        tree_factory: Callable[[], BehaviorTree | BehaviorTree.Node],
    ) -> BehaviorTree.Node:
        def _subtree(_node: BehaviorTree.Node) -> BehaviorTree:
            if predicate():
                return BehaviorTree(Node(tree_factory()))
            return BehaviorTree(BehaviorTree.SucceederNode(name=f"Skip{name}"))

        return BehaviorTree.SubtreeNode(
            name=name,
            subtree_fn=_subtree,
        )

    def _need_summon_accounts() -> bool:
        from Py4GWCoreLib.routines_src.behaviourtrees_src.shared import _account_emails_not_on_same_map_as_local
        return len(_account_emails_not_on_same_map_as_local()) > 0

    def _need_invite_accounts() -> bool:
        from Py4GWCoreLib.routines_src.behaviourtrees_src.shared import _account_emails_on_same_map_as_local
        return len(_account_emails_on_same_map_as_local(include_self=True)) > 1

    children: list[BehaviorTree | BehaviorTree.Node] = [LeaveParty()]
    if multibox_invite:
        children.append(_conditional_log_subtree("LogSummoningAccountsIfNeeded", "summoning accounts", _need_summon_accounts))
        children.append(_conditional_tree_subtree(
            "SummonAllAccountsIfNeeded",
            _need_summon_accounts,
            lambda: RoutinesBT.Multibox.SummonAllAccounts(
                timeout_ms=timeout_ms,
                poll_interval_ms=poll_interval_ms,
                log=log,
            ),
        ))
        children.append(_conditional_tree_subtree(
            "WaitAfterSummonIfNeeded",
            _need_summon_accounts,
            lambda: RoutinesBT.Player.Wait(duration_ms=1000, log=log),
        ))
        children.append(_conditional_log_subtree("LogInvitingAccountsIfNeeded", "invitng accoutns", _need_invite_accounts))
        children.append(_conditional_tree_subtree(
            "InviteAllAccountsIfNeeded",
            _need_invite_accounts,
            lambda: RoutinesBT.Multibox.InviteAllAccounts(
                timeout_ms=timeout_ms,
                poll_interval_ms=poll_interval_ms,
                log=log,
                aftercast_ms=aftercast_ms,
            ),
        ))
    if hero_ids or henchman_ids:
        children.append(LogMessage(
            message=f"loading party heroes={hero_ids}, henchmen={henchman_ids}"
        ))
        children.append(RoutinesBT.Party.LoadParty(
            hero_ids=hero_ids,
            henchman_ids=henchman_ids,
            log=log,
            aftercast_ms=aftercast_ms,
        ))

    if not children:
        return Succeeder(name="CreatePartyEmpty",)

    return RoutinesBT.Composite.Sequence(
        *children,
        name="CreateParty",
    )

    
#region blackboard

def StoreProfessionNames() -> BehaviorTree:
    return RoutinesBT.Player.StoreProfessionNames()

def SaveBlackboardValue(key: str, value, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Player.SaveBlackboardValue(
        key=key,
        value=value,
        log=log,
    )

def LoadBlackboardValue(
    source_key: str,
    target_key: str = "result",
    fail_if_missing: bool = True,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Player.LoadBlackboardValue(
        source_key=source_key,
        target_key=target_key,
        fail_if_missing=fail_if_missing,
        log=log,
    )

def HasBlackboardValue(key: str, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Player.HasBlackboardValue(
        key=key,
        log=log,
    )

def BlackboardValueEquals(key: str, value, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Player.BlackboardValueEquals(
        key=key,
        value=value,
        log=log,
    )

def ClearBlackboardValue(key: str, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Player.ClearBlackboardValue(
        key=key,
        log=log,
    )

def StoreRerollContext(
        character_name_key: str = "reroll_character_name",
        profession_key: str = "reroll_primary_profession",
        campaign_key: str = "reroll_campaign",
        campaign_name: str = "Nightfall",
        fallback_profession: str = "Warrior",
    ) -> BehaviorTree:
    return RoutinesBT.Player.StoreRerollContext(
        character_name_key=character_name_key,
        profession_key=profession_key,
        campaign_key=campaign_key,
        campaign_name=campaign_name,
        fallback_profession=fallback_profession,
    )


#region misc
#helpers
def PressKeybind(keybind_index: int, duration_ms: int = 75, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Keybinds.PressKeybind(
        keybind_index=keybind_index,
        duration_ms=duration_ms,
        log=log,
    )
    
def SendChatMessage(message: str, channel: str = "say", log: bool = False) -> BehaviorTree:
    return RoutinesBT.Player.SendChatMessage(message=message, channel=channel, log=log,)

def SendChatCommand(command: str, log: bool = False) -> BehaviorTree:
    return RoutinesBT.Player.SendChatCommand(command=command, log=log,)

def SetPlayerStatus(
    status: PlayerStatus | int | str,
    log: bool = False,
    aftercast_ms: int = 250,
    verify: bool = True,
    timeout_ms: int = 3000,
) -> BehaviorTree:
    return RoutinesBT.Player.SetPlayerStatus(
        status=status,
        log=log,
        aftercast_ms=aftercast_ms,
        verify=verify,
        timeout_ms=timeout_ms,
    )

def ClickWindowFrame(frame_name: str, aftercast_ms: int = 250) -> BehaviorTree:
    return RoutinesBT.Player.ClickWindowFrame(frame_name=frame_name,aftercast_ms=aftercast_ms,)

def CancelSkillRewardWindow() -> BehaviorTree:
    return RoutinesBT.Player.CancelSkillRewardWindow(aftercast_ms=1000,)

def ResetActionQueues() -> BehaviorTree:
    return RoutinesBT.Player.ResetActionQueues()

def TypeTextFromBlackboard(key: str,delay_ms: int = 50,name: str = "TypeTextFromBlackboard",) -> BehaviorTree:
    return RoutinesBT.Player.TypeTextFromBlackboard(key=key,delay_ms=delay_ms,name=name,)

def PasteTextFromBlackboard(key: str,name: str = "PasteTextFromBlackboard",) -> BehaviorTree:
    return RoutinesBT.Player.PasteTextFromBlackboard(key=key,name=name,)

def PressRightArrowTimes(count_key: str,delay_ms: int = 500,name: str = "PressRightArrowTimes",) -> BehaviorTree:
    return RoutinesBT.Player.PressRightArrowTimes(count_key=count_key,delay_ms=delay_ms,name=name,)

def StoreCampaignArrowCount(campaign_key: str = "reroll_campaign",count_key: str = "reroll_campaign_arrow_count",) -> BehaviorTree:
    return RoutinesBT.Player.StoreCampaignArrowCount(campaign_key=campaign_key,count_key=count_key,)

def StoreProfessionArrowCount(profession_key: str = "reroll_primary_profession",count_key: str = "reroll_profession_arrow_count",) -> BehaviorTree:
    return RoutinesBT.Player.StoreProfessionArrowCount(profession_key=profession_key,count_key=count_key,)

def ResolveRerollNewCharacterName(character_name_key: str = "reroll_character_name",new_character_name_key: str = "reroll_character_name",) -> BehaviorTree:
    return RoutinesBT.Player.ResolveRerollNewCharacterName(character_name_key=character_name_key,new_character_name_key=new_character_name_key,)

def DeleteCharacterFromBlackboard(character_name_key: str = "reroll_character_name",timeout_ms: int = 45000,) -> BehaviorTree:
    return RoutinesBT.Player.DeleteCharacterFromBlackboard(character_name_key=character_name_key,timeout_ms=timeout_ms,)

def CreateCharacterFromBlackboard(character_name_key: str = "reroll_new_character_name",campaign_key: str = "reroll_campaign",profession_key: str = "reroll_primary_profession",timeout_ms: int = 60000,) -> BehaviorTree:
    return RoutinesBT.Player.CreateCharacterFromBlackboard(character_name_key=character_name_key,campaign_key=campaign_key,profession_key=profession_key,timeout_ms=timeout_ms,)


#region compositeRoutines

class Questmode():
    Accept = "accept"
    Complete = "complete"
    Step = "step"
    Skip = "skip"


@dataclass(frozen=True)
class QuestMarkerTarget:
    quest_id: int
    map_id: int
    x: float
    y: float


_QUEST_MARKER_POLL_INTERVAL_MS = 250.0
_QUEST_MARKER_REFRESH_GRACE_MS = 300.0
_QUEST_MARKER_COORD_EPSILON = 0.5
_QUEST_MAP_SETTLE_MS = 1_500.0
_QUEST_MOVE_RETRY_BACKOFF_MS = 500.0
_QUEST_MOVE_RETRY_WINDOW_MS = 10_000.0


def _normalize_quest_marker_coords(marker_x: Any, marker_y: Any) -> tuple[float, float] | None:
    try:
        x = float(marker_x)
        y = float(marker_y)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(x) or not math.isfinite(y):
        return None
    if (x == 0.0 and y == 0.0) or x == 2147483648.0 or y == 2147483648.0:
        return None
    if x > 2147483647.0:
        x -= 4294967296.0
    if y > 2147483647.0:
        y -= 4294967296.0
    return x, y


def GetQuestMarker(quest_id: int | None = None) -> QuestMarkerTarget | None:
    """Return the active or requested quest's marker for the current map."""
    from Py4GWCoreLib.Map import Map
    from Py4GWCoreLib.Quest import Quest

    try:
        qid = int(Quest.GetActiveQuest() or 0) if quest_id is None else int(quest_id)
        if qid <= 0:
            return None
        data = Quest.GetQuestData(qid)
        if data is None:
            return None
        coords = _normalize_quest_marker_coords(
            getattr(data, "marker_x", None),
            getattr(data, "marker_y", None),
        )
        if coords is None:
            return None
        map_id = int(Map.GetMapID() or 0)
        if map_id <= 0:
            return None
        return QuestMarkerTarget(qid, map_id, coords[0], coords[1])
    except Exception:
        return None


class _QuestMarkerNavigator:
    """State machine behind MoveToQuestMarker; dependencies are injected for offline tests."""

    def __init__(
        self,
        *,
        requested_quest_id: int | None,
        tolerance: float,
        max_map_hops: int,
        marker_timeout_ms: int,
        arrival_settle_ms: int,
        log: bool,
        resolve_quest_id: Callable[[], int],
        is_completed: Callable[[int], bool],
        read_marker: Callable[[int], QuestMarkerTarget | None],
        get_destination_map_id: Callable[[int], int],
        maps_match: Callable[[int, int], bool],
        request_update: Callable[[int], object],
        map_ready: Callable[[], bool],
        get_map_id: Callable[[], int],
        move_builder: Callable[[QuestMarkerTarget], BehaviorTree],
        now_ms: Callable[[], float],
    ) -> None:
        self._requested_quest_id = requested_quest_id
        self._max_map_hops = int(max_map_hops)
        self._marker_timeout_ms = float(marker_timeout_ms)
        self._arrival_settle_ms = float(arrival_settle_ms)
        self._log_enabled = bool(log)
        self._resolve_quest_id = resolve_quest_id
        self._is_completed = is_completed
        self._read_marker = read_marker
        self._get_destination_map_id = get_destination_map_id
        self._maps_match = maps_match
        self._request_update = request_update
        self._map_ready = map_ready
        self._get_map_id = get_map_id
        self._move_builder = move_builder
        self._now_ms = now_ms
        self.reset()

    def reset(self) -> None:
        old_child = getattr(self, "_child", None)
        if old_child is not None:
            old_child.reset()
        self._terminal: BehaviorTree.NodeState | None = None
        self._started_ms: float | None = None
        self._quest_id = 0
        self._map_id = 0
        self._state = "new"
        self._marker: QuestMarkerTarget | None = None
        self._child: BehaviorTree | None = None
        self._wait_started_ms = 0.0
        self._refresh_ready_at_ms = 0.0
        self._move_ready_at_ms = 0.0
        self._move_retry_started_ms: float | None = None
        self._move_retry_at_ms = 0.0
        self._move_retry_count = 0
        self._arrived_ms = 0.0
        self._last_poll_ms: float | None = None
        self._hops = 0

    def _log(self, message: str, warning: bool = False) -> None:
        if not self._log_enabled:
            return
        message_type = PySystem.Console.MessageType.Warning if warning else PySystem.Console.MessageType.Info
        PySystem.Console.Log("MoveToQuestMarker", message, message_type)

    def _publish(self, blackboard: dict, status: str) -> None:
        blackboard["quest_marker_quest_id"] = self._quest_id
        blackboard["quest_marker_map_id"] = self._map_id
        blackboard["quest_marker_x"] = self._marker.x if self._marker is not None else None
        blackboard["quest_marker_y"] = self._marker.y if self._marker is not None else None
        blackboard["quest_marker_hops"] = self._hops
        blackboard["quest_marker_move_retries"] = self._move_retry_count
        blackboard["quest_marker_status"] = status

    def _finish(self, blackboard: dict, state: BehaviorTree.NodeState, status: str, warning: bool = False) -> BehaviorTree.NodeState:
        self._terminal = state
        self._publish(blackboard, status)
        self._log(f"finished with {status} on map {self._map_id} after {self._hops} map hop(s).", warning)
        return state

    def _completed(self) -> bool:
        try:
            return bool(self._is_completed(self._quest_id))
        except Exception:
            return False

    def _request(self, blackboard: dict) -> None:
        try:
            self._request_update(self._quest_id)
        except Exception as exc:
            self._log(f"marker update request failed: {exc!r}", True)
            blackboard["quest_marker_request_error"] = repr(exc)

    def _drop_child(self) -> None:
        if self._child is not None:
            self._child.reset()
            self._child = None

    def _install_marker(self, blackboard: dict, target: QuestMarkerTarget) -> None:
        self._drop_child()
        self._marker = target
        self._move_retry_started_ms = None
        self._move_retry_at_ms = 0.0
        self._move_retry_count = 0
        self._child = self._move_builder(target)
        self._publish(blackboard, "moving")
        self._log(f"moving on map {target.map_id} to ({target.x:.1f}, {target.y:.1f}).")

    def _read_current_marker(self, now: float) -> QuestMarkerTarget | None:
        if now < self._refresh_ready_at_ms:
            return None
        if self._last_poll_ms is not None and now - self._last_poll_ms < _QUEST_MARKER_POLL_INTERVAL_MS:
            return None
        self._last_poll_ms = now
        try:
            target = self._read_marker(self._quest_id)
        except Exception:
            return None
        if target is None or int(target.quest_id) != self._quest_id or int(target.map_id) != self._map_id:
            return None
        coords = _normalize_quest_marker_coords(target.x, target.y)
        if coords is None:
            return None
        return QuestMarkerTarget(self._quest_id, self._map_id, coords[0], coords[1])

    @staticmethod
    def _same_marker(left: QuestMarkerTarget, right: QuestMarkerTarget) -> bool:
        return (
            left.map_id == right.map_id
            and abs(left.x - right.x) <= _QUEST_MARKER_COORD_EPSILON
            and abs(left.y - right.y) <= _QUEST_MARKER_COORD_EPSILON
        )

    def _destination_map_id(self) -> int:
        try:
            return int(self._get_destination_map_id(self._quest_id) or 0)
        except Exception:
            return 0

    def tick(self, blackboard: dict) -> BehaviorTree.NodeState:
        if self._terminal is not None:
            return self._terminal

        running = BehaviorTree.NodeState.RUNNING
        now = float(self._now_ms())
        if self._started_ms is None:
            self._started_ms = now
            try:
                qid = (
                    int(self._requested_quest_id)
                    if self._requested_quest_id is not None
                    else int(self._resolve_quest_id() or 0)
                )
            except Exception:
                qid = 0
            self._quest_id = qid
            if qid <= 0:
                return self._finish(blackboard, BehaviorTree.NodeState.FAILURE, "no_active_quest", True)
            self._state = "reading"
            self._wait_started_ms = now
            self._refresh_ready_at_ms = now
            self._move_ready_at_ms = now
            self._request(blackboard)
            self._publish(blackboard, "waiting_marker")

        try:
            if not self._map_ready():
                return running
            map_id = int(self._get_map_id() or 0)
        except Exception:
            map_id = 0
        if map_id <= 0:
            return running

        if self._map_id == 0:
            self._map_id = map_id
        elif map_id != self._map_id:
            self._map_id = map_id
            self._hops += 1
            self._drop_child()
            self._marker = None
            self._state = "reading"
            self._wait_started_ms = now
            self._refresh_ready_at_ms = now + _QUEST_MARKER_REFRESH_GRACE_MS
            self._move_ready_at_ms = now + _QUEST_MAP_SETTLE_MS
            self._move_retry_started_ms = None
            self._move_retry_at_ms = 0.0
            self._move_retry_count = 0
            self._arrived_ms = 0.0
            self._last_poll_ms = None
            if self._hops > self._max_map_hops:
                return self._finish(blackboard, BehaviorTree.NodeState.FAILURE, "max_map_hops", True)
            self._request(blackboard)
            self._publish(blackboard, "waiting_marker")
            self._log(f"map changed to {self._map_id}; refreshing the quest marker (hop {self._hops}).")
            return running

        if self._state == "reading":
            target = self._read_current_marker(now)
            if target is not None:
                if now < self._move_ready_at_ms:
                    self._marker = target
                    self._state = "map_settle"
                    self._publish(blackboard, "waiting_map_settle")
                else:
                    self._install_marker(blackboard, target)
                    self._state = "moving"
                return running
            if now - self._wait_started_ms >= self._marker_timeout_ms:
                if self._completed():
                    return self._finish(blackboard, BehaviorTree.NodeState.SUCCESS, "completed_without_marker")
                return self._finish(blackboard, BehaviorTree.NodeState.FAILURE, "marker_timeout", True)
            return running

        if self._state == "map_settle":
            if now < self._move_ready_at_ms:
                return running
            target = self._read_current_marker(now) or self._marker
            if target is None:
                self._state = "reading"
                return running
            self._install_marker(blackboard, target)
            self._state = "moving"
            return running

        if self._state == "moving":
            target = self._read_current_marker(now)
            if target is not None and (self._marker is None or not self._same_marker(self._marker, target)):
                self._install_marker(blackboard, target)
                return running
            child = self._child
            if child is None:
                self._state = "reading"
                self._wait_started_ms = now
                return running
            if now < self._move_retry_at_ms:
                return running
            child.blackboard = blackboard
            result = child.tick()

            try:
                if not self._map_ready():
                    return running
                map_after_tick = int(self._get_map_id() or 0)
            except Exception:
                map_after_tick = 0
            if map_after_tick <= 0 or map_after_tick != self._map_id:
                return running
            if result == BehaviorTree.NodeState.FAILURE:
                if self._move_retry_started_ms is None:
                    self._move_retry_started_ms = now
                if now - self._move_retry_started_ms >= _QUEST_MOVE_RETRY_WINDOW_MS:
                    return self._finish(blackboard, BehaviorTree.NodeState.FAILURE, "move_timeout", True)
                if self._marker is None:
                    return self._finish(blackboard, BehaviorTree.NodeState.FAILURE, "move_failed", True)
                self._drop_child()
                self._child = self._move_builder(self._marker)
                self._move_retry_at_ms = now + _QUEST_MOVE_RETRY_BACKOFF_MS
                self._move_retry_count += 1
                self._publish(blackboard, "retrying_move")
                self._log(
                    f"movement failed on map {self._map_id}; retrying the marker path "
                    f"(retry {self._move_retry_count}).",
                    True,
                )
                return running
            if result == BehaviorTree.NodeState.SUCCESS:
                self._state = "settling"
                self._arrived_ms = now
                self._publish(blackboard, "settling")
            return running

        if self._state == "settling":
            target = self._read_current_marker(now)
            if target is not None and (self._marker is None or not self._same_marker(self._marker, target)):
                self._install_marker(blackboard, target)
                self._state = "moving"
                return running
            elapsed = now - self._arrived_ms
            if elapsed >= self._arrival_settle_ms:
                destination = self._destination_map_id()
                if destination <= 0 or self._maps_match(self._map_id, destination):
                    return self._finish(blackboard, BehaviorTree.NodeState.SUCCESS, "arrived")
                if elapsed >= self._marker_timeout_ms:
                    return self._finish(blackboard, BehaviorTree.NodeState.FAILURE, "portal_not_crossed", True)
            return running

        return running


class _QuestMarkerMoveNode(BehaviorTree.Node):
    def __init__(self, navigator: _QuestMarkerNavigator) -> None:
        super().__init__(name="MoveToQuestMarker", node_type="MoveToQuestMarker", node_category="action")
        self._navigator = navigator

    def reset(self) -> None:
        super().reset()
        self._navigator.reset()

    def _tick_impl(self) -> BehaviorTree.NodeState:
        return self._navigator.tick(self.blackboard)


def MoveToQuestMarker(
    quest_id: int | None = None,
    *,
    tolerance: float = 150.0,
    max_map_hops: int = 12,
    marker_timeout_ms: int = 10_000,
    arrival_settle_ms: int = 2_000,
    log: bool = False,
) -> BehaviorTree:
    """Follow the current quest marker, re-reading it after every map transition.

    The marker is local to the current map. Reaching it yields SUCCESS once it
    stays stable; a quest flagged completed can still carry a marker to its
    reward NPC, so completion never short-circuits navigation. If the quest
    still needs another map, reaching the portal and loading the next map
    refreshes the target and continues in the same node. Completion is only a
    success fallback when no marker appears before the marker timeout expires.
    """
    if quest_id is not None and int(quest_id) <= 0:
        raise ValueError("quest_id must be positive or None")
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")
    if max_map_hops < 0:
        raise ValueError("max_map_hops must be non-negative")
    if marker_timeout_ms <= 0:
        raise ValueError("marker_timeout_ms must be positive")
    if arrival_settle_ms < 0:
        raise ValueError("arrival_settle_ms must be non-negative")

    from Py4GWCoreLib.Map import Map
    from Py4GWCoreLib.Quest import Quest

    requested_quest_id = None if quest_id is None else int(quest_id)

    def _resolve_quest_id() -> int:
        return int(Quest.GetActiveQuest() or 0)

    def _is_completed(qid: int) -> bool:
        try:
            return bool(Quest.IsQuestCompleted(qid))
        except Exception:
            return False

    def _request_update(qid: int) -> None:
        Quest.RequestQuestInfo(qid, update_marker=True)

    def _destination_map_id(qid: int) -> int:
        try:
            data = Quest.GetQuestData(qid)
            return int(getattr(data, "map_to", 0) or 0)
        except Exception:
            return 0

    navigator = _QuestMarkerNavigator(
        requested_quest_id=requested_quest_id,
        tolerance=tolerance,
        max_map_hops=max_map_hops,
        marker_timeout_ms=marker_timeout_ms,
        arrival_settle_ms=arrival_settle_ms,
        log=log,
        resolve_quest_id=_resolve_quest_id,
        is_completed=_is_completed,
        read_marker=lambda qid: GetQuestMarker(qid),
        get_destination_map_id=_destination_map_id,
        maps_match=lambda current, target: bool(Map.IsMapIDMatch(current, target)),
        request_update=_request_update,
        map_ready=lambda: bool(Map.IsMapReady()),
        get_map_id=lambda: int(Map.GetMapID() or 0),
        move_builder=lambda target: Move((target.x, target.y), tolerance=tolerance, log=log),
        now_ms=lambda: time.monotonic() * 1000.0,
    )
    return BehaviorTree(_QuestMarkerMoveNode(navigator))


def HandleAutoQuest(
    pos: PointOrPath | None,
    buttons: int | list[int] = 0,
    use_npc_model_or_enc_str: int | str | None = None,
    require_quest_marker: bool = False,
    log: bool = False,
) -> BehaviorTree:
    import Py4GW
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.routines_src.Agents import Agents as RoutinesAgents
    from typing import cast

    module_name = "HandleAutoQuest"
    resolved_pos: PointOrPath | None = pos if pos is not None else None

    def _resolve_npc_id() -> int:
        nonlocal resolved_pos

        if use_npc_model_or_enc_str is not None:
            return int(RoutinesAgents.GetAgentIDByModelOrEncStr(use_npc_model_or_enc_str) or 0)

        if resolved_pos is not None:
            final_point = PointPath.final_point(resolved_pos)
            if final_point is not None:
                return int(RoutinesAgents.GetNearestNPCXY(final_point.x, final_point.y, 200.0) or 0)
        return 0

    def _pre_checks(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal resolved_pos

        if resolved_pos is None:
            if use_npc_model_or_enc_str is None:
                PySystem.Console.Log(
                    module_name,
                    "HandleAutoQuest failed: no position or NPC model provided.",
                    PySystem.Console.MessageType.Warning,
                )
                return BehaviorTree.NodeState.FAILURE

            agent_id = _resolve_npc_id()
            if agent_id == 0:
                if require_quest_marker:
                    return BehaviorTree.NodeState.RUNNING
                PySystem.Console.Log(
                    module_name,
                    f"HandleAutoQuest failed: could not resolve NPC model {use_npc_model_or_enc_str}.",
                    PySystem.Console.MessageType.Warning,
                )
                return BehaviorTree.NodeState.FAILURE
            agent_x, agent_y = Agent.GetXY(agent_id)
            resolved_pos = (agent_x, agent_y)

        if log:
            PySystem.Console.Log(
                module_name,
                f"HandleAutoQuest start: pos={resolved_pos} buttons={buttons} npc={use_npc_model_or_enc_str}",
                PySystem.Console.MessageType.Info,
            )
        return BehaviorTree.NodeState.SUCCESS

    def _single_button_number() -> int:
        if isinstance(buttons, int):
            return int(buttons)
        return int(buttons[0]) if buttons else 0

    def _mid_checks() -> BehaviorTree:
        if not require_quest_marker:
            return BehaviorTree(
                BehaviorTree.ActionNode(
                    name="HandleAutoQuestMidChecksNoop",
                    action_fn=lambda: BehaviorTree.NodeState.SUCCESS,
                )
            )

        def _wait_for_quest_marker() -> BehaviorTree.NodeState:
            npc_id = _resolve_npc_id()
            if npc_id != 0 and Agent.HasQuest(npc_id):
                return BehaviorTree.NodeState.SUCCESS
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name="HandleAutoQuestWaitForQuestMarker",
                condition_fn=_wait_for_quest_marker,
                throttle_interval_ms=150,
                timeout_ms=30000,
            )
        )

    def _move_dialog_node() -> BehaviorTree:
        nonlocal resolved_pos
        move_pos = resolved_pos
        if move_pos is None:
            raise ValueError("HandleAutoQuest requires a resolved position before movement.")
        if use_npc_model_or_enc_str is None:
            if isinstance(buttons, int):
                return MoveAndAutoDialog(
                    pos=cast(PointOrPath, move_pos),
                    buttons=_single_button_number(),
                    log=log,
                )
            return RoutinesBT.Composite.Sequence(
                Move(pos=cast(PointOrPath, move_pos), tolerance=150.0, log=log),
                _wait_until_player_stops_moving(log=log),
                Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
                TargetNearestAndAutoDialog(pos=cast(PointOrPath, move_pos), buttons=buttons, target_distance=Range.Nearby.value, log=log),
                name="MoveAndAutoDialogSequence",
            )
        if isinstance(buttons, int):
            return MoveAndAutoDialogByModelID(
                modelID_or_encStr=use_npc_model_or_enc_str,
                button_number=_single_button_number(),
                log=log,
            )
        return RoutinesBT.Composite.Sequence(
            MoveToModelID(modelID_or_encStr=use_npc_model_or_enc_str, log=log),
            _wait_until_player_stops_moving(log=log),
            Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
            TargetAgentByModelIDAndAutoDialog(modelID_or_encStr=use_npc_model_or_enc_str, buttons=buttons, log=log),
            name="MoveAndAutoDialogByModelIDSequence",
        )

    def _post_checks() -> BehaviorTree:
        return Wait(150, log=log)

    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="HandleAutoQuest",
            children=[
                BehaviorTree.ActionNode(name="HandleAutoQuestPreChecks", action_fn=_pre_checks),
                _mid_checks(),
                Subtree(
                    name="HandleAutoQuestMoveDialogSubtree",
                    subtree_fn=lambda node: _move_dialog_node(),
                ),
                _post_checks(),
            ],
        )
    )



def HandleQuest(
    quest_id: int,
    pos: PointOrPath | None,
    dialog_id: int,
    mode: str = Questmode.Accept,
    multi_dialog_id: int = 0,
    use_npc_model_or_enc_str: int | str | None = None,
    require_quest_marker: bool = False,
    success_map_id: int = 0,
    cancel_skill_reward_window: bool = False,
    log: bool = False,
) -> BehaviorTree:
    import Py4GW
    from Py4GWCoreLib.Map import Map
    from Py4GWCoreLib.Quest import Quest
    from Py4GWCoreLib.Agent import Agent
    from Py4GWCoreLib.routines_src.Agents import Agents as RoutinesAgents
    from typing import cast
    
    MODULE_NAME = "HandleQuest"
    
    blackboard_map_key = f"handlequest_initial_map_id_{quest_id}_{mode}"
    blackboard_active_quest_key = f"handlequest_initial_active_quest_id_{quest_id}_{mode}"
    blackboard_completion_key = f"handlequest_initial_completed_{quest_id}_{mode}"
    resolved_pos: PointOrPath | None = pos if pos is not None else None
    post_check_timeout_ms = 10000
    post_check_throttle_ms = 150

    def _quest_in_log() -> bool:
        return int(quest_id) in [int(qid) for qid in (Quest.GetQuestLogIds() or [])]

    def _quest_completed() -> bool:
        try:
            return bool(Quest.IsQuestCompleted(int(quest_id)))
        except Exception:
            return False

    def _current_active_quest_id() -> int:
        try:
            return int(Quest.GetActiveQuest() or 0)
        except Exception:
            return 0

    def _npc_has_quest_marker() -> bool:
        npc_id = 0
        if use_npc_model_or_enc_str is not None:
            npc_id = int(RoutinesAgents.GetAgentIDByModelOrEncStr(use_npc_model_or_enc_str) or 0)
        elif resolved_pos is not None:
            final_point = PointPath.final_point(resolved_pos)
            if final_point is not None:
                npc_id = int(RoutinesAgents.GetNearestNPCXY(final_point.x, final_point.y, 200.0) or 0)
        return bool(npc_id != 0 and Agent.HasQuest(npc_id))

    def _pre_checks(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal resolved_pos
        if resolved_pos is None:
            if use_npc_model_or_enc_str is None:
                PySystem.Console.Log(MODULE_NAME, f"HandleQuest failed: no position or NPC model provided for quest {quest_id} in mode {mode}.", PySystem.Console.MessageType.Warning)
                return BehaviorTree.NodeState.FAILURE

            agent_id = int(RoutinesAgents.GetAgentIDByModelOrEncStr(use_npc_model_or_enc_str) or 0)
            if agent_id == 0:
                PySystem.Console.Log(MODULE_NAME, f"HandleQuest failed: could not resolve NPC model {use_npc_model_or_enc_str} for quest {quest_id}.", PySystem.Console.MessageType.Warning)
                return BehaviorTree.NodeState.FAILURE
            agent_x, agent_y = Agent.GetXY(agent_id)
            resolved_pos = (agent_x, agent_y)

        node.blackboard[blackboard_map_key] = int(Map.GetMapID() or 0)
        node.blackboard[blackboard_active_quest_key] = _current_active_quest_id()
        node.blackboard[blackboard_completion_key] = _quest_completed()
        Quest.RequestQuestInfo(int(quest_id), update_marker=True)
        if log:
            PySystem.Console.Log(
                MODULE_NAME,
                f"HandleQuest start: quest={quest_id} mode={mode} pos={resolved_pos} dialog={dialog_id} npc={use_npc_model_or_enc_str}",
                PySystem.Console.MessageType.Info,
            )
        if mode == Questmode.Accept and _quest_in_log():
            PySystem.Console.Log(MODULE_NAME, f"HandleQuest accept failed: quest {quest_id} already in log.", PySystem.Console.MessageType.Warning)
            return BehaviorTree.NodeState.FAILURE
        if mode in (Questmode.Complete, Questmode.Step) and not _quest_in_log():
            PySystem.Console.Log(MODULE_NAME, f"HandleQuest {mode} failed: quest {quest_id} not in log.", PySystem.Console.MessageType.Warning)
            return BehaviorTree.NodeState.FAILURE
        return BehaviorTree.NodeState.SUCCESS
    
    def _mid_checks() -> BehaviorTree:
        if not require_quest_marker:
            return BehaviorTree(
                BehaviorTree.ActionNode(
                    name="HandleQuestMidChecksNoop",
                    action_fn=lambda: BehaviorTree.NodeState.SUCCESS,
                )
            )

        def _wait_for_quest_marker() -> BehaviorTree.NodeState:
            nonlocal resolved_pos

            npc_id = 0
            if use_npc_model_or_enc_str is not None:
                npc_id = int(RoutinesAgents.GetAgentIDByModelOrEncStr(use_npc_model_or_enc_str) or 0)
            elif resolved_pos is not None:
                final_point = PointPath.final_point(resolved_pos)
                if final_point is not None:
                    npc_id = int(RoutinesAgents.GetNearestNPCXY(final_point.x, final_point.y, 200.0) or 0)

            if npc_id != 0 and Agent.HasQuest(npc_id):
                return BehaviorTree.NodeState.SUCCESS
            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name="HandleQuestWaitForQuestMarker",
                condition_fn=_wait_for_quest_marker,
                throttle_interval_ms=150,
                timeout_ms=30000,
            )
        )
    

    def _post_checks() -> BehaviorTree:
        def _wait_for_result(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            current_map_id = int(Map.GetMapID() or 0)
            initial_map_id = int(node.blackboard.get(blackboard_map_key, 0) or 0)

            if success_map_id != 0 and current_map_id == int(success_map_id):
                return BehaviorTree.NodeState.SUCCESS

            if mode == Questmode.Accept:
                return (
                    BehaviorTree.NodeState.SUCCESS
                    if _quest_in_log()
                    else BehaviorTree.NodeState.RUNNING
                )

            if mode == Questmode.Complete:
                initial_active_quest_id = int(node.blackboard.get(blackboard_active_quest_key, 0) or 0)
                initial_completed = bool(node.blackboard.get(blackboard_completion_key, False))
                if current_map_id != initial_map_id:
                    return BehaviorTree.NodeState.SUCCESS
                if _quest_completed() and not initial_completed:
                    return BehaviorTree.NodeState.SUCCESS
                if initial_active_quest_id == int(quest_id) and _current_active_quest_id() != int(quest_id):
                    return BehaviorTree.NodeState.SUCCESS
                if (
                    require_quest_marker
                    and initial_active_quest_id == int(quest_id)
                    and _current_active_quest_id() != int(quest_id)
                    and _npc_has_quest_marker()
                ):
                    return BehaviorTree.NodeState.SUCCESS
                return (
                    BehaviorTree.NodeState.SUCCESS
                    if not _quest_in_log()
                    else BehaviorTree.NodeState.RUNNING
                )

            if mode == Questmode.Step:
                if current_map_id != initial_map_id:
                    return BehaviorTree.NodeState.SUCCESS

                npc_id = 0
                if use_npc_model_or_enc_str is not None:
                    npc_id = int(RoutinesAgents.GetAgentIDByModelOrEncStr(use_npc_model_or_enc_str) or 0)
                elif resolved_pos is not None:
                    final_point = PointPath.final_point(resolved_pos)
                    if final_point is not None:
                        npc_id = int(RoutinesAgents.GetNearestNPCXY(final_point.x, final_point.y, 200.0) or 0)

                if npc_id != 0 and not Agent.HasQuest(npc_id):
                    return BehaviorTree.NodeState.SUCCESS
                return BehaviorTree.NodeState.RUNNING
            
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.WaitUntilNode(
                name="HandleQuestPostChecks",
                condition_fn=_wait_for_result,
                throttle_interval_ms=post_check_throttle_ms,
                timeout_ms=post_check_timeout_ms,
            )
        )
    
    def _move_node() -> BehaviorTree:
        nonlocal resolved_pos
        if resolved_pos is None:
            raise ValueError("HandleQuest requires a resolved position before movement.")
        return BehaviorTree(
                BehaviorTree.SequenceNode(
                    name="HandleQuestMove",
                    children=[
                        Move(pos=cast(PointOrPath, resolved_pos), log=log),
                        Wait(_POST_MOVEMENT_SETTLE_MS, log=log),
                    ]
                )
        )

    def _move_dialog_node() -> BehaviorTree:
        nonlocal resolved_pos
        move_pos = resolved_pos
        if move_pos is None:
            raise ValueError("HandleQuest requires a resolved position before movement.")
        if use_npc_model_or_enc_str is None:
            return MoveAndDialog(pos=move_pos, dialog_id=dialog_id, log=log)
        else:
            return BehaviorTree(
                BehaviorTree.SequenceNode(
                    name="Move And Dialog With Model Check",
                    children=[
                        MoveAndDialogByModelID(modelID_or_encStr=use_npc_model_or_enc_str, dialog_id=dialog_id, log=log),
                    ]
                 )
             )

    def _move_subtree() -> BehaviorTree:
        return Subtree(
            name="HandleQuestMoveSubtree",
            subtree_fn=lambda node: (
                _move_node()
                if require_quest_marker
                else BehaviorTree(
                    BehaviorTree.ActionNode(
                        name="HandleQuestMoveNoop",
                        action_fn=lambda: BehaviorTree.NodeState.SUCCESS,
                    )
                )
            ),
        )

    def _move_dialog_subtree() -> BehaviorTree:
        return Subtree(
            name="HandleQuestMoveDialogSubtree",
            subtree_fn=lambda node: _move_dialog_node(),
        )

    def _cancel_skill_reward_window_node() -> BehaviorTree:
        if not cancel_skill_reward_window:
            return BehaviorTree(
                BehaviorTree.ActionNode(
                    name="HandleQuestCancelSkillRewardWindowNoop",
                    action_fn=lambda: BehaviorTree.NodeState.SUCCESS,
                )
            )
        return BehaviorTree(
                BehaviorTree.SequenceNode(
                    name="Move And Dialog With Model Check",
                    children=[
                        Wait(250, log=log),
                        CancelSkillRewardWindow()]
                )
            )
    
    def _extra_dialog_node() -> BehaviorTree:
        if multi_dialog_id == 0:
            return BehaviorTree(
                BehaviorTree.ActionNode(
                    name="HandleQuestNoMultiDialog",
                    action_fn=lambda: BehaviorTree.NodeState.SUCCESS,
                )
            )
        else:
            return BehaviorTree(
                BehaviorTree.SequenceNode(
                    name="HandleQuestMultiDialog",
                    children=[
                        SendDialog(dialog_id=multi_dialog_id, log=log),
                    ]
                )
            )
        
    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="Quest Handler",
            children=[
                BehaviorTree.ActionNode(name="HandleQuestPreChecks",action_fn=_pre_checks,),
                _move_subtree(),
                _mid_checks(),
                _move_dialog_subtree(),
                _post_checks(),
                _cancel_skill_reward_window_node(),
                _extra_dialog_node(),
            ]
        )
    )    


def HasLocalEffect(
    effect_id: int,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Player.HasLocalEffect(
        effect_id=effect_id,
        log=log,
        )

def Selector(
    children: SequenceABC[BehaviorTree | BehaviorTree.Node],
    name: str = "Selector",
) -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SelectorNode(
            name=name,
            children=list(children),
        )
    )


def PickupGroundItemByModelID(
    model_ids: int | SequenceABC[int],
    max_distance: float = 5_000.0,
    timeout_ms: int = 15_000,
    allow_unassigned: bool = True,
    interaction_interval_ms: int = 500,
    aftercast_ms: int = 100,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Items.PickupGroundItemByModelID(
        model_ids=model_ids,
        max_distance=max_distance,
        timeout_ms=timeout_ms,
        allow_unassigned=allow_unassigned,
        interaction_interval_ms=interaction_interval_ms,
        aftercast_ms=aftercast_ms,
        log=log,
    )

def IsCurrentMap(
    map_id: int,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Map.IsCurrentMap(
        map_id=map_id,
        log=log,
    )

def IsQuestState(
    quest_id: int,
    state: str,
    log: bool = False,
) -> BehaviorTree:
    return RoutinesBT.Party.IsQuestState(
        quest_id=quest_id,
        state=state,
        log=log,
    )

def FaceAndHold(
    pos: PointOrPath,
    *,
    facing_angle: float | None = None,
    facing_move_position: PointOrPath | None = None,
    hold_ms: int = 1000,
    position_tolerance: float = 25.0,
    angle_tolerance: float = 0.08,
) -> BehaviorTree:
    position = PointPath.as_path(pos)
    facing = PointPath.as_path(facing_move_position) if facing_move_position is not None else []
    if len(position) != 1 or (facing_move_position is not None and len(facing) != 1):
        raise ValueError("Facing hold requires exactly one position per coordinate role.")
    return _pause_heroai_for_action(
        BTMovement.FaceAndHold(
            position[0], facing_angle=facing_angle,
            facing_move_position=facing[0] if facing else None,
            hold_ms=hold_ms, position_tolerance=position_tolerance,
            angle_tolerance=angle_tolerance,
        ),
        suspend_shared_options=True,
        restore_on_reset=True,
    )
