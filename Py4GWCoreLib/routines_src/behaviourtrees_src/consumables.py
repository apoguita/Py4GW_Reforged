"""
BT routines file notes
======================

This file is both:
- part of the public BT grouped routine surface
- a discovery source for higher-level tooling

`BTConsumables` is the single library owner for consumables: the item catalog
(`CONSUMABLE_UPKEEP_PRESETS`), the use decision, and the BT nodes that run it.
Scripts (bots, HeroAI, Pycons) keep their own policy and UI and call these nodes.

Authoring and discovery conventions
-----------------------------------
- Use `PascalCase` for public/front-facing routine methods.
- Use `snake_case` for helper/internal methods.
- Use `_snake_case` for explicitly private helpers.
"""

from __future__ import annotations

from typing import Callable, Sequence, cast

from ...Agent import Agent
from ...GlobalCache import GLOBAL_CACHE
from ...Map import Map
from ...Player import Player
from ...Py4GWcorelib import ConsoleLog, Console
from ...enums import CONSUMABLE_MODELID_TO_EFFECT_NAME
from ...enums import SharedCommandType
from ...enums_src.Model_enums import ModelID
from ...GlobalCache.WhiteboardLocks import claim_consumable_use, release_consumable_use
from ...py4gwcorelib_src.BehaviorTree import BehaviorTree
from ..Checks import Checks
from .composite import BTComposite
from .items import BTItems


LogFn = Callable[[str], None]


def _noop_log(_message: str) -> None:
    return


class _CarrierUse:
    """Get one copy of a party-wide consumable used for the whole party.

    The account that claims the whiteboard consumable-use lock asks the party accounts that
    carry one of ``model_ids``, one at a time (models in the given order, local account first
    for each), through ``SharedCommandType.PCon``. Each receiver uses its own copy in the
    Messaging ``UsePcon`` handler.

    ``goal_met_fn(headless_cached_data)`` says whether the goal is reached (True), not yet
    (False), or cannot be evaluated (None, so nothing is spent). ``progress_fn``, when given, returns a value that
    rises when a use lands (party morale); a rise after a request counts as success even
    before the goal is reached, unless ``repeat_until_goal`` starts another carrier pass.
    The lock is keyed on the first model, so one list shares one lock.
    ``only_emails`` narrows the carriers to that list; None means every party account.
    """

    def __init__(
        self,
        model_ids: Sequence[int],
        goal_met_fn: Callable[[object], bool | None],
        params_fn: Callable[[int], tuple[int, int, int, int]],
        *,
        progress_fn: Callable[[], int | None] | None = None,
        only_emails: Sequence[str] | None = None,
        effect_wait_ms: int,
        debug: bool,
        repeat_until_goal: bool = False,
    ) -> None:
        self._wanted_emails = (
            {str(email or "").strip() for email in only_emails} if only_emails is not None else None
        )
        self.model_ids = [int(model_id) for model_id in model_ids if int(model_id or 0) > 0]
        self.lock_model_id = self.model_ids[0] if self.model_ids else 0
        self._goal_met_fn = goal_met_fn
        self._params_fn = params_fn
        self._progress_fn = progress_fn
        self.effect_wait_ms = max(0, int(effect_wait_ms))
        self.debug = bool(debug)
        self.repeat_until_goal = bool(repeat_until_goal)
        self._carriers: list[tuple[str, int]] | None = None
        self._index = 0
        self._sent_ms = 0
        self._waiting_for = ""
        self._progress_before: int | None = None

    @property
    def active(self) -> bool:
        return self._carriers is not None

    def _log(self, message: str) -> None:
        BTConsumables._log_debug("BTConsumables.UseFromCarrier", f"models={self.model_ids} {message}", enabled=self.debug)

    def abort(self) -> None:
        if self._carriers is not None:
            release_consumable_use(self.lock_model_id)
        self._carriers = None
        self._index = 0
        self._sent_ms = 0
        self._waiting_for = ""
        self._progress_before = None

    def _finish(self, state: BehaviorTree.NodeState, reason: str) -> BehaviorTree.NodeState:
        self._log(f"done: {state.name} ({reason})")
        self.abort()
        return state

    @staticmethod
    def _party_key() -> int:
        return int(GLOBAL_CACHE.Party.GetPartyID() or 0)

    def _find_carriers(self) -> list[tuple[str, int]]:
        from .shared import _account_emails_in_local_party

        sender_email = str(Player.GetAccountEmail() or "")
        emails = _account_emails_in_local_party(include_self=True)
        if self._wanted_emails is not None:
            emails = [email for email in emails if email in self._wanted_emails]
        emails.sort(key=lambda email: email != sender_email)
        return [
            (email, model_id)
            for model_id in self.model_ids
            for email in emails
            if GLOBAL_CACHE.ShMem.AccountHasInventoryModel(email, model_id)
        ]

    def tick(self, headless_cached_data=None) -> BehaviorTree.NodeState:
        from ...Py4GWcorelib import Utils

        goal_met = self._goal_met_fn(headless_cached_data)
        if goal_met is None:
            # The use cannot be confirmed; one carrier per party is unsafe.
            return self._finish(BehaviorTree.NodeState.FAILURE, "cannot confirm the use")
        if goal_met:
            return self._finish(BehaviorTree.NodeState.SUCCESS, "goal reached")

        party_key = self._party_key()
        hold_ms = self.effect_wait_ms + 1000
        now = int(Utils.GetBaseTimestamp())
        if self._carriers is None:
            if not self.lock_model_id or not claim_consumable_use(self.lock_model_id, party_key, hold_ms):
                # Another account is already handing this item out.
                return BehaviorTree.NodeState.FAILURE
            self._carriers = self._find_carriers()
            self._index = 0
            self._waiting_for = ""
            self._log(f"carriers={self._carriers}")
            if not self._carriers:
                return self._finish(BehaviorTree.NodeState.FAILURE, "no party account carries the item")

        if self._waiting_for:
            if self._progress_fn is not None and self._progress_before is not None:
                progress = self._progress_fn()
                if progress is not None and int(progress) > int(self._progress_before):
                    if self.repeat_until_goal:
                        self._log(
                            f"use landed from {self._waiting_for}; goal not reached, scanning carriers again"
                        )
                        self._waiting_for = ""
                        self._carriers = None
                        self._index = 0
                        self._sent_ms = 0
                        self._progress_before = None
                        return BehaviorTree.NodeState.RUNNING
                    return self._finish(BehaviorTree.NodeState.SUCCESS, f"use landed from {self._waiting_for}")
            if now - self._sent_ms < self.effect_wait_ms:
                return BehaviorTree.NodeState.RUNNING
            self._log(f"no result after {self._waiting_for}; trying the next carrier")
            self._waiting_for = ""

        if self._index >= len(self._carriers):
            return self._finish(BehaviorTree.NodeState.FAILURE, "every carrier tried")

        # Extend our hold before each request; losing it means another account took over.
        if not claim_consumable_use(self.lock_model_id, party_key, hold_ms):
            self._carriers = None
            return BehaviorTree.NodeState.FAILURE

        receiver_email, model_id = self._carriers[self._index]
        self._index += 1
        self._progress_before = self._progress_fn() if self._progress_fn is not None else None
        sender_email = str(Player.GetAccountEmail() or "")
        GLOBAL_CACHE.ShMem.SendMessage(
            sender_email,
            receiver_email,
            SharedCommandType.PCon,
            self._params_fn(model_id),
        )
        self._waiting_for = receiver_email
        self._sent_ms = now
        self._log(f"sent model={model_id} to {receiver_email}")
        return BehaviorTree.NodeState.RUNNING


class BTConsumables:
    """
    Public BT helper group for consumables: catalog, use decision, and use nodes.

    Meta:
      Expose: true
      Audience: advanced
      Display: Consumables
      Purpose: Group public BT routines that use consumables once or keep their effects up.
      UserDescription: Built-in BT helper group for pcons, conset, morale, alcohol, sweets and party items.
      Notes: Public `PascalCase` methods in this class are discovery candidates when marked exposed.
    """
    SUGAR_RUSH_SHORT_EFFECT_ID = 1860
    SUGAR_RUSH_MEDIUM_EFFECT_ID = 1323
    SUGAR_RUSH_LONG_EFFECT_ID = 1612
    SUGAR_RUSH_MAD_KING_EFFECT_ID = 3070
    SUGAR_JOLT_SHORT_EFFECT_ID = 1916
    SUGAR_JOLT_LONG_EFFECT_ID = 1933
    SUGAR_RUSH_SHORT_MS = 1 * 60 * 1000
    SUGAR_RUSH_MEDIUM_MS = 3 * 60 * 1000
    SUGAR_RUSH_LONG_MS = 5 * 60 * 1000
    SUGAR_JOLT_SHORT_MS = 2 * 60 * 1000
    SUGAR_JOLT_LONG_MS = 5 * 60 * 1000
    TONIC_TIPSINESS_EFFECT_ID = 3402
    TONIC_TIPSINESS_FALLBACK_MS = 5000
    PARTY_ITEM_DEFAULT_COOLDOWN_MS = 1000
    CRATE_FIREWORKS_DISPLAY_MS = 10 * 60 * 1000
    DISCO_BALL_DISPLAY_MS = 3 * 60 * 1000
    CARRIER_EFFECT_WAIT_MS = 1500
    # 3-point alcohol: one drink already gives the top drunk level, so a second one must wait
    # until the drunk level catches up (or this window passes).
    STRONG_ALCOHOL_MODEL_IDS = frozenset({
        ModelID.Aged_Dwarven_Ale.value,
        ModelID.Aged_Hunters_Ale.value,
        ModelID.Bottle_Of_Grog.value,
        ModelID.Flask_Of_Firewater.value,
        ModelID.Keg_Of_Aged_Hunters_Ale.value,
        ModelID.Krytan_Brandy.value,
        ModelID.Spiked_Eggnog.value,
    })
    STRONG_ALCOHOL_PENDING_MS = 3000
    # Shared by every alcohol upkeep in this client: no drink while one is still settling.
    _alcohol_pending_until_ms = 0

    # Every summoning item, in the order the Messaging UseSummoningStone handler tries them.
    SUMMONING_ITEM_MODEL_IDS = (
        ModelID.Legionnaire_Summoning_Crystal.value,
        ModelID.Igneous_Summoning_Stone.value,
        ModelID.Amber_Summon.value,
        ModelID.Arctic_Summon.value,
        ModelID.Automaton_Summon.value,
        ModelID.Celestial_Summon.value,
        ModelID.Chitinous_Summon.value,
        ModelID.Cracked_Ascalonian_War_Horn.value,
        ModelID.Demonic_Summon.value,
        ModelID.Fossilized_Summon.value,
        ModelID.Frosty_Summon.value,
        ModelID.Gelatinous_Summon.value,
        ModelID.Ghastly_Summon.value,
        ModelID.Imperial_Guard_Summon.value,
        ModelID.Jadeite_Summon.value,
        ModelID.Merchant_Summon.value,
        ModelID.Mischievous_Summon.value,
        ModelID.Mysterious_Summon.value,
        ModelID.Mystical_Summon.value,
        ModelID.Shining_Blade_Summon.value,
        ModelID.Tengu_Summon.value,
        ModelID.Zaishen_Summon.value,
    )

    CONSUMABLE_UPKEEP_PRESETS = {
        "armor_of_salvation": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Armor_Of_Salvation.value,
            "effect_name": "Armor_of_Salvation_item_effect",
        },
        "essence_of_celerity": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Essence_Of_Celerity.value,
            "effect_name": "Essence_of_Celerity_item_effect",
        },
        "grail_of_might": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Grail_Of_Might.value,
            "effect_name": "Grail_of_Might_item_effect",
        },
        "blue_rock_candy": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Blue_Rock_Candy.value,
            "effect_name": "Blue_Rock_Candy_Rush",
            "require_effect_id": True,
        },
        "green_rock_candy": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Green_Rock_Candy.value,
            "effect_name": "Green_Rock_Candy_Rush",
            "require_effect_id": True,
        },
        "red_rock_candy": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Red_Rock_Candy.value,
            "effect_name": "Red_Rock_Candy_Rush",
            "require_effect_id": True,
        },
        "birthday_cupcake": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Birthday_Cupcake.value,
            "effect_name": "Birthday_Cupcake_skill",
        },
        "bowl_of_skalefin_soup": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Bowl_Of_Skalefin_Soup.value,
            "effect_name": "Skale_Vigor",
        },
        "candy_apple": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Candy_Apple.value,
            "effect_name": "Candy_Apple_skill",
        },
        "candy_corn": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Candy_Corn.value,
            "effect_name": "Candy_Corn_skill",
        },
        "drake_kabob": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Drake_Kabob.value,
            "effect_name": "Drake_Skin",
        },
        "golden_egg": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Golden_Egg.value,
            "effect_name": "Golden_Egg_skill",
        },
        "pahnai_salad": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Pahnai_Salad.value,
            "effect_name": "Pahnai_Salad_item_effect",
        },
        "slice_of_pumpkin_pie": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Slice_Of_Pumpkin_Pie.value,
            "effect_name": "Pie_Induced_Ecstasy",
        },
        "war_supplies": {
            "rule": "effect_upkeep",
            "model_id": ModelID.War_Supplies.value,
            "effect_name": "Well_Supplied",
        },
        # Heroes' Trifecta gives the whole conset; held back while any of its effects is on.
        # Effect ids from GwAu3's conset constants (Armor 2520, Grail 2521, Essence 2522).
        "heroes_trifecta": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Heroes_Trifecta.value,
            "effect_ids": [2520, 2521, 2522],
        },
        # Empowering Feast gives the summoning-free pcons; held back while any of the ones that
        # show an effect is on (GwAu3: Candy Corn 2604, Birthday Cupcake 1945, Candy Apple 2605,
        # Golden Egg 1934).
        "empowering_feast": {
            "rule": "effect_upkeep",
            "model_id": ModelID.Empowering_Feast.value,
            "effect_ids": [2604, 1945, 2605, 1934],
        },
        # Bird's Eye Compass leaves no effect: once per map, the infinite one first.
        "infinite_birds_eye_compass": {
            "rule": "once_per_map",
            "model_id": ModelID.Infinite_Birds_Eye_Compass.value,
            "once_per_map": True,
        },
        "birds_eye_compass": {
            "rule": "once_per_map",
            "model_id": ModelID.Birds_Eye_Compass.value,
            "once_per_map": True,
            "defer_to_model_ids": [ModelID.Infinite_Birds_Eye_Compass.value],
        },
        "honeycomb": {
            "rule": "party_morale",
            "model_id": ModelID.Honeycomb.value,
            "target_morale": 110,
            "party_wide_morale": True,
            "aftercast_ms": 750,
        },
        "rainbow_candy_cane": {
            "rule": "party_morale",
            "model_id": ModelID.Rainbow_Candy_Cane.value,
            "target_morale": 110,
            "party_wide_morale": True,
            "aftercast_ms": 750,
        },
        "elixir_of_valor": {
            "rule": "party_morale",
            "model_id": ModelID.Elixir_Of_Valor.value,
            "target_morale": 110,
            "party_wide_morale": True,
            "aftercast_ms": 750,
        },
        "powerstone_of_courage": {
            "rule": "party_morale",
            "model_id": ModelID.Powerstone_Of_Courage.value,
            "target_morale": 110,
            "party_wide_morale": True,
            "aftercast_ms": 750,
        },
        "four_leaf_clover": {
            "rule": "party_morale",
            "model_id": ModelID.Four_Leaf_Clover.value,
            "target_morale": 100,
            "party_wide_morale": True,
            "aftercast_ms": 750,
        },
        "oath_of_purity": {
            "rule": "party_morale",
            "model_id": ModelID.Oath_Of_Purity.value,
            "target_morale": 100,
            "party_wide_morale": True,
            "aftercast_ms": 750,
        },
        "pumpkin_cookie": {
            "rule": "self_morale",
            "model_id": ModelID.Pumpkin_Cookie.value,
            "target_morale": 110,
            "aftercast_ms": 750,
        },
        "seal_of_the_dragon_empire": {
            "rule": "self_morale",
            "model_id": ModelID.Seal_Of_The_Dragon_Empire.value,
            "target_morale": 110,
            "aftercast_ms": 750,
        },
        "shining_blade_ration": {
            "rule": "self_morale",
            "model_id": ModelID.Shining_Blade_Ration.value,
            "target_morale": 100,
            "aftercast_ms": 750,
        },
        "refined_jelly": {
            "rule": "self_morale",
            "model_id": ModelID.Refined_Jelly.value,
            "target_morale": 100,
            "aftercast_ms": 750,
        },
        "wintergreen_candy_cane": {
            "rule": "self_morale",
            "model_id": ModelID.Wintergreen_Candy_Cane.value,
            "target_morale": 100,
            "aftercast_ms": 750,
        },
        "peppermint_candy_cane": {
            "rule": "self_morale",
            "model_id": ModelID.Peppermint_Candy_Cane.value,
            "target_morale": 100,
            "aftercast_ms": 750,
        },
        "chocolate_bunny": {
            "rule": "city_speed",
            "model_id": ModelID.Chocolate_Bunny.value,
            "use_where": "outpost",
            "effect_id": SUGAR_JOLT_LONG_EFFECT_ID,
            "require_effect_id": True,
            "fallback_duration_ms": SUGAR_JOLT_LONG_MS,
        },
        "creme_brulee": {
            "rule": "city_speed",
            "model_id": ModelID.Creme_Brulee.value,
            "use_where": "outpost",
            "effect_id": SUGAR_JOLT_LONG_EFFECT_ID,
            "require_effect_id": True,
            "fallback_duration_ms": SUGAR_JOLT_LONG_MS,
        },
        "fruitcake": {
            "rule": "city_speed",
            "model_id": ModelID.Fruitcake.value,
            "use_where": "outpost",
            "effect_id": SUGAR_RUSH_MEDIUM_EFFECT_ID,
            "require_effect_id": True,
            "fallback_duration_ms": SUGAR_RUSH_MEDIUM_MS,
        },
        "jar_of_honey": {
            "rule": "city_speed",
            "model_id": ModelID.Jar_Of_Honey.value,
            "use_where": "outpost",
            "effect_id": SUGAR_RUSH_LONG_EFFECT_ID,
            "fallback_duration_ms": SUGAR_RUSH_LONG_MS,
        },
        "krytan_lokum": {
            "rule": "city_speed",
            "model_id": ModelID.Krytan_Lokum.value,
            "use_where": "outpost",
            "effect_ids": [
                SUGAR_RUSH_SHORT_EFFECT_ID,
                SUGAR_RUSH_MEDIUM_EFFECT_ID,
                SUGAR_RUSH_LONG_EFFECT_ID,
                SUGAR_RUSH_MAD_KING_EFFECT_ID,
            ],
            "fallback_duration_ms": SUGAR_RUSH_MEDIUM_MS,
        },
        "mandragor_root_cake": {
            "rule": "city_speed",
            "model_id": ModelID.Mandragor_Root_Cake.value,
            "use_where": "outpost",
            "effect_ids": [
                SUGAR_RUSH_SHORT_EFFECT_ID,
                SUGAR_RUSH_MEDIUM_EFFECT_ID,
                SUGAR_RUSH_LONG_EFFECT_ID,
                SUGAR_RUSH_MAD_KING_EFFECT_ID,
            ],
            "fallback_duration_ms": SUGAR_RUSH_MEDIUM_MS,
        },
        "delicious_cake": {
            "rule": "city_speed",
            "model_id": ModelID.Delicious_Cake.value,
            "use_where": "outpost",
            "effect_ids": [
                SUGAR_RUSH_SHORT_EFFECT_ID,
                SUGAR_RUSH_MEDIUM_EFFECT_ID,
                SUGAR_RUSH_LONG_EFFECT_ID,
                SUGAR_RUSH_MAD_KING_EFFECT_ID,
            ],
            "fallback_duration_ms": SUGAR_RUSH_MEDIUM_MS,
        },
        "minitreat_of_purity": {
            "rule": "city_speed",
            "model_id": ModelID.Minitreat_Of_Purity.value,
            "use_where": "outpost",
            "effect_ids": [
                SUGAR_RUSH_SHORT_EFFECT_ID,
                SUGAR_RUSH_MEDIUM_EFFECT_ID,
                SUGAR_RUSH_LONG_EFFECT_ID,
                SUGAR_RUSH_MAD_KING_EFFECT_ID,
            ],
            "fallback_duration_ms": SUGAR_RUSH_MEDIUM_MS,
        },
        "red_bean_cake": {
            "rule": "city_speed",
            "model_id": ModelID.Red_Bean_Cake.value,
            "use_where": "outpost",
            "effect_id": SUGAR_RUSH_MEDIUM_EFFECT_ID,
            "require_effect_id": True,
            "fallback_duration_ms": SUGAR_RUSH_MEDIUM_MS,
        },
        "sugary_blue_drink": {
            "rule": "city_speed",
            "model_id": ModelID.Sugary_Blue_Drink.value,
            "use_where": "outpost",
            "effect_id": SUGAR_JOLT_SHORT_EFFECT_ID,
            "fallback_duration_ms": SUGAR_JOLT_SHORT_MS,
        },
        "aged_dwarven_ale": {
            "rule": "alcohol",
            "model_id": ModelID.Aged_Dwarven_Ale.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "aged_hunters_ale": {
            "rule": "alcohol",
            "model_id": ModelID.Aged_Hunters_Ale.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "bottle_of_grog": {
            "rule": "alcohol",
            "model_id": ModelID.Bottle_Of_Grog.value,
            "effect_name": "Yo_Ho_Ho_and_a_Bottle_of_Grog",
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "flask_of_firewater": {
            "rule": "alcohol",
            "model_id": ModelID.Flask_Of_Firewater.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "keg_of_aged_hunters_ale": {
            "rule": "alcohol",
            "model_id": ModelID.Keg_Of_Aged_Hunters_Ale.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "krytan_brandy": {
            "rule": "alcohol",
            "model_id": ModelID.Krytan_Brandy.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "spiked_eggnog": {
            "rule": "alcohol",
            "model_id": ModelID.Spiked_Eggnog.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "bottle_of_rice_wine": {
            "rule": "alcohol",
            "model_id": ModelID.Bottle_Of_Rice_Wine.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "eggnog": {
            "rule": "alcohol",
            "model_id": ModelID.Eggnog.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "dwarven_ale": {
            "rule": "alcohol",
            "model_id": ModelID.Dwarven_Ale.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "hard_apple_cider": {
            "rule": "alcohol",
            "model_id": ModelID.Hard_Apple_Cider.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "hunters_ale": {
            "rule": "alcohol",
            "model_id": ModelID.Hunters_Ale.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "bottle_of_juniberry_gin": {
            "rule": "alcohol",
            "model_id": ModelID.Bottle_Of_Juniberry_Gin.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "shamrock_ale": {
            "rule": "alcohol",
            "model_id": ModelID.Shamrock_Ale.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "bottle_of_vabbian_wine": {
            "rule": "alcohol",
            "model_id": ModelID.Bottle_Of_Vabbian_Wine.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "vial_of_absinthe": {
            "rule": "alcohol",
            "model_id": ModelID.Vial_Of_Absinthe.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "witchs_brew": {
            "rule": "alcohol",
            "model_id": ModelID.Witchs_Brew.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "zehtukas_jug": {
            "rule": "alcohol",
            "model_id": ModelID.Zehtukas_Jug.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "battle_isle_iced_tea": {
            "rule": "alcohol",
            "model_id": ModelID.Battle_Isle_Iced_Tea.value,
            "use_where": "both",
            "target_alcohol_level": 2,
        },
        "bottle_rocket": {
            "rule": "party_item",
            "model_id": ModelID.Bottle_Rocket.value,
            "use_where": "party_items",
            "party_points": 1,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
        "champagne_popper": {
            "rule": "party_item",
            "model_id": ModelID.Champagne_Popper.value,
            "use_where": "party_items",
            "party_points": 1,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
        "ghost_in_the_box": {
            "rule": "party_item",
            "model_id": ModelID.Ghost_In_The_Box.value,
            "use_where": "party_items",
            "party_points": 1,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
        "snowman_summoner": {
            "rule": "party_item",
            "model_id": ModelID.Snowman_Summoner.value,
            "use_where": "party_items",
            "party_points": 1,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
        "sparkler": {
            "rule": "party_item",
            "model_id": ModelID.Sparkler.value,
            "use_where": "party_items",
            "party_points": 1,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
        "squash_serum": {
            "rule": "party_item",
            "model_id": ModelID.Squash_Serum.value,
            "use_where": "party_items",
            "party_points": 1,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
        "beetle_juice_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Beetle_Juice_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "cottontail_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Cottontail_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "frosty_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Frosty_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "mischievous_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Mischievious_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "sinister_automatonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Sinister_Automatonic_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "transmogrifier_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Transmogrifier_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "yuletide_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Yuletide_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "cerebral_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Cerebral_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "searing_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Searing_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "abyssal_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Abyssal_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "unseen_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Unseen_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "phantasmal_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Phantasmal_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "automatonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Automatonic_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "boreal_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Boreal_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "trapdoor_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Trapdoor_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "macabre_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Macabre_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "skeletonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Skeletonic_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "gelatinous_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Gelatinous_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "abominable_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Abominable_Tonic.value,
            "use_where": "party_items",
            "party_points": 2,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "minutely_mad_king_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Minutely_Mad_King_Tonic.value,
            "use_where": "party_items",
            "party_points": 3,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "zaishen_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Zaishen_Tonic.value,
            "use_where": "party_items",
            "party_points": 3,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "mysterious_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Mysterious_Tonic.value,
            "use_where": "party_items",
            "party_points": 5,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "spooky_tonic": {
            "rule": "party_tonic",
            "model_id": ModelID.Spooky_Tonic.value,
            "use_where": "party_items",
            "party_points": 25,
            "blocked_effect_id": TONIC_TIPSINESS_EFFECT_ID,
            "fallback_duration_ms": TONIC_TIPSINESS_FALLBACK_MS,
        },
        "crate_of_fireworks": {
            "rule": "party_item",
            "model_id": ModelID.Crate_Of_Fireworks.value,
            # Wiki: "This item can only be used in a guild hall."
            "use_where": "guild_hall",
            "party_points": 3,
            "fallback_duration_ms": CRATE_FIREWORKS_DISPLAY_MS,
        },
        "disco_ball": {
            "rule": "party_item",
            "model_id": ModelID.Disco_Ball.value,
            # Wiki: "This item can only be used in towns, outposts, and guild halls."
            "use_where": "town_or_guild_hall",
            "party_points": 7,
            "fallback_duration_ms": DISCO_BALL_DISPLAY_MS,
        },
        "party_beacon": {
            "rule": "party_item",
            "model_id": ModelID.Party_Beacon.value,
            "use_where": "party_items",
            "party_points": 50,
            "fallback_duration_ms": PARTY_ITEM_DEFAULT_COOLDOWN_MS,
        },
    }

    @staticmethod
    def _service_tick_due(node: BehaviorTree.Node, state_key: str, check_interval_ms: int) -> bool:
        from ...Py4GWcorelib import Utils

        state = node.blackboard.setdefault(
            state_key,
            {
                "last_attempt_ms": 0,
            },
        )
        now = int(Utils.GetBaseTimestamp())
        if now - int(state["last_attempt_ms"]) < max(0, int(check_interval_ms)):
            return False
        state["last_attempt_ms"] = now
        return True

    @staticmethod
    def _can_run_local_consumable_service() -> bool:
        if Map.IsMapLoading() or not Checks.Map.MapValid() or not Map.IsMapReady():
            return False
        if Agent.IsDead(Player.GetAgentID()):
            return False
        return True

    @staticmethod
    def _can_use_consumable_here(use_where: str) -> bool:
        use_where = str(use_where or "explorable").strip().lower()
        if use_where == "both":
            return Map.IsExplorable() or Map.IsOutpost()
        if use_where in ("outpost", "city", "town"):
            return Map.IsOutpost()
        if use_where == "guild_hall":
            return Map.IsGuildHall()
        if use_where == "town_or_guild_hall":
            return Map.IsOutpost() or Map.IsGuildHall()
        if use_where in ("party_items", "any"):
            return Map.IsExplorable() or Map.IsOutpost()
        return Map.IsExplorable()

    @staticmethod
    def _min_party_morale() -> int | None:
        try:
            entries = GLOBAL_CACHE.ShMem.GetSharedPartyMorale() or []
            valid_morale = [int(morale) for _, morale in entries if int(morale or 0) > 0]
            if not valid_morale:
                return None
            return min(valid_morale)
        except Exception:
            return None

    @staticmethod
    def _effect_goal(effect_ids_fn: Callable[[], list[int]]) -> Callable[[object], bool | None]:
        """Carrier goal: any of the effects shows on the local player; None without an effect id."""
        def _goal(headless_cached_data: object = None) -> bool | None:
            effect_ids = effect_ids_fn()
            if not effect_ids:
                return None
            return BTConsumables._has_any_shared_effect_for_agent(
                Player.GetAgentID(), effect_ids, headless_cached_data=headless_cached_data
            )
        return _goal

    @staticmethod
    def _party_morale_goal(target_morale: int) -> Callable[[object], bool | None]:
        """Carrier goal: the lowest party morale reached the target; None when morale is unknown."""
        def _goal(_headless_cached_data: object = None) -> bool | None:
            party_morale = BTConsumables._min_party_morale()
            if party_morale is None:
                return None
            return party_morale >= int(target_morale)
        return _goal

    @staticmethod
    def _log_debug(source: str, message: str, *, enabled: bool) -> None:
        if not enabled:
            return
        ConsoleLog(source, message, Console.MessageType.Debug, log=True)

    @staticmethod
    def _get_shared_effect_ids_for_agent(agent_id: int, headless_cached_data=None) -> set[int]:
        resolved_agent_id = int(agent_id or 0)
        if resolved_agent_id <= 0:
            return set()

        accounts = []
        if headless_cached_data is not None:
            accounts = list(getattr(getattr(headless_cached_data, "party", None), "accounts", {}).values())
        if not accounts:
            accounts = list(GLOBAL_CACHE.ShMem.GetAllAccountData() or [])

        for account in accounts:
            account_agent_id = int(getattr(getattr(account, "AgentData", None), "AgentID", 0) or 0)
            if account_agent_id != resolved_agent_id:
                continue
            buffs = getattr(getattr(getattr(account, "AgentData", None), "Buffs", None), "Buffs", [])
            return {
                int(getattr(buff, "SkillId", 0) or 0)
                for buff in buffs
                if int(getattr(buff, "SkillId", 0) or 0) > 0
            }
        return set()

    @staticmethod
    def _has_any_shared_effect_for_agent(agent_id: int, effect_ids: list[int], headless_cached_data=None) -> bool:
        shared_effect_ids = BTConsumables._get_shared_effect_ids_for_agent(agent_id, headless_cached_data=headless_cached_data)
        return any(int(effect_id) > 0 and int(effect_id) in shared_effect_ids for effect_id in effect_ids)

    @staticmethod
    def _get_alcohol_level() -> int:
        try:
            import PyEffects

            return int(PyEffects.PyEffects.GetAlcoholLevel() or 0)
        except Exception:
            return 0


    @staticmethod
    def _shared_player_morale() -> int | None:
        """This account's morale as published to shared memory, or None when unavailable."""
        try:
            raw_entries = list(GLOBAL_CACHE.ShMem.GetSharedPartyMorale() or [])
        except Exception:
            return None
        player_agent_id = int(Player.GetAgentID() or 0)
        return next(
            (int(morale) for agent_id, morale in raw_entries if int(agent_id or 0) == player_agent_id and int(morale or 0) > 0),
            None,
        )

    @staticmethod
    def _preset_for_model(model_id: int) -> dict | None:
        """The catalog entry for a model id, or None when the catalog does not list it."""
        for candidate in BTConsumables.CONSUMABLE_UPKEEP_PRESETS.values():
            candidate_model_id = candidate.get("model_id")
            if isinstance(candidate_model_id, int) and int(candidate_model_id) == int(model_id):
                return candidate
        return None

    @staticmethod
    def _find_inventory_item_by_model_id(model_id: int) -> int:
        return int(GLOBAL_CACHE.Inventory.GetFirstModelID(int(model_id)) or 0)


    @staticmethod
    def consumable_specs(mode: str) -> list[tuple[int, str]]:
        """(model_id, effect_name) pairs for a consumable mode: "conset", "pcons", or all."""
        conset = [
            (int(ModelID.Essence_Of_Celerity.value), "Essence_of_Celerity_item_effect"),
            (int(ModelID.Grail_Of_Might.value), "Grail_of_Might_item_effect"),
            (int(ModelID.Armor_Of_Salvation.value), "Armor_of_Salvation_item_effect"),
        ]
        pcons = [
            (int(ModelID.Birthday_Cupcake.value), "Birthday_Cupcake_skill"),
            (int(ModelID.Golden_Egg.value), "Golden_Egg_skill"),
            (int(ModelID.Candy_Corn.value), "Candy_Corn_skill"),
            (int(ModelID.Candy_Apple.value), "Candy_Apple_skill"),
            (int(ModelID.Slice_Of_Pumpkin_Pie.value), "Pie_Induced_Ecstasy"),
            (int(ModelID.Drake_Kabob.value), "Drake_Skin"),
            (int(ModelID.Bowl_Of_Skalefin_Soup.value), "Skale_Vigor"),
            (int(ModelID.Pahnai_Salad.value), "Pahnai_Salad_item_effect"),
            (int(ModelID.War_Supplies.value), "Well_Supplied"),
        ]
        if mode == "conset":
            return conset
        if mode == "pcons":
            return pcons
        return conset + pcons

    @staticmethod
    def normalize_consumable_mode(raw_mode: object, default: str = "all") -> str:
        token = str(raw_mode or default).strip().lower()
        aliases = {
            "all": "all",
            "all_consumables": "all",
            "consumables": "all",
            "use_all": "all",
            "cons": "conset",
            "conset": "conset",
            "pcon": "pcons",
            "pcons": "pcons",
            "essence": "essence",
            "essence_of_celerity": "essence",
            "grail": "grail",
            "grail_of_might": "grail",
            "armor": "armor",
            "armor_of_salvation": "armor",
        }
        return aliases.get(token, "")

    @staticmethod
    def local_effect_active(effect_id: int) -> bool:
        if effect_id <= 0:
            return False
        try:
            return bool(GLOBAL_CACHE.Effects.HasEffect(Player.GetAgentID(), effect_id))
        except Exception:
            return False

    @staticmethod
    def use_local_consumable(model_id: int, effect_id: int) -> bool:
        if BTConsumables.local_effect_active(effect_id):
            return False
        try:
            item_id = int(GLOBAL_CACHE.Inventory.GetFirstModelID(model_id) or 0)
            if item_id <= 0:
                return False
            GLOBAL_CACHE.Inventory.UseItem(item_id)
            return True
        except Exception:
            return False

    @staticmethod
    def should_skip_local_consumable_for_non_leader(*, leader_only: bool, log: LogFn | None = None) -> bool:
        log_fn = log or _noop_log
        if not leader_only:
            return False
        try:
            from ...Party import Party

            if not Party.IsPartyLoaded():
                return False
            if int(Party.GetPlayerCount() or 0) <= 1:
                return False
            if not Party.IsPartyLeader():
                log_fn("use_consumables local execution skipped on non-leader account (leader_only=true).")
                return True
        except Exception as exc:
            log_fn(f"use_consumables leader_only guard failed: {exc}")
        return False

    # How a drink is picked among several (order_alcohol):
    #   smooth: the weakest drink that reaches the target, else the strongest;
    #   strong_first: strongest first; weak_first: drinks that do not overshoot, weakest first.
    ALCOHOL_PREFERENCES = ("smooth", "strong_first", "weak_first")

    @staticmethod
    def alcohol_points(model_id: int) -> int:
        """Drunk levels one drink adds: 3 for strong alcohol, 1 for the rest."""
        return 3 if int(model_id) in BTConsumables.STRONG_ALCOHOL_MODEL_IDS else 1

    @staticmethod
    def order_alcohol(
        model_ids: list[int],
        current_level: int,
        target_level: int,
        preference: str = "smooth",
    ) -> list[int]:
        """The given drinks in the order to try them to move current_level toward target_level.

        Ties keep the given order. preference is one of ALCOHOL_PREFERENCES.
        """
        drinks = list(dict.fromkeys(int(model_id) for model_id in model_ids if int(model_id) > 0))
        points = {model_id: BTConsumables.alcohol_points(model_id) for model_id in drinks}
        if preference == "strong_first":
            return sorted(drinks, key=lambda model_id: -points[model_id])
        if preference == "weak_first":
            missing = max(0, int(target_level) - int(current_level))
            fits = [model_id for model_id in drinks if points[model_id] <= missing]
            rest = [model_id for model_id in drinks if points[model_id] > missing]
            return sorted(fits, key=lambda model_id: points[model_id]) + sorted(rest, key=lambda model_id: points[model_id])
        reaching = [model_id for model_id in drinks if min(5, int(current_level) + points[model_id]) >= int(target_level)]
        short = [model_id for model_id in drinks if model_id not in reaching]
        return sorted(reaching, key=lambda model_id: points[model_id]) + sorted(short, key=lambda model_id: -points[model_id])

    # What one self morale item does (wiki in-game text), on the 100-based morale scale
    # Player.GetMorale uses (100 = no boost or penalty, 110 = +10% boost, 40 = -60% DP):
    #   "boost": +10% morale (a boost first works off any death penalty);
    #   "dp": removes 15% death penalty; "dp_all": removes all death penalty.
    SELF_MORALE_ITEM_EFFECTS: dict[int, str] = {
        ModelID.Pumpkin_Cookie.value: "boost",
        ModelID.Seal_Of_The_Dragon_Empire.value: "boost",
        ModelID.Refined_Jelly.value: "dp",
        ModelID.Wintergreen_Candy_Cane.value: "dp",
        ModelID.Shining_Blade_Ration.value: "dp",
        ModelID.Peppermint_Candy_Cane.value: "dp_all",
    }

    @staticmethod
    def project_self_morale(model_id: int, morale: int) -> int:
        """Morale after using one self morale item at the given morale (unchanged for other items)."""
        morale = max(40, min(110, int(morale)))
        effect = BTConsumables.SELF_MORALE_ITEM_EFFECTS.get(int(model_id))
        if effect == "boost":
            return min(110, morale + 10)
        if effect == "dp":
            return morale if morale >= 100 else min(100, morale + 15)
        if effect == "dp_all":
            return max(100, morale)
        return morale

    @staticmethod
    def plan_self_morale(
        current_morale: int,
        target_morale: int,
        stock: dict[int, int],
        order: Sequence[int] = (),
        *,
        min_boost_gain: int = 0,
        min_dp_gain: int = 15,
        max_items: int = 8,
    ) -> list[int]:
        """Self morale items to use, in order, to bring current_morale closest to target_morale.

        stock maps model id to how many are on hand. The best plan lands nearest the target,
        then uses fewer full-DP removals, fewer items, and items earlier in order. An item is
        only used when it moves morale: a boost by at least min_boost_gain toward the target,
        a DP removal by at least min_dp_gain (so a 15% removal is not spent on 5%).
        Returns [] when nothing beats using nothing.
        """
        current = max(40, min(110, int(current_morale)))
        target = max(40, min(110, int(target_morale)))
        effects = BTConsumables.SELF_MORALE_ITEM_EFFECTS
        counts = {int(m): max(0, int(c)) for m, c in stock.items() if int(m) in effects and int(c) > 0}
        if current >= target or not counts:
            return []
        rank_of = {int(m): i for i, m in enumerate(order)}

        def rank(model_id: int) -> int:
            return rank_of.get(model_id, len(rank_of))

        def score(final: int, plan: list[int]) -> tuple:
            return (
                abs(target - final),
                max(0, target - final),
                max(0, final - target),
                sum(1 for m in plan if effects[m] == "dp_all"),
                len(plan),
                rank(plan[0]) if plan else len(rank_of) + 1,
                tuple(rank(m) for m in plan),
            )

        candidates = sorted(counts, key=rank)
        depth_limit = min(int(max_items), max(1, sum(counts.values())))
        baseline = score(current, [])
        best: tuple[tuple, list[int]] | None = None

        def search(morale: int, plan: list[int]) -> None:
            nonlocal best
            if plan:
                plan_score = score(morale, plan)
                if plan_score < baseline and (best is None or plan_score < best[0]):
                    best = (plan_score, list(plan))
            if len(plan) >= depth_limit or morale >= target:
                return
            for model_id in candidates:
                if counts[model_id] <= 0:
                    continue
                projected = BTConsumables.project_self_morale(model_id, morale)
                if projected <= morale:
                    continue
                if effects[model_id] == "boost":
                    if min(projected, target) - morale < int(min_boost_gain):
                        continue
                elif projected - morale < int(min_dp_gain):
                    continue
                counts[model_id] -= 1
                plan.append(model_id)
                search(projected, plan)
                plan.pop()
                counts[model_id] += 1

        search(current, [])
        return [] if best is None else best[1]

    @staticmethod
    def send_consumable_to_accounts(model_id: int, effect_id: int, *, include_self: bool = False) -> list[tuple[str, int]]:
        # Same map instance means map, region, district and language; map id alone
        # matches other districts. Isolated accounts are already excluded here.
        from Py4GWCoreLib.HeroAI.utils import SameMapAsAccount

        sender_email = str(Player.GetAccountEmail() or "")
        refs: list[tuple[str, int]] = []
        for account in GLOBAL_CACHE.ShMem.GetAllAccountData():
            email = str(getattr(account, "AccountEmail", "") or "")
            if not email or (email == sender_email and not include_self):
                continue
            if not SameMapAsAccount(account):
                continue
            idx = GLOBAL_CACHE.ShMem.SendMessage(
                sender_email,
                email,
                SharedCommandType.PCon,
                (int(model_id), int(effect_id), 0, 0),
            )
            refs.append((email, int(idx)))
        return refs


    @staticmethod
    def Use(
        modelID_or_encStr: int | str,
        effect_name: str = "",
        aftercast_ms: int = 100,
    ) -> BehaviorTree:
        """
        Build a tree that uses a single consumable item when runtime checks allow it.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Use Consumable
          Purpose: Use one consumable item with map, life-state, and active-effect checks.
          UserDescription: Use this when you want to consume one item safely without duplicating active effects.
          Notes: Succeeds quietly when the effect is already active or the item is missing.
        """
        def _use_consumable(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            from ..Checks import Checks
            from ...Map import Map

            if not Checks.Map.MapValid():
                return BehaviorTree.NodeState.FAILURE

            if not Map.IsExplorable():
                return BehaviorTree.NodeState.FAILURE

            if Agent.IsDead(Player.GetAgentID()):
                return BehaviorTree.NodeState.FAILURE

            resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
            resolved_effect_name = effect_name or CONSUMABLE_MODELID_TO_EFFECT_NAME.get(int(resolved_model_id), "")

            if resolved_effect_name:
                effect_id = GLOBAL_CACHE.Skill.GetID(resolved_effect_name)
                if GLOBAL_CACHE.Effects.HasEffect(Player.GetAgentID(), effect_id):
                    return BehaviorTree.NodeState.SUCCESS

            item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(resolved_model_id)
            if item_id == 0:
                return BehaviorTree.NodeState.SUCCESS

            GLOBAL_CACHE.Inventory.UseItem(item_id)
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"Consumables.Use({modelID_or_encStr})",
                action_fn=_use_consumable,
                aftercast_ms=aftercast_ms,
            )
        )

    @staticmethod
    def UseList(
        consumable_effects: Sequence[tuple[int | str, str]],
        aftercast_ms: int = 100,
    ) -> BehaviorTree:
        """
        Build a tree that uses a list of consumables with per-item checks.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Use Consumables
          Purpose: Use several consumables safely through individual checked BT item nodes.
          UserDescription: Use this when you want a batch consumable pass that skips active or missing effects/items.
          Notes: Internally composes `Use` nodes into a sequence.
        """
        return BTComposite.Sequence(
            *[
                BTConsumables.Use(
                    model_id,
                    effect_name,
                    aftercast_ms=aftercast_ms,
                )
                for model_id, effect_name in consumable_effects
            ],
            name="Consumables.UseList",
        )


    @staticmethod
    def Upkeep(
        modelID_or_encStr: int,
        effect_name: str = "",
        *,
        effect_id: int = 0,
        effect_ids: list[int] | None = None,
        require_effect_id: bool = False,
        use_where: str = "explorable",
        target_morale: int | None = None,
        party_wide_morale: bool = False,
        target_alcohol_level: int | None = None,
        blocked_effect_id: int = 0,
        fallback_duration_ms: int = 0,
        check_interval_ms: int = 5000,
        aftercast_ms: int = 500,
        defer_to_model_ids: Sequence[int] | None = None,
        once_per_map: bool = False,
        single_carrier: bool = False,
        only_emails: Sequence[str] | None = None,
        debug: bool = False,
    ) -> BehaviorTree:
        """
        Build a background service tree that keeps one consumable effect active in explorable maps.

        `defer_to_model_ids` holds this one back while any of those models is in the local
        inventory, for "use A, else B" pairs such as Heroes' Trifecta before a separate conset.
        `once_per_map` uses the consumable once per map instead of keeping an effect up, for
        items such as a Bird's Eye Compass that leave no effect to track; it counts only a
        use sent while the local inventory holds the model.
        `single_carrier` is for party-wide effects (conset, Heroes' Trifecta): instead of asking
        every account that lacks the effect, one account at a time is asked to use one copy,
        coordinated through the whiteboard consumable-use lock (see `UseFromCarrier`).
        `only_emails` narrows the accounts that are sent the item to that list; None means every
        account. Pass only this account's email to keep the upkeep to this account and its own copy.

        Meta:
          Expose: true
          Audience: advanced
          Display: Consumable Upkeep
          Purpose: Run a generic consumable upkeep service for any model/effect pair.
          UserDescription: Use this as a service tree when you want a consumable to be used automatically while exploring.
          Notes: Supports effect, morale, alcohol, outpost sweet, party item, and fallback-duration consumable guards.
        """
        preset = BTConsumables._preset_for_model(int(modelID_or_encStr))
        if preset is not None:
            effect_name = effect_name or str(preset.get("effect_name", "") or "")
            effect_id = int(effect_id or preset.get("effect_id", 0) or 0)
            if effect_ids is None:
                effect_ids = list(preset.get("effect_ids", []) or [])
            require_effect_id = bool(require_effect_id or preset.get("require_effect_id", False))
            use_where = str(preset.get("use_where", use_where) or use_where)
            if target_morale is None and preset.get("target_morale") is not None:
                target_morale = int(preset["target_morale"])
            party_wide_morale = bool(party_wide_morale or preset.get("party_wide_morale", False))
            if target_alcohol_level is None and preset.get("target_alcohol_level") is not None:
                target_alcohol_level = int(preset["target_alcohol_level"])
            blocked_effect_id = int(blocked_effect_id or preset.get("blocked_effect_id", 0) or 0)
            fallback_duration_ms = int(fallback_duration_ms or preset.get("fallback_duration_ms", 0) or 0)
            check_interval_ms = int(preset.get("check_interval_ms", check_interval_ms) or check_interval_ms)
            aftercast_ms = int(preset.get("aftercast_ms", aftercast_ms) or aftercast_ms)
            if defer_to_model_ids is None:
                raw_defer = preset.get("defer_to_model_ids", [])
                defer_to_model_ids = raw_defer if isinstance(raw_defer, list) else []
            once_per_map = bool(once_per_map or preset.get("once_per_map", False))

        resolved_model_id = BTItems._resolve_model_id_value(modelID_or_encStr)
        resolved_effect_name = effect_name or CONSUMABLE_MODELID_TO_EFFECT_NAME.get(int(resolved_model_id), "")
        configured_effect_ids = tuple(int(value) for value in (effect_ids or []) if int(value or 0) > 0)
        deferred_model_ids = tuple(int(value) for value in (defer_to_model_ids or []) if int(value or 0) > 0)
        wanted_emails = (
            {str(email or "").strip() for email in only_emails}
            if only_emails is not None
            else None
        )
        service_key = (
            f"upkeep_service:consumable:{resolved_model_id}:{resolved_effect_name}:{effect_id}:{configured_effect_ids}:"
            f"{use_where}:{target_morale}:{target_alcohol_level}:{blocked_effect_id}:{fallback_duration_ms}:"
            f"{deferred_model_ids}:{once_per_map}"
        )

        def _effect_upkeep_ids() -> list[int]:
            ids = [int(effect_id)] if int(effect_id or 0) > 0 else []
            ids.extend(configured_effect_ids)
            if resolved_effect_name:
                skill_id = int(GLOBAL_CACHE.Skill.GetID(resolved_effect_name) or 0)
                if skill_id > 0:
                    ids.append(skill_id)
            return ids

        def _base_runtime_blocks_use() -> bool:
            if not BTConsumables._can_run_local_consumable_service():
                return True
            if not BTConsumables._can_use_consumable_here(use_where):
                return True
            return False

        def _use_attempt_throttle_blocks_use(node: BehaviorTree.Node) -> bool:
            return not BTConsumables._service_tick_due(node, service_key, check_interval_ms)

        def _effect_upkeep_blocks_use(node: BehaviorTree.Node) -> bool:
            active_effect_ids = _effect_upkeep_ids()
            if require_effect_id and not active_effect_ids:
                return True
            headless_cached_data = node.blackboard.get("headless_heroai_cached_data")
            if active_effect_ids and BTConsumables._has_any_shared_effect_for_agent(
                Player.GetAgentID(),
                active_effect_ids,
                headless_cached_data=headless_cached_data,
            ):
                return True
            return False

        def _morale_blocks_use() -> bool:
            if target_morale is None:
                return False

            if not party_wide_morale:
                shared_player_morale = BTConsumables._shared_player_morale()
                if shared_player_morale is None:
                    return True
                return int(shared_player_morale) >= int(target_morale)

            party_morale = BTConsumables._min_party_morale()
            if party_morale is None:
                return True
            return party_morale >= int(target_morale)

        def _alcohol_blocks_use() -> bool:
            from ...Py4GWcorelib import Utils

            if target_alcohol_level is None:
                return False
            if BTConsumables._get_alcohol_level() >= int(target_alcohol_level):
                BTConsumables._alcohol_pending_until_ms = 0
                return True
            return int(Utils.GetBaseTimestamp()) < int(BTConsumables._alcohol_pending_until_ms)

        def _record_alcohol_use() -> None:
            from ...Py4GWcorelib import Utils

            if target_alcohol_level is None:
                return
            pending_ms = (
                BTConsumables.STRONG_ALCOHOL_PENDING_MS
                if int(resolved_model_id) in BTConsumables.STRONG_ALCOHOL_MODEL_IDS
                else int(aftercast_ms)
            )
            BTConsumables._alcohol_pending_until_ms = int(Utils.GetBaseTimestamp()) + int(pending_ms)

        def _blocked_effect_blocks_use(node: BehaviorTree.Node) -> bool:
            if int(blocked_effect_id or 0) <= 0:
                return False
            headless_cached_data = node.blackboard.get("headless_heroai_cached_data")
            return BTConsumables._has_any_shared_effect_for_agent(
                Player.GetAgentID(),
                [int(blocked_effect_id)],
                headless_cached_data=headless_cached_data,
            )

        def _fallback_duration_blocks_use(node: BehaviorTree.Node) -> bool:
            if int(fallback_duration_ms or 0) <= 0:
                return False
            state = node.blackboard.setdefault(service_key, {})
            last_used_ms = int(state.get("last_used_ms", 0) or 0)
            if last_used_ms <= 0:
                return False
            from ...Py4GWcorelib import Utils

            return int(Utils.GetBaseTimestamp()) - last_used_ms < int(fallback_duration_ms)

        def _record_fallback_duration_start(node: BehaviorTree.Node) -> None:
            if int(fallback_duration_ms or 0) <= 0:
                return
            from ...Py4GWcorelib import Utils

            state = node.blackboard.setdefault(service_key, {})
            state["last_used_ms"] = int(Utils.GetBaseTimestamp())

        def _deferred_model_blocks_use() -> bool:
            return any(
                BTConsumables._find_inventory_item_by_model_id(model_id) != 0 for model_id in deferred_model_ids
            )

        def _once_per_map_state(node: BehaviorTree.Node) -> dict[str, int]:
            return cast("dict[str, int]", node.blackboard.setdefault(service_key, {}))

        def _once_per_map_blocks_use(node: BehaviorTree.Node) -> bool:
            if not once_per_map:
                return False
            state = _once_per_map_state(node)
            return int(state.get("used_map_id", 0) or 0) == int(Map.GetMapID() or 0) and int(
                state.get("used_instance_uptime_ms", 0) or 0
            ) <= int(Map.GetInstanceUptime() or 0)

        def _record_once_per_map_use(node: BehaviorTree.Node) -> None:
            if not once_per_map:
                return
            if BTConsumables._find_inventory_item_by_model_id(int(resolved_model_id)) == 0:
                return
            state = _once_per_map_state(node)
            state["used_map_id"] = int(Map.GetMapID() or 0)
            state["used_instance_uptime_ms"] = int(Map.GetInstanceUptime() or 0)

        def _broadcast_consumable_message(node: BehaviorTree.Node) -> bool:
            sender_email = str(Player.GetAccountEmail() or "")
            if not sender_email:
                return False

            skill_id = int(GLOBAL_CACHE.Skill.GetID(resolved_effect_name) or 0)
            params = (int(resolved_model_id), skill_id, 0, 0)

            headless_cached_data = node.blackboard.get("headless_heroai_cached_data")
            if headless_cached_data is not None:
                targets = list(getattr(getattr(headless_cached_data, "party", None), "accounts", {}).values())
            else:
                targets = list(GLOBAL_CACHE.ShMem.GetAllAccountData() or [])

            if not targets:
                return False

            filter_effect_ids = tuple(effect_id for effect_id in _effect_upkeep_ids() if int(effect_id) > 0)
            sent_any = False
            target_debug_rows: list[str] = []
            for account in targets:
                account_email = str(getattr(account, "AccountEmail", "") or "")
                if not account_email:
                    continue
                if wanted_emails is not None and account_email not in wanted_emails:
                    continue
                agent_id = int(getattr(getattr(account, "AgentData", None), "AgentID", 0) or 0)
                account_morale = int(getattr(getattr(account, "AgentData", None), "Morale", 0) or 0)

                if target_morale is not None:
                    if account_morale <= 0:
                        target_debug_rows.append(
                            f"skip:{account_email}:agent={agent_id}:morale={account_morale}:reason=no_shared_morale"
                        )
                        continue
                    if account_morale >= int(target_morale):
                        target_debug_rows.append(
                            f"skip:{account_email}:agent={agent_id}:morale={account_morale}:reason=morale_capped"
                        )
                        continue

                account_effect_ids: set[int] = set()
                if filter_effect_ids and agent_id > 0:
                    try:
                        from Py4GWCoreLib.HeroAI.utils import GetEffectAndBuffIds

                        account_effect_ids = {int(value) for value in GetEffectAndBuffIds(agent_id, cached_data=headless_cached_data) if int(value) > 0}
                    except Exception:
                        buffs = getattr(getattr(getattr(account, "AgentData", None), "Buffs", None), "Buffs", [])
                        account_effect_ids = {int(getattr(buff, "SkillId", 0) or 0) for buff in buffs if int(getattr(buff, "SkillId", 0) or 0) > 0}

                if filter_effect_ids and any(effect_id in account_effect_ids for effect_id in filter_effect_ids):
                    target_debug_rows.append(
                        f"skip:{account_email}:agent={agent_id}:effects={sorted(account_effect_ids)}"
                    )
                    continue
                GLOBAL_CACHE.ShMem.SendMessage(sender_email, account_email, SharedCommandType.PCon, params)
                target_debug_rows.append(
                    f"send:{account_email}:agent={agent_id}:effects={sorted(account_effect_ids)}"
                )
                sent_any = True
            BTConsumables._log_debug(
                "BTConsumables.Upkeep",
                (
                    f"Broadcast decision: model={int(resolved_model_id)} sender={sender_email} "
                    f"effect_name={resolved_effect_name or '<none>'} effect_ids={list(filter_effect_ids)} "
                    f"target_morale={target_morale} "
                    f"results=[{'; '.join(target_debug_rows) or '<none>'}]"
                ),
                enabled=debug,
            )
            return sent_any

        carrier: _CarrierUse | None = None
        if single_carrier:
            if target_morale is not None and party_wide_morale:
                carrier = _CarrierUse(
                    [int(resolved_model_id)],
                    BTConsumables._party_morale_goal(int(target_morale)),
                    lambda model_id: (int(model_id), 0, 0, 0),
                    progress_fn=BTConsumables._min_party_morale,
                    effect_wait_ms=BTConsumables.CARRIER_EFFECT_WAIT_MS,
                    debug=debug,
                )
            else:
                carrier = _CarrierUse(
                    [int(resolved_model_id)],
                    BTConsumables._effect_goal(_effect_upkeep_ids),
                    lambda model_id: (
                        int(model_id),
                        int(GLOBAL_CACHE.Skill.GetID(resolved_effect_name) or 0) if resolved_effect_name else 0,
                        0,
                        0,
                    ),
                    effect_wait_ms=BTConsumables.CARRIER_EFFECT_WAIT_MS,
                    debug=debug,
                )

        def _tick_consumable_service(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if _base_runtime_blocks_use():
                if carrier is not None:
                    carrier.abort()
                BTConsumables._log_debug(
                    "BTConsumables.Upkeep",
                    (
                        f"Base runtime blocked: model={int(resolved_model_id)} map_loading={Map.IsMapLoading()} "
                        f"map_valid={Checks.Map.MapValid()} map_ready={Map.IsMapReady()} "
                        f"player_dead={Agent.IsDead(Player.GetAgentID())}"
                    ),
                    enabled=debug,
                )
                return BehaviorTree.NodeState.RUNNING

            # A carrier hand-out in progress keeps ticking every frame until it settles.
            if carrier is not None and carrier.active:
                carrier.tick(node.blackboard.get("headless_heroai_cached_data"))
                return BehaviorTree.NodeState.RUNNING

            if _use_attempt_throttle_blocks_use(node):
                return BehaviorTree.NodeState.RUNNING

            # "Use A, else B": wait while a preferred consumable is still in the inventory.
            if _deferred_model_blocks_use():
                return BehaviorTree.NodeState.RUNNING

            # Once-per-map consumables: nothing to track, so one use per map instance.
            if _once_per_map_blocks_use(node):
                return BehaviorTree.NodeState.RUNNING

            # Morale / death-penalty consumables: Honeycomb-style party morale and self-only morale.
            if _morale_blocks_use():
                return BehaviorTree.NodeState.RUNNING

            # Alcohol consumables: maintain drunk level instead of checking a normal skill effect.
            if _alcohol_blocks_use():
                BTConsumables._log_debug(
                    "BTConsumables.Upkeep",
                    (
                        f"Alcohol blocked use: model={int(resolved_model_id)} "
                        f"alcohol_level={BTConsumables._get_alcohol_level()} target={target_alcohol_level}"
                    ),
                    enabled=debug,
                )
                return BehaviorTree.NodeState.RUNNING

            # Party item / tonic lockouts: wait while the blocking effect is active.
            if _blocked_effect_blocks_use(node):
                BTConsumables._log_debug(
                    "BTConsumables.Upkeep",
                    f"Blocked-effect prevented use: model={int(resolved_model_id)} blocked_effect_id={int(blocked_effect_id)}",
                    enabled=debug,
                )
                return BehaviorTree.NodeState.RUNNING

            # Consumables without reliable effect visibility: local cooldown after a successful use attempt.
            if _fallback_duration_blocks_use(node):
                BTConsumables._log_debug(
                    "BTConsumables.Upkeep",
                    (
                        f"Fallback duration blocked use: model={int(resolved_model_id)} "
                        f"fallback_duration_ms={int(fallback_duration_ms)}"
                    ),
                    enabled=debug,
                )
                return BehaviorTree.NodeState.RUNNING

            if carrier is not None:
                carrier.tick(node.blackboard.get("headless_heroai_cached_data"))
                return BehaviorTree.NodeState.RUNNING

            if _broadcast_consumable_message(node):
                _record_fallback_duration_start(node)
                _record_once_per_map_use(node)
                _record_alcohol_use()
                return BehaviorTree.NodeState.RUNNING

            return BehaviorTree.NodeState.RUNNING

        return BehaviorTree(
            BehaviorTree.ConditionNode(
                name=f"Consumables.Upkeep({resolved_model_id})",
                condition_fn=_tick_consumable_service,
            )
        )

    @staticmethod
    def UseFromCarrier(
        modelID_or_encStr: int | Sequence[int],
        effect_name: str = "",
        *,
        effect_id: int = 0,
        effect_ids: list[int] | None = None,
        target_party_morale: int | None = None,
        only_emails: Sequence[str] | None = None,
        use_where: str = "",
        effect_wait_ms: int = 0,
        debug: bool = False,
        repeat_until_goal: bool = False,
    ) -> BehaviorTree:
        """
        Build a tree that gets one copy of a party-wide consumable used for the whole party.

        The party accounts that carry the item are asked one at a time (this account first)
        until the result shows. A whiteboard lock makes sure only one account hands the item
        out at a time. Given a list of models, they are tried in order and share one lock.

        The result is the item's effect on the local player (effect ids default to the catalog
        entry of the first model), or, with `target_party_morale`, the lowest party morale
        reaching that target; a morale rise after a request also counts as one use landed.
        With `repeat_until_goal`, a target-morale rise below the target starts another
        carrier pass until the target is reached or no carrier can make further progress.
        `only_emails` narrows the carriers to that list; None means every party account.
        `use_where` defaults to the catalog.

        Meta:
          Expose: true
          Audience: advanced
          Display: Use Consumable From Carrier
          Purpose: Use one party-wide consumable (conset, Heroes' Trifecta, party morale items) from whichever party account carries it.
          UserDescription: Use this when one item applies to the whole party and only one account should spend a copy.
          Notes: Succeeds when the effect or morale shows; fails when no account carries the item, no account produced the result, the result cannot be read, or another account is already handing it out.
        """
        raw_models = [modelID_or_encStr] if isinstance(modelID_or_encStr, (int, str)) else list(modelID_or_encStr)
        resolved_model_ids = [int(BTItems._resolve_model_id_value(model)) for model in raw_models]
        resolved_model_ids = [model_id for model_id in resolved_model_ids if model_id > 0]
        resolved_model_id = resolved_model_ids[0] if resolved_model_ids else 0
        preset = BTConsumables._preset_for_model(resolved_model_id) or {}
        resolved_effect_name = (
            effect_name
            or str(preset.get("effect_name", "") or "")
            or CONSUMABLE_MODELID_TO_EFFECT_NAME.get(resolved_model_id, "")
        )
        resolved_use_where = str(use_where or preset.get("use_where", "explorable") or "explorable")
        configured_effect_ids = [int(value) for value in (effect_ids or preset.get("effect_ids", []) or []) if int(value or 0) > 0]
        fixed_effect_id = int(effect_id or preset.get("effect_id", 0) or 0)

        def _effect_ids() -> list[int]:
            ids = [fixed_effect_id] if fixed_effect_id > 0 else []
            ids.extend(configured_effect_ids)
            if resolved_effect_name:
                skill_id = int(GLOBAL_CACHE.Skill.GetID(resolved_effect_name) or 0)
                if skill_id > 0:
                    ids.append(skill_id)
            return ids

        if target_party_morale is not None:
            carrier = _CarrierUse(
                resolved_model_ids,
                BTConsumables._party_morale_goal(int(target_party_morale)),
                lambda model_id: (int(model_id), 0, 0, 0),
                progress_fn=BTConsumables._min_party_morale,
                only_emails=only_emails,
                effect_wait_ms=int(effect_wait_ms or BTConsumables.CARRIER_EFFECT_WAIT_MS),
                debug=debug,
                repeat_until_goal=repeat_until_goal,
            )
        else:
            effect_skill_id = (
                lambda: int(GLOBAL_CACHE.Skill.GetID(resolved_effect_name) or 0) if resolved_effect_name else 0
            )
            carrier = _CarrierUse(
                resolved_model_ids,
                BTConsumables._effect_goal(_effect_ids),
                lambda model_id: (int(model_id), effect_skill_id(), 0, 0),
                only_emails=only_emails,
                effect_wait_ms=int(effect_wait_ms or BTConsumables.CARRIER_EFFECT_WAIT_MS),
                debug=debug,
                repeat_until_goal=repeat_until_goal,
            )

        def _use_from_carrier(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            if not BTConsumables._can_run_local_consumable_service() or not BTConsumables._can_use_consumable_here(resolved_use_where):
                carrier.abort()
                return BehaviorTree.NodeState.FAILURE
            return carrier.tick(node.blackboard.get("headless_heroai_cached_data"))

        return BehaviorTree(
            BehaviorTree.ActionNode(
                name=f"Consumables.UseFromCarrier({resolved_model_id})",
                action_fn=_use_from_carrier,
            )
        )
