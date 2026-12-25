"""Open the chests in Barbarous Shore, from Camp Hojanu."""

from py4gw.builds._shared.build_danger_helper import BuildDangerHelper
from py4gw.builds.assassin.a_e.shadow_form_barbarous_shore import SF_Assassin_Barbarous
from py4gw.builds.dervish.d_a.shadow_form_barbarous_shore import SF_Derv_Barbarous
from py4gw.widgets.farming.chest_runs._shared.chest_runs import ChestRun
from py4gw.widgets.farming.chest_runs.barbarous_shore.utils.inventory_utils import filter_valuable_inscription_type
from py4gw.widgets.farming.chest_runs.barbarous_shore.utils.inventory_utils import filter_valuable_rune_type
from py4gw.widgets.farming.chest_runs.barbarous_shore.utils.inventory_utils import filter_valuable_weapon_type

CAMP_HOJANU = 376
BARBAROUS_SHORE = 375
CORSAIRS = ([5099, 5110, 5094, 5102, 5101, 5080, 5083, 5081], "Corsair")
CRIPPLING_ENEMIES = (CORSAIRS, ([4955], "Mesa"))
CASTERS = (CORSAIRS, ([4980], "Iboga"))
PATH = [
    (-14616, 8558),
    (-15474, 4744),
    (-16036, 3647),
    (-14193, 4443),
    (-9489, 1759),
    (-13644, -1846),
    (-11687, -5170),
    (-13006, -9314),
    (-14329, -11996),
    (-16625, -14953),
    (-16042, -15539),
    (-7940, -11834),
    (-6941, -7614),
]


def is_valuable(item_id: int) -> bool:
    return (
        filter_valuable_weapon_type(item_id)
        or filter_valuable_rune_type(item_id)
        or filter_valuable_inscription_type(item_id)
    )


def leave_outpost(bot) -> None:
    bot.Move.XYAndExitMap(-12636, 16906, target_map_id=BARBAROUS_SHORE)


def walk_out_and_back(bot) -> None:
    """A resign then ends next to the portal."""
    leave_outpost(bot)
    bot.Wait.ForTime(350)
    bot.Move.XYAndExitMap(-14707, 18571, target_map_id=CAMP_HOJANU)


run = ChestRun(
    "Barbarous Shore Chestrun",
    outpost=CAMP_HOJANU,
    enter=leave_outpost,
    path=PATH,
    merchant=(-17174, 19180),
    builds={
        "Dervish": lambda: SF_Derv_Barbarous(BuildDangerHelper(CRIPPLING_ENEMIES, CASTERS)),
        "Assassin": lambda: SF_Assassin_Barbarous(BuildDangerHelper(CRIPPLING_ENEMIES)),
    },
    is_valuable=is_valuable,
    chest_distance=4000,
    healers_wait_at=(-12323, 17313),
    prepare=walk_out_and_back,
    cupcake=False,
)
main = run.main
configure = run.configure
