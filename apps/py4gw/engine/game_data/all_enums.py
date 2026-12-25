"""Every enum about the game in one import."""

from py4gw.engine.game_data.calendar_enums import EVENTS
from py4gw.engine.game_data.calendar_enums import MONTHS
from py4gw.engine.game_data.calendar_enums import NICHOLAS_CYCLE
from py4gw.engine.game_data.calendar_enums import PVE_WEEKLY_BONUSES
from py4gw.engine.game_data.calendar_enums import PVP_WEEKLY_BONUSES
from py4gw.engine.game_data.calendar_enums import YEARS
from py4gw.engine.game_data.calendar_enums import ZAISHEN_BOUNTY
from py4gw.engine.game_data.calendar_enums import ZAISHEN_COMBAT
from py4gw.engine.game_data.calendar_enums import ZAISHEN_MISSION
from py4gw.engine.game_data.calendar_enums import ZAISHEN_REFERENCE_DATE
from py4gw.engine.game_data.calendar_enums import ZAISHEN_VANQUISH
from py4gw.engine.game_data.consumables import CONSUMABLE_MODELID_TO_EFFECT_NAME
from py4gw.engine.game_data.event_enums import EVENT_TYPE_DESCRIPTORS
from py4gw.engine.game_data.event_enums import CombatEventDescriptor
from py4gw.engine.game_data.event_enums import EventFieldRole
from py4gw.engine.game_data.event_enums import EventType
from py4gw.engine.game_data.event_enums import coerce_event_type
from py4gw.engine.game_data.event_enums import get_event_descriptor
from py4gw.engine.game_data.event_enums import get_event_type_label
from py4gw.engine.game_data.event_enums import get_event_type_name
from py4gw.engine.game_data.game_data_enums import CAP_EXPERIENCE
from py4gw.engine.game_data.game_data_enums import CAP_STEP
from py4gw.engine.game_data.game_data_enums import EXPERIENCE_PROGRESSION
from py4gw.engine.game_data.game_data_enums import Ailment
from py4gw.engine.game_data.game_data_enums import Allegiance
from py4gw.engine.game_data.game_data_enums import AllegianceNames
from py4gw.engine.game_data.game_data_enums import Attribute
from py4gw.engine.game_data.game_data_enums import AttributeNames
from py4gw.engine.game_data.game_data_enums import DamageType
from py4gw.engine.game_data.game_data_enums import DyeColor
from py4gw.engine.game_data.game_data_enums import FactionAllegiance
from py4gw.engine.game_data.game_data_enums import FactionType
from py4gw.engine.game_data.game_data_enums import Inscription
from py4gw.engine.game_data.game_data_enums import Profession
from py4gw.engine.game_data.game_data_enums import Profession_Names
from py4gw.engine.game_data.game_data_enums import ProfessionShort
from py4gw.engine.game_data.game_data_enums import ProfessionShort_Names
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.game_data_enums import Reduced_Ailment
from py4gw.engine.game_data.game_data_enums import SkillType
from py4gw.engine.game_data.game_data_enums import Weapon
from py4gw.engine.game_data.game_data_enums import Weapon_Names
from py4gw.engine.game_data.game_data_enums import WeaporReq
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.game_data.hero_enums import PetBehavior
from py4gw.engine.game_data.item_enums import Bags
from py4gw.engine.game_data.item_enums import IdentifyAllType
from py4gw.engine.game_data.item_enums import ItemType
from py4gw.engine.game_data.item_enums import Rarity
from py4gw.engine.game_data.item_enums import SalvageAllType
from py4gw.engine.game_data.map_enums import InstanceType
from py4gw.engine.game_data.map_enums import InstanceTypeName
from py4gw.engine.game_data.map_enums import explorable_name_to_id
from py4gw.engine.game_data.map_enums import explorables
from py4gw.engine.game_data.map_enums import name_to_map_id
from py4gw.engine.game_data.map_enums import outpost_name_to_id
from py4gw.engine.game_data.map_enums import outposts
from py4gw.engine.game_data.model_enums import AgentModelID
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.model_enums import PetModelID
from py4gw.engine.game_data.model_enums import SpiritModelID
from py4gw.engine.game_data.packet_enums import CTO_OPCODES
from py4gw.engine.game_data.packet_enums import CTO_OPCODES_BY_NAME
from py4gw.engine.game_data.packet_enums import get_opcode_header
from py4gw.engine.game_data.packet_enums import get_opcode_name
from py4gw.engine.game_data.player_enums import PlayerStatus
from py4gw.engine.game_data.quest_enums import QUEST_DATA
from py4gw.engine.game_data.quest_enums import QUEST_NAMES
from py4gw.engine.game_data.quest_enums import get_quest_id
from py4gw.engine.game_data.quest_enums import get_quest_ids
from py4gw.engine.game_data.quest_enums import get_quest_name
from py4gw.engine.game_data.region_enums import Campaign
from py4gw.engine.game_data.region_enums import CampaignName
from py4gw.engine.game_data.region_enums import Continent
from py4gw.engine.game_data.region_enums import ContinentName
from py4gw.engine.game_data.region_enums import District
from py4gw.engine.game_data.region_enums import DistrictName
from py4gw.engine.game_data.region_enums import Language
from py4gw.engine.game_data.region_enums import RegionType
from py4gw.engine.game_data.region_enums import RegionTypeName
from py4gw.engine.game_data.region_enums import ServerLanguage
from py4gw.engine.game_data.region_enums import ServerLanguageName
from py4gw.engine.game_data.region_enums import ServerRegionName
from py4gw.engine.game_data.title_enums import TITLE_CATEGORIES
from py4gw.engine.game_data.title_enums import TITLE_NAME
from py4gw.engine.game_data.title_enums import TITLE_TIERS
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.game_data.ui_enums import AntiAliasing
from py4gw.engine.game_data.ui_enums import BoolPreference
from py4gw.engine.game_data.ui_enums import ChatChannel
from py4gw.engine.game_data.ui_enums import ControlAction
from py4gw.engine.game_data.ui_enums import EnumPreference
from py4gw.engine.game_data.ui_enums import FlagPreference
from py4gw.engine.game_data.ui_enums import FrameLimiter
from py4gw.engine.game_data.ui_enums import ImguiFonts
from py4gw.engine.game_data.ui_enums import InGameClockMode
from py4gw.engine.game_data.ui_enums import InterfaceSize
from py4gw.engine.game_data.ui_enums import NumberPreference
from py4gw.engine.game_data.ui_enums import Reflections
from py4gw.engine.game_data.ui_enums import ShaderQuality
from py4gw.engine.game_data.ui_enums import ShadowQuality
from py4gw.engine.game_data.ui_enums import StringPreference
from py4gw.engine.game_data.ui_enums import TerrainQuality
from py4gw.engine.game_data.ui_enums import TextureQuality
from py4gw.engine.game_data.ui_enums import UIMessage
from py4gw.engine.game_data.ui_enums import WindowID

__all__ = [
    # game_data_enums
    "Ailment",
    "Allegiance",
    "AllegianceNames",
    "FactionAllegiance",
    "FactionType",
    "Attribute",
    "AttributeNames",
    "DamageType",
    "DyeColor",
    "Inscription",
    "Profession",
    "Profession_Names",
    "ProfessionShort",
    "ProfessionShort_Names",
    "Range",
    "Reduced_Ailment",
    "SkillType",
    "Weapon",
    "Weapon_Names",
    "WeaporReq",
    "CAP_EXPERIENCE",
    "CAP_STEP",
    "EXPERIENCE_PROGRESSION",

    # hero_enums
    "HeroType",
    "PetBehavior",

    # item_enums
    "Bags",
    "IdentifyAllType",
    "ItemType",
    "Rarity",
    "SalvageAllType",

    # map_enums
    "explorable_name_to_id",
    "explorables",
    "name_to_map_id",
    "outpost_name_to_id",
    "outposts",
    "InstanceType",
    "InstanceTypeName",

    # model_enums
    "AgentModelID",
    "ModelID",
    "PetModelID",
    "SpiritModelID",

    # packet_enums
    "CTO_OPCODES",
    "CTO_OPCODES_BY_NAME",
    "get_opcode_header",
    "get_opcode_name",

    # player_enums
    "PlayerStatus",

    # quest_enums
    "QUEST_DATA",
    "QUEST_NAMES",
    "get_quest_id",
    "get_quest_ids",
    "get_quest_name",

    # region_enums
    "Campaign",
    "CampaignName",
    "Continent",
    "ContinentName",
    "District",
    "Language",
    "RegionType",
    "RegionTypeName",
    "ServerLanguage",
    "ServerLanguageName",
    "ServerRegionName",
    "DistrictName",

    # title_enums
    "TITLE_NAME",
    "TitleID",
    "TITLE_TIERS",
    "TITLE_CATEGORIES",

    # ui_enums
    "ChatChannel",
    "ControlAction",
    "EnumPreference",
    "FlagPreference",
    "ImguiFonts",
    "NumberPreference",
    "StringPreference",
    "UIMessage",
    "WindowID",
    "InGameClockMode",
    "InterfaceSize",
    "AntiAliasing",
    "TerrainQuality",
    "Reflections",
    "TextureQuality",
    "ShadowQuality",
    "ShaderQuality",
    "FrameLimiter",
    "BoolPreference",
    
    # calendar_enums
    "YEARS",
    "MONTHS",
    "EVENTS",
    "PVE_WEEKLY_BONUSES",
    "PVP_WEEKLY_BONUSES",
    "NICHOLAS_CYCLE",
    "ZAISHEN_REFERENCE_DATE",
    "ZAISHEN_MISSION",
    "ZAISHEN_BOUNTY",
    "ZAISHEN_COMBAT",
    "ZAISHEN_VANQUISH",
    
    # event_enums
    "CombatEventDescriptor",
    "EVENT_TYPE_DESCRIPTORS",
    "EventFieldRole",
    "EventType",
    "coerce_event_type",
    "get_event_descriptor",
    "get_event_type_label",
    "get_event_type_name",
    "CONSUMABLE_MODELID_TO_EFFECT_NAME",
]
