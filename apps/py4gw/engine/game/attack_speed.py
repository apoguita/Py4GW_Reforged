"""How long one weapon attack of the player takes."""

from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Weapon

_BASE_SECONDS = {
    Weapon.Bow.value: 2.475,
    Weapon.Axe.value: 1.33,
    Weapon.Hammer.value: 1.75,
    Weapon.Daggers.value: 1.33,
    Weapon.Scythe.value: 1.5,
    Weapon.Spear.value: 1.5,
    Weapon.Sword.value: 1.33,
}


def player_attack_time_ms(caster_seconds: float = 1.75, unknown_ms: int = 0) -> int:
    """`caster_seconds` is for staffs, wands and unknown weapons; `unknown_ms` is returned while there is no player."""
    player_id = Player.GetAgentID()
    player = Agent.GetLivingAgentByID(player_id)
    if player is None:
        return unknown_ms
    seconds = player.weapon_attack_speed
    if seconds == 0:
        weapon_type, _ = Agent.GetWeaponType(player_id)
        seconds = _BASE_SECONDS.get(weapon_type, caster_seconds)
    return int(seconds / (player.attack_speed_modifier or 1.0) * 1000)
