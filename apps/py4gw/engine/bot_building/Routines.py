"""One name, `Routines`, for the ready-made checks and steps that bots use."""

from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT
from py4gw.engine.bot_building.steps.coroutines.Yield import Yield as YieldRoutines
from py4gw.engine.bot_building.steps.Movement import Movement as MovementRoutines
from py4gw.engine.bot_building.steps.Party import Party as PartyRoutines
from py4gw.engine.bot_building.steps.Transition import Transition as TransitionRoutines

#this import need to exists or it will break other imports
#need to adress circular import issues, for the time being we will just import everything here
from py4gw.engine.systems.game_checks.Agents import Agents as AgentRoutines
from py4gw.engine.systems.game_checks.Checks import Checks as Checks
from py4gw.engine.systems.game_checks.Targeting import Targeting as TargetingRoutines
from py4gw.engine.systems.global_cache import GLOBAL_CACHE


class Routines:
    BT = BT
    Agents = AgentRoutines
    Party = PartyRoutines
    Checks = Checks
    Movement = MovementRoutines
    Transition = TransitionRoutines
    Targeting = TargetingRoutines
    Yield = YieldRoutines
    
