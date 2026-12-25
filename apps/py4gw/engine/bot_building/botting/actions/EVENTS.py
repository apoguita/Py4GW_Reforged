"""`bot.Events`: what to do after a wipe, a defeat, a death or when the party splits."""

#region STATES
from typing import TYPE_CHECKING
from typing import Any
from typing import Callable
from typing import Generator

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingClass


#region EVENTS
class _EVENTS:
    def __init__(self, parent: "BottingClass"):
        self.parent = parent
        self._config = parent.config
        self._helpers = parent.helpers
        self._events = parent.config.events
        
    def _on_party_member_behind(self):
            from py4gw.engine.basics.Utils import Utils
            from py4gw.engine.bot_building.Routines import Routines
            from py4gw.engine.game_data.game_data_enums import Range
            from py4gw.engine.systems.global_cache import GLOBAL_CACHE
            bot = self.parent

            left_direction  = True
            try:
                print("Party Member behind, emitting pixel stack")
                yield from Routines.Yield.Movement.StopMovement()

                retries = 0
                max_retries = 3  # <-- configurable number of retries
                emit_count = 0  # <--- added: count pixel-stack emits
                
                while retries < max_retries:
                    if Routines.Checks.Party.IsPartyWiped() or GLOBAL_CACHE.Party.IsPartyDefeated():
                        print("Party wiped, aborting OnPartyMemberBehind")
                        return
                    
                    
                    
                    yield from bot.helpers.Multibox._pixel_stack()
                    emit_count += 1
                    # call brute-force helper every 2 emits
                    if emit_count % 2 == 0:
                        yield from bot.helpers.Multibox._brute_force_unstuck()
                        
                    last_emit = Utils.GetBaseTimestamp()

                    # inner wait loop for this attempt
                    while not Routines.Checks.Party.IsAllPartyMembersInRange(Range.Spellcast.value):
                        yield from bot.Wait._coro_for_time(500)

                        # re-emit pixel stack every 10s
                        now = Utils.GetBaseTimestamp()
                        if now - last_emit >= 10000:
                            print("Re-emitting pixel stack, and spinning in place!, weeeee")
                            yield from bot.helpers.Multibox._pixel_stack()
                            last_emit = now
                            emit_count += 1
                            # call brute-force helper every 2 emits
                            if emit_count % 2 == 0:
                                yield from bot.helpers.Multibox._brute_force_unstuck()


                        if not Routines.Checks.Agents.InDanger():
                            if left_direction:
                                yield from Routines.Yield.Movement.TurnLeft(300)
                                left_direction = False
                            else:
                                yield from Routines.Yield.Movement.TurnRight(300)
                                left_direction = True


                        if not Routines.Checks.Map.MapValid():
                            print("Map invalid, breaking pixel stack loop")
                            return

                        # success condition
                        if Routines.Checks.Party.IsAllPartyMembersInRange(Range.Spellcast.value):
                            print("Party Member in range, resuming")
                            return

                    retries += 1
                    print(f"Pixel stack attempt {retries} failed, retrying...")

                print("Pixel stack retries exhausted, giving up")

            finally:
                # guarantee FSM resume no matter what
                bot.config.FSM.resume()
                yield

    def _on_party_member_in_danger(self):
        from py4gw.engine.basics.Utils import Utils
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Agent import Agent
        from py4gw.engine.game.Pathing import AutoPathing
        from py4gw.engine.game.Player import Player
        from py4gw.engine.game_data.game_data_enums import Range
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        bot = self.parent

        try:
            while True:
                if not Routines.Checks.Map.MapValid():
                    return

                if Routines.Checks.Party.IsPartyWiped() or GLOBAL_CACHE.Party.IsPartyDefeated():
                    return

                if Routines.Checks.Agents.InDanger():
                    return

                party_member_id = Routines.Checks.Party.GetPartyMemberInDangerID()
                if party_member_id == 0 or not Agent.IsValid(party_member_id) or Agent.IsDead(party_member_id):
                    return

                member_pos = Agent.GetXY(party_member_id)
                if Utils.Distance(member_pos, Player.GetXY()) <= Range.Spellcast.value:
                    return

                path = yield from AutoPathing().get_path_to(member_pos[0], member_pos[1])
                if not path:
                    return

                exit_condition = lambda: (
                    not Routines.Checks.Map.MapValid()
                    or Routines.Checks.Agents.InDanger()
                    or Routines.Checks.Party.IsPartyWiped()
                    or GLOBAL_CACHE.Party.IsPartyDefeated()
                    or Routines.Checks.Party.GetPartyMemberInDangerID() == 0
                )

                yield from Routines.Yield.Movement.FollowPath(
                    path_points=path,
                    custom_exit_condition=exit_condition,
                    tolerance=Range.Spellcast.value,
                    timeout=10000,
                )
                yield from Routines.Yield.wait(100)
                return
        finally:
            bot.config.FSM.resume()
            yield

    def _on_party_member_death_behind(self):
        from py4gw.engine.basics.Utils import Utils
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Agent import Agent
        from py4gw.engine.game.Player import Player
        from py4gw.engine.game_data.game_data_enums import Range
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        bot = self.parent
        
        if Routines.Checks.Party.IsPartyWiped() or GLOBAL_CACHE.Party.IsPartyDefeated():
                    print("Party wiped, aborting OnPartyMemberBehind")
                    return
                
        print ("Party Member dead behind")
        # Find a dead party member
        dead_player = Routines.Party.GetDeadPartyMemberID()
        if dead_player == 0:
            bot.config.FSM.resume()
            return
        if not Agent.IsValid(dead_player):
            bot.config.FSM.resume()
            return

        # If we're in danger, end combat first (wait until safe)
        while Routines.Checks.Agents.InDanger():
            # You can replace with your combat reset routine if you have one
            #print ("In danger, waiting to be safe before moving to dead party member")
            if Routines.Checks.Party.IsPartyWiped() or GLOBAL_CACHE.Party.IsPartyDefeated():
                    print("Party wiped, aborting OnPartyMemberBehind")
                    return
                
            yield from Routines.Yield.wait(1000)  

        print ("Safe now, moving to dead party member")
        # Now safe → move to the dead party member
        dead_player = Routines.Party.GetDeadPartyMemberID()
        if dead_player == 0:
            print("All party members alive!")
            bot.config.FSM.resume()
            return
        if not Agent.IsValid(dead_player):
            bot.config.FSM.resume()
            return

        dead_pos = Agent.GetXY(dead_player)
        if Utils.Distance(dead_pos, Player.GetXY()) <= Range.Spellcast.value:
            print("Dead party member already within spellcast range")
            bot.config.FSM.resume()
            return

        exit_movement_condition = lambda: Routines.Checks.Party.IsPartyWiped() or GLOBAL_CACHE.Party.IsPartyDefeated()

        path = [(dead_pos[0], dead_pos[1])]
        result = (yield from Routines.Yield.Movement.FollowPath(
            path,
            custom_exit_condition=exit_movement_condition,
            tolerance=Range.Spellcast.value,
            timeout=30000,
        ))
        yield from Routines.Yield.wait(100)
        if not result:
            print("Failed to move to dead party member")
            bot.config.FSM.resume()
            return
        else:
            print("Arrived at dead party member, waiting for revival")
            
        yield from bot.helpers.Multibox._pixel_stack()

        bot.config.FSM.resume()
            

    def OnDeathCallback(self, callback: Callable[[], None]) -> None:
        self._config.events.on_death.set_callback(callback)

    def OnPartyWipeCallback(self, callback: Callable[[], None] | None) -> None:
        self._config.events.on_party_wipe.set_callback(callback)

    def OnPartyWipeRun(self, recover: Callable[[], Generator[Any, Any, None]]) -> None:
        """When the party is wiped, pause the bot and run `recover`, which must resume it."""
        def wiped() -> None:
            from py4gw.engine.basics.Console import ConsoleLog

            ConsoleLog(self.parent.bot_name, "Party wiped.")
            self._config.FSM.pause()
            self._config.FSM.AddManagedCoroutine("OnPartyWipe", recover)

        self.OnPartyWipeCallback(wiped)

    def OnPartyWipeRestartAt(
        self,
        step_name: str | Callable[[], str],
        *,
        also_from_town: bool = False,
        on_wipe: Callable[[], None] | None = None,
        before_jump: Callable[[], Generator[Any, Any, None]] | None = None,
        unless: Callable[[], bool] | None = None,
    ) -> None:
        """After a wipe, wait to be revived and go back to `step_name`.

        If the party leaves the area instead of being revived, the bot carries on with its current step,
        unless `also_from_town` is set: then it waits for the town to load and jumps from there.
        `on_wipe` runs straight away, for example to count a failed run.
        `before_jump` runs once the player is alive again, for example to walk back to the route.
        `unless` is for a bot that ends its run by resigning: while it returns True, a dead party is no wipe.
        """
        def in_area() -> bool:
            from py4gw.engine.bot_building.Routines import Routines

            return Routines.Checks.Map.MapValid() and (also_from_town or Routines.Checks.Map.IsExplorable())

        def recover() -> Generator[Any, Any, None]:
            from py4gw.engine.bot_building.Routines import Routines
            from py4gw.engine.game.Agent import Agent
            from py4gw.engine.game.Player import Player

            fsm = self._config.FSM
            if unless is not None and unless():
                fsm.resume()
                return
            if on_wipe is not None:
                on_wipe()
            if also_from_town:
                yield from Routines.Yield.wait(3000)
            while Agent.IsDead(Player.GetAgentID()) if in_area() else also_from_town:
                yield from Routines.Yield.wait(1000)
            if in_area():
                if before_jump is not None:
                    yield from before_jump()
                if fsm.current_state:
                    fsm.current_state.reset()
                # States.JumpToStepName only queues a new step at the end of the bot; this jumps now.
                fsm.jump_to_state_by_name(step_name if isinstance(step_name, str) else step_name())
            fsm.resume()

        self.OnPartyWipeRun(recover)

    def ReturnToOutpostOnDefeat(self) -> None:
        """A party that cannot be revived goes back to the outpost. The short wait lets the bot notice the wipe."""
        def return_to_outpost() -> Generator[Any, Any, None]:
            from py4gw.engine.bot_building.Routines import Routines
            from py4gw.engine.systems.global_cache import GLOBAL_CACHE

            yield from Routines.Yield.wait(3000)
            if Routines.Checks.Map.IsExplorable() and GLOBAL_CACHE.Party.IsPartyDefeated():
                GLOBAL_CACHE.Party.ReturnToOutpost()

        self.OnPartyDefeatedCallback(
            lambda: self._config.FSM.AddManagedCoroutine("ReturnToOutpostOnDefeat", return_to_outpost())
        )

    def OnPartyDefeatedCallback(self, callback: Callable[[], None]) -> None:
        self._config.events.on_party_defeated.set_callback(callback)
        
    #def OnStuckCallback(self, callback: Callable[[], None]) -> None:
    #    self._config.events.on_stuck.set_callback(callback)
        
    #def SetStuckRoutineEnabled(self, state: bool) -> None:
    #    self._config.events.set_stuck_routine_enabled(state)
        
    def OnPartyMemberBehindCallback(self, callback: Callable[[], None]) -> None:
        self._config.events.set_on_party_member_behind_callback(callback)

    def OnPartyMemberInDangerCallback(self, callback: Callable[[], None]) -> None:
        self._config.events.set_on_party_member_in_danger_callback(callback)

    def OnPartyMemberDeadCallback(self, callback: Callable[[], None]) -> None:
        self._config.events.set_on_party_member_dead_callback(callback)
        
    def OnPartyMemberDeadBehindCallback(self, callback: Callable[[], None]) -> None:
        self._config.events.set_on_party_member_dead_behind_callback(callback)
        
    
