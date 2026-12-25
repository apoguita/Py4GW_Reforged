import os

import PySystem

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.widgets.endgame.vanquishing._shared.multibox_vanquish import HOUSE_ZU_HELTZER
from py4gw.widgets.endgame.vanquishing._shared.multibox_vanquish import MultiboxVanquish

TEXTURE = os.path.join(PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "hearts_of_the_north", "VQ_Helmet.png")
FERNDALE = 210
KURZICK_PRIEST = (-12909.00, 15616.00)

Vanquish_Path: list[tuple[float, float]] = [
    (-9358.26, 12733.01),
    (-11763.50, 6875.62),
    (-8343.50, 10348.14),
    (-9358.26, 12733.01),
    (-11057.97, 20483.20),
    (-5486.26, 18571.37),
    (-5214.33, 15808.12),
    (-3129.34, 15116.34),
    (-1997.73, 19808.71),
    (937.34, 14460.03),
    (-1552.20, 12181.78),
    (-418.83, 9722.58),
    (1623.41, 11681.61),
    (2353.03, 8665.77),
    (3497.35, 7112.98),
    (4920.25, 14639.28),
    (4777.39, 8038.80),
    (6225.68, 14860.03),
    (7747.10, 12009.60),
    (9991.06, 11601.30),
    (9188.73, 16076.83),
    (12075.11, 18961.69),
    (11635.97, 9944.48),
    (3388.01, 5963.63),
    (-2324.46, 224.24),
    (4964.69, 4695.06),
    (5032.51, 4820.28),
    (5238.35, 4587.86),
    (5450.09, 4452.25),
    (5670.98, 4332.43),
    (5890.77, 4202.19),
    (6131.49, 4119.66),
    (6385.12, 4102.94),
    (6637.95, 4107.18),
    (6891.35, 4115.85),
    (7148.72, 4108.70),
    (7395.43, 4065.94),
    (7541.51, 4000.25),
    (9769.06, 3201.43),
    (11953.75, 9212.22),
    (14419.30, 1311.15),
    (8990.68, 518.77),
    (9532.74, -2186.87),
    (5588.56, -1831.51),
    (4358.47, -3596.96),
    (2391.71, -3199.59),
    (-811.80, -2427.94),
    (4681.77, -12246.70),
    (8444.18, -11786.52),
    (8241.50, -13956.31),
    (10657.37, -17255.84),
    (14073.04, -19839.37),
    (3291.92, -13745.13),
    (3629.04, -14834.70),
    (-7260.26, -18284.58),
    (1653.33, -10685.74),
    (-531.23, -10904.48),
    (-114.91, -9269.86),
    (-2798.66, -7118.50),
    (-7398.05, -6884.35),
    (-9947.11, -8920.49),
    (-8121.48, -5619.89),
    (-2614.03, -5811.48),
    (-2540.95, -3791.90),
    (-5708.50, -3462.03),
    (-7744.69, -4578.63),
    (-8614.02, -3314.33),
    (-8487.01, -3092.58),
    (-8337.43, -2889.49),
    (-8168.50, -2701.54),
    (-7991.30, -2515.37),
    (-7816.38, -2332.85),
    (-7641.11, -2152.10),
    (-7460.12, -1976.07),
    (-7276.71, -1803.74),
    (-7090.80, -1629.06),
    (-6903.61, -1455.82),
    (-6720.03, -1286.00),
    (-6534.74, -1114.59),
    (-6348.03, -941.87),
    (-6144.84, -792.52),
    (-5925.72, -668.20),
    (-5847.54, -626.60),
    (-4026.24, 152.70),
    (-10708.04, 1472.96),
    (-12390.78, 6997.02),
    (-10708.04, 1472.96),
    (-4870.12, 3132.08),
    (-4187.85, 6256.14),
    (-828.52, 8779.88),
    (-6834.56, 8525.84),
    (-1292.07, 14085.61),
]


def bot_routine(bot: Botting) -> None:
    vanquish.prepare(HOUSE_ZU_HELTZER, party_reset_mode="keep")
    bot.Wait.ForTime(1000)
    bot.Move.XYAndExitMap(10446, -1147, FERNDALE)
    bot.Wait.ForTime(5000)
    vanquish.take_faction_blessing(KURZICK_PRIEST)

    vanquish.start_combat()
    bot.Move.FollowPath(Vanquish_Path, "Kill Route")
    bot.Wait.UntilOutOfCombat()
    vanquish.finish()


vanquish = MultiboxVanquish(
    "Ferndale",
    notes=("The party is known to get stuck around the fork in the route.",),
    routine=bot_routine,
    faction="kurzick",
)


def configure():
    vanquish.bot.UI.draw_configure_window()


def main():
    vanquish.main(TEXTURE)


if __name__ == "__main__":
    main()
