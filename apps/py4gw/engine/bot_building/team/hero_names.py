"""Every hero in the order and with the names a drop-down shows."""

from __future__ import annotations

from py4gw.engine.game_data.hero_enums import HeroType


def humanize_hero_name(enum_name: str) -> str:
    """``MasterOfWhispers`` -> ``Master Of Whispers``."""
    if enum_name == "None_":
        return "<Empty>"
    words: list[str] = []
    current = enum_name[0]
    for char in enum_name[1:]:
        if (char.isupper() and not current[-1].isupper()) or (char.isdigit() and not current[-1].isdigit()):
            words.append(current)
            current = char
        else:
            current += char
    words.append(current)
    return " ".join(words)


HERO_OPTIONS: list[HeroType] = [HeroType.None_] + sorted(
    [hero for hero in HeroType if hero != HeroType.None_],
    key=lambda hero: humanize_hero_name(hero.name),
)
HERO_LABELS: list[str] = [humanize_hero_name(hero.name) for hero in HERO_OPTIONS]
HERO_INDEX: dict[int, int] = {int(hero): index for index, hero in enumerate(HERO_OPTIONS)}
