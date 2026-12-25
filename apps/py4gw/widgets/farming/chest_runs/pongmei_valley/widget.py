"""Open the chests in Pongmei Valley, from Maatu Keep."""

from py4gw.builds._shared.build_danger_helper import BuildDangerHelper
from py4gw.builds.assassin.a_e.shadow_form_hells_precipice import SF_Assassin_Hells_Precipice
from py4gw.widgets.farming.chest_runs._shared.chest_runs import ChestRun

ENEMIES = (([3768, 3774, 4096, 4076, 3787, 4248], "Pongmei"),)  # They cripple, knock down and cast.
PATH = [
    (-12529.30, 380.60),
    (-6576.30, 250.94),
    (-4640.75, -1109.55),
    (-1927.92, -506.08),
    (-383.40, 2419.55),
    (-942.53, 5764.20),
    (4463.03, 5611.61),
    (6986.71, 2235.84),
    (8983.32, -182.43),
    (12225.77, 703.96),
    (11954.12, 5828.85),
    (14140.11, 3045.75),
    (13403.77, -1254.65),
    (16097.21, -3239.54),
    (17725.88, 517.08),
    (19317.02, 2483.98),
    (21408.31, 4911.76),
]


def leave_outpost(bot) -> None:
    bot.Party.SetHardMode(True)
    bot.Move.XYAndExitMap(-13350, 11350, target_map_id=211)
    bot.Wait.ForMapLoad(211)


run = ChestRun(
    "Pongmei Chestrun",
    outpost=283,
    enter=leave_outpost,
    path=PATH,
    merchant=(6409.31, 8373.04),
    builds={"Assassin": lambda: SF_Assassin_Hells_Precipice(BuildDangerHelper(ENEMIES, ENEMIES))},
    is_valuable=lambda item_id: True,  # Everything gold or purple goes to storage.
)
main = run.main
configure = run.configure
