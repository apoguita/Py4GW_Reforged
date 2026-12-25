"""Settings for the follower heroes and pets, kept in the library's own document."""

from __future__ import annotations

from typing import Any
from typing import TypedDict

from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.game.Skill import Skill

SETTINGS_FILE = "HeroesAndPets/HeroesAndPets.ini"
HEROES_SECTION = "Heroes"
PETS_SECTION = "Pets"

# Where the Hero Helper widget kept these settings before they moved here.
_HERO_HELPER_FILE = "Widgets/Config/HeroHelper.ini"
_HERO_HELPER_SECTION = "Hero Helper"

CONDITION_NAMES = (
    "Bleeding", "Blind", "Burning", "Cracked_Armor", "Crippled",
    "Dazed", "Deep_Wound", "Disease", "Poison", "Weakness",
)

DEFAULT_SKILLS_TO_RUPT = [
    "Panic",
    "Energy_Surge",
    "Chilblains",
    "Meteor",
    "Meteor_Shower",
    "Searing_Flames",
    "Resurrection_Signet",
]


class ConditionSetting(TypedDict):
    id: int
    melee: bool
    caster: bool
    both: bool


def _import_hero_helper_settings(document: Settings) -> None:
    """Copy the Hero Helper widget's saved values once, the first time this document has none."""
    if document.keys(HEROES_SECTION):
        return
    old = Settings(_HERO_HELPER_FILE, "global")
    for key, value in old.items(_HERO_HELPER_SECTION).items():
        document.set(HEROES_SECTION, key, value)


class HeroesAndPetsSettings:
    """What the follower heroes and pets do: hero follow, behaviour and smart skills, and pet target sync."""

    tracked_keys = [
        "smart_follow_toggled",
        "attack_toggled",
        "follow_delay",
        "smart_bip_enabled",
        "smart_sos_enabled",
        "smart_st_enabled",
        "smart_honor_enabled",
        "smart_life_bond_enabled",
        "smart_splinter_enabled",
        "smart_xinrae_enabled",
        "smart_vigorous_enabled",
        "smart_dark_aura_enabled",
        "hero_behaviour",
        "last_known_hero_behaviour",
        "conditions",
        "hexes",
        "skills_to_rupt",
        "smart_con_cleanse_toggled",
        "smart_hex_cleanse_toggled",
        "smart_interrupt_toggled",
        "smart_panic_enabled",
        "smart_incoming_fallback_enabled",
        "user_hex_input",
        "user_skill_input",
        "pet_target_sync_enabled",
    ]

    def __init__(self) -> None:
        self.document = Settings(SETTINGS_FILE, "global")
        _import_hero_helper_settings(self.document)
        doc = self.document
        s = HEROES_SECTION

        self.smart_follow_toggled: bool = doc.get_bool(s, "smart_follow_toggled", False)
        self.attack_toggled: bool = doc.get_bool(s, "attack_toggled", False)
        self.follow_delay: int = doc.get_int(s, "follow_delay", 800)
        self.smart_bip_enabled: bool = doc.get_bool(s, "smart_bip_enabled", False)
        self.smart_sos_enabled: bool = doc.get_bool(s, "smart_sos_enabled", False)
        self.smart_st_enabled: bool = doc.get_bool(s, "smart_st_enabled", False)
        self.smart_honor_enabled: bool = doc.get_bool(s, "smart_honor_enabled", False)
        self.smart_life_bond_enabled: bool = doc.get_bool(s, "smart_life_bond_enabled", False)
        self.smart_splinter_enabled: bool = doc.get_bool(s, "smart_splinter_enabled", False)
        self.smart_xinrae_enabled: bool = doc.get_bool(s, "smart_xinrae_enabled", False)
        self.smart_vigorous_enabled: bool = doc.get_bool(s, "smart_vigorous_enabled", False)
        self.smart_dark_aura_enabled: bool = doc.get_bool(s, "smart_dark_aura_enabled", False)
        self.hero_behaviour: int = doc.get_int(s, "hero_behaviour", 0)
        self.last_known_hero_behaviour: int = doc.get_int(s, "last_known_hero_behaviour", self.hero_behaviour)
        self.smart_con_cleanse_toggled: bool = doc.get_bool(s, "smart_con_cleanse_toggled", False)
        self.smart_hex_cleanse_toggled: bool = doc.get_bool(s, "smart_hex_cleanse_toggled", False)
        self.smart_interrupt_toggled: bool = doc.get_bool(s, "smart_interrupt_toggled", False)
        self.smart_panic_enabled: bool = doc.get_bool(s, "smart_panic_enabled", False)
        self.smart_incoming_fallback_enabled: bool = doc.get_bool(s, "smart_incoming_fallback_enabled", False)

        self.user_hex_input: str = doc.get_str(s, "user_hex_input", "")
        self.user_skill_input: str = doc.get_str(s, "user_skill_input", "")

        self.pet_target_sync_enabled: bool = doc.get_bool(PETS_SECTION, "target_sync_enabled", True)

        self.hexes_melee: list[str] = []
        self.hexes_caster: list[str] = []
        self.hexes_all: list[str] = []
        self.hexes_paragon: list[str] = []
        self.hexes_user: list[str] = []

        self.conditions: dict[str, ConditionSetting] = self.load_conditions()
        self.hexes: dict[str, Any] = self.load_hexes()
        self.skills_to_rupt: list[str] = self.load_skills_to_rupt()

        self._cache: dict[str, Any] = {key: getattr(self, key) for key in self.tracked_keys}

    def load_conditions(self) -> dict[str, ConditionSetting]:
        conditions: dict[str, ConditionSetting] = {}
        for condition in CONDITION_NAMES:
            key = f"smart_cleanse_cond_{condition.lower()}"
            value = self.document.get_str(HEROES_SECTION, key, "false,false,false")
            values = value.split(",")

            if len(values) != 3:
                values = ["false", "false", "false"]

            conditions[condition] = {
                "id": Skill.GetID(condition),
                "melee": values[0].strip().lower() == "true",
                "caster": values[1].strip().lower() == "true",
                "both": values[2].strip().lower() == "true",
            }

        return conditions

    def save_conditions(self) -> None:
        for condition, data in self.conditions.items():
            key = f"smart_cleanse_cond_{condition.lower()}"
            value = f"{data['melee']},{data['caster']},{data['both']}"
            self.document.set(HEROES_SECTION, key, value)

    def _hex_list(self, key: str) -> list[str]:
        raw = self.document.get_str(HEROES_SECTION, key, "")
        names = raw.replace(" ", "_").split(",") if raw else []
        return [h for h in names if h]

    def load_hexes(self) -> dict[str, Any]:
        self.hexes_melee = self._hex_list("hexes_melee")
        self.hexes_caster = self._hex_list("hexes_caster")
        self.hexes_all = self._hex_list("hexes_all")
        self.hexes_paragon = self._hex_list("hexes_paragon")
        self.hexes_user = self._hex_list("hexes_user")
        return {}

    def save_hexes(self) -> None:
        doc = self.document
        doc.set(HEROES_SECTION, "hexes_melee", ",".join(self.hexes_melee))
        doc.set(HEROES_SECTION, "hexes_caster", ",".join(self.hexes_caster))
        doc.set(HEROES_SECTION, "hexes_all", ",".join(self.hexes_all))
        doc.set(HEROES_SECTION, "hexes_paragon", ",".join(self.hexes_paragon))
        doc.set(HEROES_SECTION, "hexes_user", ",".join(self.hexes_user))

    def load_skills_to_rupt(self) -> list[str]:
        saved_skills = self.document.get_str(HEROES_SECTION, "skills_to_rupt", "")
        return saved_skills.split(",") if saved_skills else list(DEFAULT_SKILLS_TO_RUPT)

    def save_skills_to_rupt(self) -> None:
        self.document.set(HEROES_SECTION, "skills_to_rupt", ",".join(self.skills_to_rupt))

    def save(self) -> None:
        for key in self.tracked_keys:
            value = getattr(self, key)

            if key == "pet_target_sync_enabled":
                self.document.set(PETS_SECTION, "target_sync_enabled", "true" if value else "false")
            elif isinstance(value, bool):
                self.document.set(HEROES_SECTION, key, "true" if value else "false")
            elif key == "conditions":
                self.save_conditions()
            elif key == "hexes":
                self.save_hexes()
            elif key == "skills_to_rupt":
                self.save_skills_to_rupt()
            else:
                self.document.set(HEROES_SECTION, key, str(value))

            self._cache[key] = value

    def save_if_changed(self) -> None:
        if any(getattr(self, key) != self._cache[key] for key in self.tracked_keys):
            self.save()


# Whether the heroes and the pet part run, per account, like the widget on/off they replace.
# The options above stay global, as Hero Helper kept them.
ENABLED_SECTION = "Enabled"
HEROES = "heroes"
PETS = "pets"

# Where the widget manager kept each old widget's on/off, read once to seed the switches.
_WIDGET_MANAGER_FILE = "Widgets/WidgetManager/WidgetManager.ini"
_OLD_WIDGET_SECTIONS = {
    HEROES: "Widget:Automation\\Enhancements/HeroHelper.py",
    PETS: "Widget:Automation\\Enhancements/Pet Helper.py",
}


def is_enabled(part: str) -> bool:
    """True when ``part`` (HEROES or PETS) runs on this account; False until the account is known."""
    document = Settings(SETTINGS_FILE, "account")
    if not document.is_ready():
        return False
    if not document.has(ENABLED_SECTION, part):
        old = Settings(_WIDGET_MANAGER_FILE, "account")
        document.set(ENABLED_SECTION, part, old.get_bool(_OLD_WIDGET_SECTIONS[part], "enabled", False))
    return document.get_bool(ENABLED_SECTION, part, False)


def set_enabled(part: str, enabled: bool) -> None:
    Settings(SETTINGS_FILE, "account").set(ENABLED_SECTION, part, bool(enabled))


_settings: HeroesAndPetsSettings | None = None


def get_settings() -> HeroesAndPetsSettings:
    """The one settings object, made on first use."""
    global _settings
    if _settings is None:
        _settings = HeroesAndPetsSettings()
    return _settings
