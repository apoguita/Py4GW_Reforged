#region AutoInventory
from typing import Optional, Callable
from .Timer import ThrottledTimer

class AutoInventoryHandler():
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(AutoInventoryHandler, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._LOOKUP_TIME:int = 15000
        self.lookup_throttle = ThrottledTimer(self._LOOKUP_TIME)

        self.runtime_initialized = False
        self.status = "Idle"
        self.outpost_handled = False
        self.module_active:bool = False
        self.module_name:str = "AutoInventoryHandler"
        self.debug_item_selection: bool = False
        
        self.id_whites:bool = False
        self.id_blues:bool = False
        self.id_purples:bool = False
        self.id_golds:bool = False
        self.id_greens:bool = False
        self.id_model_blacklist:list[int] = []  # Items that should not be identified, even if they match the ID criteria
        
        self.salvage_whites:bool = False
        self.salvage_rare_materials:bool = False
        self.salvage_blues:bool = False
        self.salvage_purples:bool = False
        self.salvage_golds:bool = False
        self.salvage_dialog_auto_handle:bool = False
        self.salvage_dialog_auto_confirm_materials:bool = False
        self.salvage_dialog_debug:bool = False
        self.salvage_dialog_strategy:int = 0
        self.salvage_dialog_fallback_index:int = 1
        self.item_type_blacklist:list[int] = [] # Item types that should not be salvaged, even if they match the salvage criteria
        self.salvage_blacklist:list[int] = []  # Items that should not be salvaged, even if they match the salvage criteria
        self.blacklisted_model_id:int = 0
        self.model_id_search:str = ""
        self.item_type_search:str = ""
        self.model_id_search_mode:int = 0  # 0 = Contains, 1 = Starts With
        self.item_type_search_mode:int = 0  # 0 = Contains, 1 = Starts With
        self.show_dialog_popup:bool = False 
        self.show_item_type_dialog:bool = False
        
        self.deposit_trophies:bool = False
        self.deposit_materials:bool = False
        self.deposit_blues:bool = False
        self.deposit_purples:bool = False
        self.deposit_golds:bool = False
        self.deposit_greens:bool = False
        self.deposit_event_items:bool = False
        self.deposit_dyes:bool = False
        self.keep_gold:int = 5000
        self.deposit_trophies_blacklist:list[int] = []  # Model IDs of trophies that should not be deposited
        self.deposit_materials_blacklist:list[int] = []  # Model IDs of materials that should not be deposited
        self.deposit_event_items_blacklist:list[int] = []  # Model IDs of event items that should not
        self.deposit_dyes_blacklist:list[int] = []  # Model IDs of dyes that should not be deposited
        self.deposit_model_blacklist:list[int] = []  # Model IDs of items that should not be deposited
        self.last_salvage_failed_item_ids: set[int] = set()

        self._initialized = True

    @property
    def initialized(self):
        # Backward-compatible alias for older callers.
        return self.runtime_initialized

    @initialized.setter
    def initialized(self, value):
        # Backward-compatible alias for older callers.
        self.runtime_initialized = value

    _ALL_RARITIES = ("White", "Blue", "Purple", "Gold", "Green")

    def _rarity_scope(self, rarities=None) -> list[str]:
        """Rarity names a legacy caller asked for; every rarity when it named none."""
        from ..enums_src.Item_enums import Rarity

        if not rarities:
            return list(self._ALL_RARITIES)
        names: list[str] = []
        for rarity in rarities:
            if isinstance(rarity, Rarity):
                names.append(rarity.name)
            elif isinstance(rarity, str) and rarity in Rarity.__members__:
                names.append(rarity)
        return names

    @staticmethod
    def _run(tree):
        from ..routines_src.yield_src.helpers import _run_bt_tree

        yield from _run_bt_tree(tree, throttle_ms=100)

    def IdentifyItems(self, progress_callback: Optional[Callable[[float], None]] = None, log: bool = False, item_ids=None, rarities=None):
        """Legacy wrapper: System Settings Identification identifies by the player's rules.

        item_ids or rarities only narrow the pass. This handler's own id_* toggles are
        no longer read; the System Settings Identification page owns them.
        """
        from ..routines_src.behaviourtrees_src.items import BTItems

        self.status = "Identifying"
        yield from self._run(BTItems.IdentifyInventoryItems(
            rarities=self._rarity_scope(rarities),
            item_ids=None if item_ids is None else list(item_ids),
            log=log,
        ))
        if progress_callback:
            progress_callback(1.0)
        self.status = "Idle"

    def SalvageItems(self, progress_callback: Optional[Callable[[float], None]] = None, log: bool = False, item_ids=None, rarities=None, preferred_kit_id: Optional[int] = None, allow_unidentified_nonwhite: bool = False, respect_settings: bool = True, timeout_ms_per_item: int = 5000):
        """Legacy wrapper: System Settings Salvage salvages by the player's rules.

        item_ids or rarities only narrow the pass; kit choice, keep list and salvage
        mode belong to System Settings, so preferred_kit_id, allow_unidentified_nonwhite,
        respect_settings and timeout_ms_per_item are kept for existing callers only.
        """
        from ..routines_src.behaviourtrees_src.items import BTItems

        self.status = "Salvaging"
        yield from self._run(BTItems.SalvageInventoryItems(
            rarities=self._rarity_scope(rarities),
            item_ids=None if item_ids is None else list(item_ids),
            log=log,
        ))
        if progress_callback:
            progress_callback(1.0)
        self.status = "Idle"

    def DepositItemsAuto(self):
        """Disabled since the handler was deprecated; storage rules are not handled here."""
        return
        yield

    def IDAndSalvageItems(self, progress_callback: Optional[Callable[[float], None]] = None):
        """Legacy wrapper: System Settings identifies, then salvages, by the player's rules."""
        yield from self.IdentifyItems()
        if progress_callback:
            progress_callback(0.5)
        yield from self.SalvageItems()
        if progress_callback:
            progress_callback(1.0)

    def IDSalvageDepositItems(self):
        """Legacy wrapper: identify and salvage through System Settings; deposits stay disabled."""
        yield from self.IDAndSalvageItems()


#endregion
