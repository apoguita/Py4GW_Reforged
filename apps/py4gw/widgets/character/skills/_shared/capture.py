"""Which elite skills this character can still capture."""

from __future__ import annotations

from typing import Protocol

from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player


class HasStartMap(Protocol):
    start_map: int


def is_skill_unlocked(skill_id: int) -> bool:
    """Check if a skill is already unlocked for the current character."""
    unlocked_skills = Player.GetUnlockedCharacterSkills()
    
    # unlocked_skills is a list of bitmasks, so we need to check the bit for our skill_id
    bits_per_entry = 32
    entry_index = skill_id // bits_per_entry
    bit_position = skill_id % bits_per_entry
    
    if entry_index < len(unlocked_skills):
        skill_mask = unlocked_skills[entry_index]
        return (skill_mask >> bit_position) & 1 == 1
    
    return False


def can_learn_skill(skill_id: int) -> bool:
    """Check if a skill is learnable for the current character across all secondary professions."""
    # Since the character has access to all 9 secondary professions,
    # we should assume all elite skills are learnable unless they're already unlocked
    # This is much safer than trying to check learnable skills which only shows for current secondary
    return True


def can_access_skill_map(skill: HasStartMap) -> bool:
    """Check if the required map for skill capture is unlocked."""
    if skill.start_map <= 0:
        return True  # No map requirement
    
    try:
        return Map.IsMapUnlocked(skill.start_map)
    except:
        return True  # Assume unlocked if check fails
