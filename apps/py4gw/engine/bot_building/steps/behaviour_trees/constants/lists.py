"""The consumables of a full upkeep."""

from py4gw.engine.game_data.consumables import CONSET_MODELS
from py4gw.engine.game_data.consumables import PCON_MODELS
from py4gw.engine.game_data.model_enums import ModelID

CONSUMABLE_UPKEEPS=(*CONSET_MODELS, *PCON_MODELS, ModelID.Four_Leaf_Clover.value, ModelID.Honeycomb.value)


CONSET_UPKEEPS = CONSET_MODELS