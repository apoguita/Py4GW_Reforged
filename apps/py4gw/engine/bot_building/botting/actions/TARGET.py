"""`bot.Target`: steps that pick a target."""

#region TARGET
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingClass
    
#region TARGET
class _TARGET:
    def __init__(self, parent: "BottingClass"):
        self.parent = parent
        self._config = parent.config
        self._helpers = parent.helpers

    def Model(self, model_id:int):
        self._helpers.Target.model(model_id)
