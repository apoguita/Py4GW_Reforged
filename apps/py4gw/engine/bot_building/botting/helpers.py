"""Groups the `helper_modules` for `bot.helpers`."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.Botting import BottingClass  # for type checkers only

    from .helpers import BottingHelpers  # for type checkers only


from py4gw.engine.bot_building.botting.helper_modules.Events import _Events
from py4gw.engine.bot_building.botting.helper_modules.Items import _Items
from py4gw.engine.bot_building.botting.helper_modules.Merchant import _Merchant
from py4gw.engine.bot_building.botting.helper_modules.Move import _Move
from py4gw.engine.bot_building.botting.helper_modules.Multibox import _Multibox
from py4gw.engine.bot_building.botting.helper_modules.Party import _Party
from py4gw.engine.bot_building.botting.helper_modules.Player import _Player
from py4gw.engine.bot_building.botting.helper_modules.Restock import _Restock
from py4gw.engine.bot_building.botting.helper_modules.Skills import _Skills
from py4gw.engine.bot_building.botting.helper_modules.States import _States
from py4gw.engine.bot_building.botting.helper_modules.Target import _Target
from py4gw.engine.bot_building.botting.helper_modules.UI import _UI
from py4gw.engine.bot_building.botting.helper_modules.Upkeepers import _Upkeepers


class BottingHelpers:
    from py4gw.engine.basics.Color import Color
    def __init__(self, parent: "BottingClass"):
        self.parent = parent
        self._config = parent.config
        self.Events = _Events(self)
        self.Items = _Items(self)
        self.Merchant = _Merchant(self)
        self.Move = _Move(self)
        self.Multibox = _Multibox(self)
        self.Party = _Party(self)
        self.Player = _Player(self)
        self.Restock = _Restock(self)
        self.Skills = _Skills(self)
        self.States = _States(self)
        self.Target = _Target(self)
        self.UI = _UI(self)
        self.Upkeepers = _Upkeepers(self)

    
