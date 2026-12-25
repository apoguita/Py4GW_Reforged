import os

import PySystem

from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.game.Player import Player
from py4gw.widgets.endgame.vanquishing._shared.multibox_vanquish import HOUSE_ZU_HELTZER
from py4gw.widgets.endgame.vanquishing._shared.multibox_vanquish import MultiboxVanquish

TEXTURE = os.path.join(PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "hearts_of_the_north", "VQ_Helmet.png")
UNWAKING_WATERS = 298
MOROSTAV_TRAIL = 205

Vanquish_Path: list[tuple[float, float]] = [
    (19283.57, 12803.82),
    (20840.22, 8834.50),
    (16449.09, 9398.16),
    (17075.29, 11542.65),
    (16726.07, 8022.25),
    (14536.42, 7882.84),
    (14301.47, 10907.79),
    (11146.95, 11058.01),
    (9708.27, 10151.21),
    (9584.61, 7463.74),
    (7995.83, 2784.03),
    (6276.70, 3501.12),
    (5180.92, 961.27),
    (3809.45, -1779.69),
    (7216.56, -3962.05),
    (4233.68, -4846.76),
    (624.54, -5716.24),
    (7325.51, -7398.68),
    (6607.77, -7791.77),
    (10400.24, -6050.92),
    (10116.56, -3449.12),
    (11055.48, -2158.53),
    (8462.69, -1815.47),
    (13641.88, 165.81),
    (15200.67, -542.67),
    (15679.82, -1033.62),
    (14458.41, -2669.81),
    (9555.91, -765.55),
    (8071.68, 2811.61),
    (9708.27, 10151.21),
    (3864.64, 10955.62),
    (4661.88, 8195.97),
    (3717.29, 4726.01),
    (2058.90, 8523.23),
    (-2809.45, 5616.83),
    (-3830.95, 2980.44),
    (1208.90, 1636.80),
    (1808.52, -210.84),
    (-3830.95, 2980.44),
    (-4466.05, -3042.06),
    (-6317.80, -7314.83),
    (-4490.83, -8522.61),
    (-5057.49, -4348.15),
    (-2541.39, -3694.41),
    (-3897.96, -6575.30),
    (-1685.32, -4872.92),
    (-925.03, -2848.67),
    (-1099.51, -6853.82),
    (624.54, -5716.24),
    (-4466.05, -3042.06),
    (-3830.95, 2980.44),
    (-8124.41, 1811.43),
    (-10910.36, 3394.90),
    (-12340.56, 1729.70),
    (-11702.48, 392.32),
    (-9231.53, -559.27),
    (-8512.78, -6541.18),
    (-10520.19, -6615.22),
    (-12755.27, -6003.43),
    (-11865.10, -2936.87),
    (-15392.24, 229.49),
    (-13211.56, 5161.36),
    (-16117.06, 7344.00),
    (-15516.23, 5475.97),
    (-20066.16, 5669.60),
    (-17902.03, 10859.59),
    (-15516.23, 5475.97),
]


def bot_routine(bot: Botting) -> None:
    vanquish.prepare(UNWAKING_WATERS)
    bot.Move.XYAndExitMap(-14168, -8050, MOROSTAV_TRAIL)
    bot.Wait.ForTime(4000)

    current_luxon = Player.GetLuxonData()[0]
    current_kurzick = Player.GetKurzickData()[0]
    bot.Move.XYAndInteractNPC(22155.34, 12125.13)
    if current_luxon >= current_kurzick:
        bot.Multibox.SendDialogToTarget(0x84)
    bot.Multibox.SendDialogToTarget(0x86)

    vanquish.start_combat()
    bot.Move.FollowAutoPath(Vanquish_Path, "Kill Route")
    bot.Wait.UntilOutOfCombat()
    vanquish.finish(donate_at=HOUSE_ZU_HELTZER)


vanquish = MultiboxVanquish(
    "Morostav Trail",
    notes=("This route has several large patrol clusters and long crossings.",),
    routine=bot_routine,
    faction="kurzick",
)


def configure():
    vanquish.bot.UI.draw_configure_window()


def main():
    vanquish.main(TEXTURE)


if __name__ == "__main__":
    main()
