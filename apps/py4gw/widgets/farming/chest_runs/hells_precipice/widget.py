"""Open the chests in Hell's Precipice."""

from py4gw.builds._shared.build_danger_helper import BuildDangerHelper
from py4gw.builds.assassin.a_e.shadow_form_hells_precipice import SF_Assassin_Hells_Precipice
from py4gw.engine.game.Item import Item
from py4gw.widgets.farming.chest_runs._shared.chest_runs import ChestRun

MAGMA_SHIELD = 344
RAVEN_STAFF = 2247
CRIPPLING_ENEMIES = (
    ([5099, 5110, 5094, 5102, 5101, 5080, 5083, 5081], "Corsair"),
    ([4955], "Mesa"),
)
PATH = [
    (2996.16, 199.50),
    (2681.12, -1627.27),
    (3791.65, -3430.60),
    (3205.93, -5282.41),
    (4322.38, -6969.52),
    (5626, -7737),
    (3075.48, -7503.17),
    (3359.40, -9605.17),
    (3620, -10628),
    (2758.16, -11911.89),
    (1819.95, -13427.39),
    (4871, -12312),
    (5978.84, -13503.22),
    (6089.90, -15081.02),
    (5307.29, -15902.45),
    (6528.93, -18036.41),
    (5747, -21759),
    (4850.03, -19614.07),
    (2240.08, -18489.29),
    (-296.57, -18578.34),
    (-1262.25, -22250.32),
    (-3855.55, -22154.95),
    (-4397.11, -18186.83),
    (-6233.95, -18857.85),
    (-7954.08, -19951.78),
    (-8249.37, -16664.31),
]


def is_valuable(item_id: int) -> bool:
    item = Item.item_instance(item_id)
    return item.model_id in (MAGMA_SHIELD, RAVEN_STAFF) and item.is_rarity_gold


def enter_mission(bot) -> None:
    bot.Party.SetHardMode(True)
    bot.Map.EnterChallenge(delay=2000, target_map_id=124)
    bot.Wait.ForMapLoad(124)


run = ChestRun(
    "Hell's Precipice Chestrun",
    outpost=124,
    enter=enter_mission,
    path=PATH,
    merchant=(6409.31, 8373.04),
    builds={"Assassin": lambda: SF_Assassin_Hells_Precipice(BuildDangerHelper(CRIPPLING_ENEMIES))},
    is_valuable=is_valuable,
    healers_wait_at=(6618.97, 1343.33),
)
main = run.main
configure = run.configure
