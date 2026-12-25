"""The Factions quest dialogs: a title, the dialogs to send and a note per step."""

from typing import Any

DIALOG_GROUPS: dict[str, dict[str, Any]] = {
    "Choose Secondary Profession": {
        "dialogs": [
            (0x813D0B, "Warrior"),
            (0x813D0F, "Ranger"),
            (0x813D0D, "Monk"),
            (0x813D0C, "Necromancer"),
            (0x813D0E, "Mesmer"),
            (0x813D09, "Elementalist"),
            (0x813D08, "Assassin"),
            (0x813D0A, "Ritualist"),
        ],
        "note": (
            "After entering Linnok Courtyard, send one of these dialogs to Master Togo to choose your "
            "secondary and skip the tutorial quests. Recommended: Assassin for Dash. "
            "Game may crash when sending these; restarting Guild Wars lets you continue as if it worked."
        ),
    },
    "A Formal Introduction": {
        "note": "After selecting your secondary profession and restarting (if crash occurs), take this quest from Master Togo."
    },
    "Minister Cho's Estate Entry": {
        "dialogs": [(0x80000B, "Guardsman Kayao")],
        "note": "Zone back into Shing Jea Monastery and run to the estate. Use /bonus and equip the bow, shield, and summoning stone before entering.",
    },
    "Minister Cho's Estate": {"note": "Mission run with Taya, Lukas, and Aeson. Complete it fully."},
    "Warning the Tengu": {"note": "Quest to complete after Cho’s Estate. Bring Taya, Lukas, and Aeson."},
    "The Threat Grows": {"note": "Another post-Cho’s Estate quest. Use the same party: Taya, Lukas, Aeson."},
    "Journey to the Master": {"note": "Still part of the early quest chain. Use Taya, Lukas, and Aeson."},
    "The Road Less Traveled": {
        "note": (
            "This quest kicks non-Factions characters and heroes. Use cupcakes, apples, and war supplies "
            "to speed run to Seitung Harbor. Or use follower widget to auto-follow Brother Pe Wan."
        )
    },
    "Zen Daijun Entry": {
        "dialogs": [(0x80000B, "Brother Hanjui")],
        "note": "Run to Zen Daijun from Seitung Harbor. Avoid Afflicted Mesmers. Use party: Taya, Lukas, Kisai, Yuun, Aeson.",
    },
    "Zen Daijun Mission": {
        "note": (
            "Bring Kai Ying, Talon Silverwing, Sister Tai, Su, and Professor Gai. "
            "Be cautious near Afflicted Yijo. Avoid Spirit Rift wipes by flagging heroes out."
        )
    },
    "Travel to Kaineng Docks": {"note": "Talk to First Mate Xiang in Seitung Harbor to sail to Kaineng."},
    "Travel to Kaineng Center": {
        "note": (
            "Run through The Marketplace to Kaineng Center. Take Headmaster Vhang, Lo Sha, Su, Kai Ying, Sister Tai, "
            "Talon Silverwing, and Professor Gai. Flag henchmen on one Afflicted group and run past."
        )
    },
    "Vizunah Square foreign": {
        "dialogs": [(0x800009, "NPC at the entrance of Vizunah Square (Foreign)")],
        "note": (
            "Make sure you have one character in team that has the quest Welcome to Cantha uncompleted in the quest log. "
            "Run from The Marketplace to Vizunah Square foreign Center."
        )
    },
    "Sunspears in Cantha": {
        "note": ("Take this quest from Imperial Guardsman Linro in Kaineng Center to spawn Kormir in Bejunkan Pier.")
    },
    "Kormir in Bejunkan Pier": {
        "dialogs": [(0x84, "Kormir")],
        "note": "Send dialog 0x84 to Kormir to progress the Sunspears quest.",
    },
    "Eternal Forgemaster": {
        "dialogs": [
            (0x07F, 'FOW Armor'),
        ],
        "note": "No need to do all the quests, just make sure the forgemaster",
    },
    "GTOB Professions": {
        "dialogs": [
            (0x0184, 'Warrior'),
            (0x0284, 'Ranger'),
            (0x0384, 'Monk'),
            (0x0484, 'Necromancer'),
            (0x0584, 'Mesmer'),
            (0x0684, 'Elementalist'),
            (0x0784, 'Assassin'),
            (0x0884, 'Ritualist'),
            (0x0984, 'Paragon'),
            (0x0A84, 'Dervish'),
        ],
        "note": "Travel to GTOB. Talk to the professions changer, make sure you have enough gold.",
    },
}
