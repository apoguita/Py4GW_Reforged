from py4gw.engine.game_data.map_enums import explorable_name_to_id
from py4gw.engine.game_data.map_enums import outpost_name_to_id

# Capture ROUTE-20260910-192540-375. Recording timestamps and runtime-only agent data are omitted.
# Post-campaign access is the ordinary hidden physical portal in The Mirror of Lyss;
# approaching the resurrection-shrine wall reveals the entrance automatically.
_3_honurhill_to_dashavestibulepostcampaign_ids = {
    "outpost_id": outpost_name_to_id["Honur Hill"],
    "source_route_id": "ROUTE-20260910-192540-375",
}


_3_honurhill_to_dashavestibulepostcampaign_outpost_path = [
    (-18194.34, 15715.91),
    (-18111.46, 16210.28),
    (-18034.38, 16708.35),
    (-17957.29, 17206.42),
    (-17886.15, 17703.18),
    (-17945.77, 18202.46),
    (-18257.83, 18596.17),
    (-18635.13, 18930.32),
    (-19012.43, 19264.47),
    (-19381.01, 19603.72),
    (-19754.49, 19942.15),
]

_3_honurhill_to_dashavestibulepostcampaign_segments = [
    {
        "map_id": explorable_name_to_id["The Mirror of Lyss"],
        "path": [
            (22635.00, -16259.00),
            (22232.34, -15956.89),
            (21796.44, -15700.26),
            (21300.52, -15624.61),
            (20808.29, -15714.90),
            (20319.25, -15819.38),
            (19819.62, -15910.49),
            (19314.71, -15872.76),
            (18867.87, -15640.99),
            (18481.24, -15319.29),
            (18167.27, -14928.91),
            (17855.12, -14532.93),
            (17529.12, -14146.89),
            (17193.24, -13774.65),
            (16852.59, -13399.99),
            (16514.25, -13027.88),
            (16175.91, -12655.76),
            (15836.54, -12282.52),
            (15496.92, -11908.99),
            (15159.99, -11538.43),
            (14737.84, -11266.98),
            (14303.93, -11010.91),
            (13949.70, -10656.10),
            (13569.39, -10328.18),
            (13169.29, -10024.27),
            (12749.35, -9746.23),
            (12356.34, -9433.84),
            (11968.47, -9112.02),
            (11734.42, -8667.82),
            (11555.68, -8196.70),
            (11355.42, -7733.57),
        ],
    },
    {
        "map_id": outpost_name_to_id["Dasha Vestibule outpost"],
        "path": [],
    },
]
