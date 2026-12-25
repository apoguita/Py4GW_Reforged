"""Follower pets: keep the player's pet on the player's enemy target, moved from the Pet Helper widget.

Call ``update()`` once per frame; ``get_settings().pet_target_sync_enabled`` turns the sync on or off.
"""

from __future__ import annotations

from py4gw.engine.basics.io_enums import Key
from py4gw.engine.basics.Keystroke import Keystroke
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.Timer import Timer
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.hero_enums import PetBehavior
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

from .settings import get_settings


class Pets:
    """The player's pet: what it is doing, and the sync that keeps it on the player's enemy target."""

    pet_window = False
    pet_window_timer = Timer()
    pet_window_delay = 3000
    throttle_timer = ThrottledTimer(500)
    update_target_throttle_timer = ThrottledTimer(1000)
    checks_timer = ThrottledTimer(500)
    non_enemy_target_grace_timer = Timer()
    non_enemy_target_grace_ms = 750

    player_agent_id = 0
    pet_id = 0
    pet_target_id = 0
    pet_behavior = 2
    owner_target_id = 0
    owner_has_non_enemy_target = False

    @staticmethod
    def _validate_enemy_target(agent_id: int) -> int:
        if agent_id == 0 or not Agent.IsValid(agent_id):
            return 0

        _, allegiance = Agent.GetAllegiance(agent_id)
        if allegiance != "Enemy":
            return 0

        # Keep a minimal death sanity check; dead reporting is not always consistent.
        if Agent.GetHealth(agent_id) == 0.0 or Agent.IsDead(agent_id):
            return 0

        return agent_id

    @staticmethod
    def refresh() -> None:
        """Read the pet, its target and behaviour, and the player's target."""
        Pets.player_agent_id = Player.GetAgentID()
        Pets.pet_id = GLOBAL_CACHE.Party.Pets.GetPetID(Pets.player_agent_id)

        if not Agent.IsValid(Pets.pet_id):
            return

        if Pets.pet_id != 0:
            pet_info = GLOBAL_CACHE.Party.Pets.GetPetInfo(Pets.player_agent_id)
            Pets.pet_target_id = pet_info.locked_target_id
            Pets.pet_behavior = pet_info.behavior

        raw_owner_target_id = Player.GetTargetID()
        Pets.owner_has_non_enemy_target = False
        Pets.owner_target_id = 0

        if raw_owner_target_id != 0 and Agent.IsValid(raw_owner_target_id):
            _, allegiance = Agent.GetAllegiance(raw_owner_target_id)
            if allegiance != "Enemy":
                Pets.owner_has_non_enemy_target = True
                if Pets.non_enemy_target_grace_timer.IsRunning():
                    Pets.non_enemy_target_grace_timer.Stop()
                Pets.non_enemy_target_grace_timer.Start()
            else:
                Pets.owner_target_id = Pets._validate_enemy_target(raw_owner_target_id)
                if Pets.owner_target_id != 0 and Pets.non_enemy_target_grace_timer.IsRunning():
                    Pets.non_enemy_target_grace_timer.Stop()


def update() -> None:
    """One frame of pet work: open the pet window once, then in danger keep the pet on the player's enemy target."""
    map_valid = Checks.Map.MapValid()
    map_explorable = Map.IsExplorable()

    if not map_valid or not map_explorable:
        if Pets.pet_window_timer.IsRunning():
            Pets.pet_window_timer.Stop()
        if Pets.pet_window:
            Pets.pet_window = False
        return

    if not Pets.throttle_timer.IsExpired():
        return

    Pets.refresh()

    if Pets.pet_id == 0:
        return

    if not get_settings().pet_target_sync_enabled:
        return

    if not Pets.pet_window:
        if Pets.pet_window_timer.IsStopped():
            Pets.pet_window_timer.Start()
        if Pets.pet_window_timer.HasElapsed(Pets.pet_window_delay):
            Pets.pet_window = True
            Keystroke.PressAndRelease(Key.Apostrophe.value)

    if not Pets.checks_timer.IsExpired():
        return

    Pets.checks_timer.Reset()

    if not Checks.Agents.InDanger():
        return

    if not Pets.update_target_throttle_timer.IsExpired():
        return

    # Player is targeting self/ally/NPC while using another skill; do not override pet state.
    if Pets.owner_has_non_enemy_target:
        return

    # Keep pet target aligned to the player's current enemy target.
    if Pets.owner_target_id != 0 and Pets.owner_target_id != Pets.pet_target_id and (Pets.pet_behavior == PetBehavior.Guard or Pets.pet_behavior == PetBehavior.Fight):
        GLOBAL_CACHE.Party.Pets.SetPetBehavior(PetBehavior.Fight, Pets.owner_target_id)
        Pets.update_target_throttle_timer.Reset()
    elif Pets.owner_target_id == 0 and Pets.pet_behavior == PetBehavior.Fight:
        if Pets.non_enemy_target_grace_timer.IsRunning() and not Pets.non_enemy_target_grace_timer.HasElapsed(Pets.non_enemy_target_grace_ms):
            return
        if Pets.non_enemy_target_grace_timer.IsRunning():
            Pets.non_enemy_target_grace_timer.Stop()
        GLOBAL_CACHE.Party.Pets.SetPetBehavior(PetBehavior.Guard, Pets.player_agent_id)
        Pets.update_target_throttle_timer.Reset()
