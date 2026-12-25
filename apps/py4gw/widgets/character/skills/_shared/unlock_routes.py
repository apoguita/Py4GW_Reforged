"""Routes and quest data for unlocking the Eye of the North skills."""

from __future__ import annotations

# Captured from the Sifhalla-side shrine to Outrunner Remlok.  Keep the
# ordinary route short of the NPC; XYAndDialog retains ownership of the final
# approach and conversation.
DRAKKAR_TO_REMLOK_ROUTE_XY = (
    (6949.49, 23542.63), (6465.62, 23406.25), (5986.11, 23255.91),
    (5505.69, 23099.61), (5014.58, 22978.79), (4523.75, 22876.45),
    (4038.84, 22753.05), (3537.72, 22728.83), (3044.56, 22841.23),
    (2575.94, 23020.46), (2108.35, 23202.46), (1649.56, 23404.88),
    (1192.02, 23612.16), (733.86, 23818.65), (277.39, 24026.85),
    (-215.87, 24159.21), (-719.95, 24188.83), (-1227.20, 24194.12),
    (-1730.68, 24152.36), (-2234.14, 24106.43), (-2734.59, 24052.85),
    (-3238.60, 23983.09), (-3735.50, 23879.83), (-4227.79, 23774.18),
    (-4722.49, 23656.45), (-5224.21, 23593.97), (-5724.56, 23526.72),
    (-6221.26, 23455.43), (-6718.96, 23383.18), (-7212.44, 23283.95),
    (-7705.03, 23173.42), (-8205.31, 23134.74), (-8707.81, 23134.40),
    (-9209.32, 23190.40), (-9632.75, 23465.46), (-9971.76, 23837.23),
    (-10334.22, 24189.45), (-10668.65, 24562.33), (-10808.16, 24725.78),
)
# Sepulchre level-one route: walk over the captured Proof of Strength center,
# then continue along the replacement route recorded for Anything You Can Do.
SEPULCHRE_PROOF_OF_STRENGTH_ROUTE_XY = (
    (-7578.23, -16344.19), (-7092.91, -16197.64), (-6599.15, -16087.31),
    (-6110.94, -15971.19), (-5619.90, -15854.39), (-5366.00, -15794.00),
)
SEPULCHRE_LEVEL1_FRAGMENT_ROUTE_XY = (
    (-5686.91, -15401.77), (-5944.79, -14965.62), (-6191.57, -14524.03),
    (-6442.30, -14086.37), (-6575.49, -13594.38), (-6638.05, -13034.15),
    (-6629.68, -12530.43), (-6565.80, -12033.74), (-6467.00, -11541.94),
    (-6311.99, -11066.34), (-6137.25, -10596.09), (-5887.00, -10160.65),
    (-5485.02, -9848.94), (-5563.38, -9354.86), (-5582.04, -8850.15),
    (-5636.44, -8348.81), (-5865.55, -7897.86), (-6518.09, -7650.79),
    (-7015.06, -7567.73), (-7483.88, -7388.38), (-7886.51, -7079.52),
    (-8230.59, -6711.46), (-8512.65, -6287.49), (-8755.94, -5843.83),
    (-9046.10, -5434.51), (-9470.73, -5160.39), (-9865.66, -4847.15),
    (-10253.32, -4530.28), (-10700.16, -4265.96), (-11052.99, -3910.27),
    (-11355.39, -3511.40), (-11634.45, -3093.65), (-11805.14, -2622.12),
    (-11989.17, -2152.87), (-12191.88, -1691.31), (-12364.75, -1219.56),
    (-12474.15, -727.36), (-12580.03, -230.63), (-12690.33, 261.16),
    (-12800.59, 753.82), (-12827.22, 872.84),
)
RAW_SKILLS = [
    ('air_of_superiority', 'Air of Superiority', 'Asura', 'Unlock_air_of_superiority', 'Skill. (20...30 seconds). Gain a random Asura benefit every time you earn experience from killing an enemy.'),
    ('asuran_scan', 'Asuran Scan', 'Asura', 'Unlock_asuran_scan', 'Hex Spell. (9...12 seconds.) You cannot miss target foe. If you kill this foe, you lose 5% Death Penalty.'),
    ('Mental_Block', 'Mental Block', 'Asura', 'Unlock_mental_block', 'Enchantment Spell. (5...11 seconds.) You have a 50% chance to block. Renewal: every time an enemy hits you.'),
    ('mindbender', 'Mindbender', 'Asura', 'Unlock_mindbender', 'Enchantment Spell. (10...16 seconds.) You move 20...33% faster and cast Spells 20% faster.'),
    ('pain_inverter', 'Pain Inverter', 'Asura', 'Unlock_pain_inverter', 'Hex Spell. (6...10 seconds.) Deals 100...140% of the damage (maximum 80) back to target foe every time it does damage.'),
    ('radiation_field', 'Radiation Field', 'Asura', 'Unlock_radiation_field', 'Ward Spell. (5 seconds.) Causes -4...6 Health degeneration to foes in the area. End effect: inflicts Disease condition (12...20 seconds) to foes in the area.'),
    ('smooth_criminal', 'Smooth Criminal', 'Asura', 'Unlock_smooth_criminal', 'Spell. (10...20 seconds.) Disables one Spell. This skill becomes that Spell. You gain 5...10 Energy.'),
    ('summon_ice_imp', 'Summon Ice Imp', 'Asura', 'Unlock_summon_ice_imp', 'Spell. Summon a level 14...20 Ice Imp (40...60 lifespan) that has Ice Spikes. Only 1 Asura Summon can be active a time.'),
    ('summon_mursaat', 'Summon Mursaat', 'Asura', 'Unlock_summon_mursaat', 'Spell. Summon a level 14...20 Mursaat (40...60 lifespan) that has Enervating Charge. Only 1 Asura Summon can be active a time.'),
    ('summon_naga_shaman', 'Summon Naga Shaman', 'Asura', 'Unlock_summon_naga_shaman', 'Spell. Summon a level 14...20 Naga Shaman (40...60 lifespan) that has Stoning. Only 1 Asura Summon can be active a time.'),
    ('summon_ruby_djinn', 'Summon Ruby Djinn', 'Asura', 'Unlock_summon_ruby_djinn', 'Spell. Summon a level 14...20 Ruby Djinn (40...60 lifespan) that has Immolate. Only 1 Asura Summon can be active a time.'),
    ('technobabble', 'Technobabble', 'Asura', 'Unlock_technobabble', 'Spell. Deals 30...40 damage to target and adjacent foes. Inflicts Dazed condition (3...5 seconds) on these foes if target was not a boss.'),

    ('deft_strike', 'Deft Strike', 'Vanguard', 'Unlock_deft_strike', 'Ranged Attack. Deals 18...30 damage. Inflicts Bleeding condition (18...30 seconds) if target foe has Cracked Armor.'),
    ('ebon_battle_standard_of_courage', 'Ebon Battle Standard of Courage', 'Vanguard', 'Unlock_ebon_battle_standard_of_courage', 'Ward Spell. (14...20 seconds.) Allies in this ward have +24 armor and +24 more armor against Charr. Spirits are unaffected.'),
    ('ebon_battle_standard_of_honor', 'Ebon Battle Standard of Honor', 'Vanguard', 'Unlock_ebon_battle_standard_of_honor', 'Ward Spell. (14...20 seconds.) Allies in this ward deal +8...15 damage and +7...10 more damage against Charr. Spirits are unaffected.'),
    ('ebon_battle_standard_of_wisdom', 'Ebon Battle Standard of Wisdom', 'Vanguard', 'Unlock_ebon_battle_standard_of_wisdom', 'Ward Spell. (14...20 seconds.) Spells that allies in this ward cast have a 44...60% chance to recharge 50% faster. Spirits are unaffected.'),
    ('ebon_escape', 'Ebon Escape', 'Vanguard', 'Unlock_ebon_escape', 'Spell. Heals you and target ally for 70...110. Initial effect: Shadow Step to this ally. Cannot self-target.'),
    ('ebon_vanguard_assassin_support', 'Ebon Vanguard Assassin Support', 'Vanguard', 'Unlock_ebon_vanguard_assassin_support', 'Spell. Summon a level 14...20 assassin that has Iron Palm, Fox Fangs, and Nine Tail Strike; it Shadow Steps to this foe. If this foe is a Charr, the assassin lives for 24...30 seconds.'),
    ('ebon_vanguard_sniper_support', 'Ebon Vanguard Sniper Support', 'Vanguard', 'Unlock_ebon_vanguard_sniper_support', 'Spell. Deals 54...90 piercing damage and inflicts Bleeding condition (5...25 seconds). 10% chance of big bonus damage; more if target is a Charr.'),
    ('signet_of_infection', 'Signet of Infection', 'Vanguard', 'Unlock_signet_of_infection', 'Signet. Inflicts Diseased condition 13...20 seconds if target foe is Bleeding.'),
    ('sneak_attack', 'Sneak Attack', 'Vanguard', 'Unlock_sneak_attack', 'Melee Attack. Inflicts Blindness (5...8 seconds). Counts as a lead attack.'),
    ('tryptophan_signet', 'Tryptophan Signet', 'Vanguard', 'Unlock_tryptophan_signet', 'Signet. (14...20 seconds.) Target and adjacent foes move and attack 23...40% slower.'),
    ('weakness_trap', 'Weakness Trap', 'Vanguard', 'Unlock_weakness_trap', 'Trap. (90 seconds.) Affects nearby foes. Deals 24...50 lightning damage. Inflicts Weakness (10...20 seconds). Knocks-down Charr.'),
    ('winds', 'Winds', 'Vanguard', 'Unlock_winds', 'Ebon Vanguard Ritual. Creates a spirit (54...90 seconds). Affects foes within range. 15% chance to miss with ranged attacks.'),

    ('dodge_this', '"Dodge This!"', 'Norn', 'Unlock_dodge_this', 'Shout. (16...20 seconds.) Your next attack is unblockable and deals +14...20 damage.'),
    ('finish_him', '"Finish Him!"', 'Norn', 'Unlock_finish_him', 'Shout. Deals 44...80 damage and inflicts Cracked Armor and Deep Wound (12...20 seconds). No effect unless target < 50% HP.'),
    ('i_am_unstoppable', '"I Am Unstoppable!"', 'Norn', 'Unlock_i_am_unstoppable', 'Shout. (16...20 seconds.) You have +24 armor and cannot be knocked-down or Crippled.'),
    ('i_am_the_strongest', '"I Am the Strongest!"', 'Norn', 'Unlock_i_am_the_strongest', 'Shout. Your next 5...8 attacks deal +14...20 damage.'),
    ('you_are_all_weaklings', '"You Are All Weaklings!"', 'Norn', 'Unlock_you_are_all_weaklings', 'Shout. Inflicts Weakness (8...12 seconds). Also affects adjacent foes.'),
    ('you_move_like_a_dwarf', '"You Move Like a Dwarf!"', 'Norn', 'Unlock_you_move_like_a_dwarf', 'Shout. Deals 44...80 damage, knock-down, and inflicts Crippled (8...15 seconds).'),
    ('a_touch_of_guile', 'A Touch of Guile', 'Norn', 'Unlock_a_touch_of_guile', 'Touch Hex Spell. Deals 44...80 damage. Target cannot attack (5...8 seconds) if it was knocked-down.'),
    ('club_of_a_thousand_bears', 'Club of a Thousand Bears', 'Norn', 'Unlock_club_of_a_thousand_bears', 'Melee Attack. Deals +6...9 damage for each adjacent foe (max 60). Causes knock-down if target is non-human.'),
    ('feel_no_pain', 'Feel No Pain', 'Norn', 'Unlock_feel_no_pain', 'Skill. (30 seconds.) +2...3 regen. +200...300 max HP if drunk when activated.'),
    ('raven_blessing', 'Raven Blessing', 'Norn', 'Unlock_raven_blessing', 'Elite Form. Raven aspect (60 seconds). Attributes set to 0; replaces skills; 80 armor, ~660-700 HP.'),
    ('ursan_blessing', 'Ursan Blessing', 'Norn', 'Unlock_ursan_blessing', 'Elite Form. Bear aspect (60 seconds). Attributes set to 0; replaces skills; 100 armor, ~750-800 HP.'),
    ('volfen_blessing', 'Volfen Blessing', 'Norn', 'Unlock_volfen_blessing', 'Elite Form. Wolf aspect (60 seconds). Attributes set to 0; replaces skills; 80 armor, ~660-700 HP.'),

    ('by_urals_hammer', '"By Ural\'s Hammer!"', 'Deldrimor', 'Unlock_by_ural_s_hammer', 'Shout. (30 seconds.) Rez party in earshot with full HP/E. Party deals +25...33% dmg. They die when it ends (no DP).'),
    ('don_t_trip', '"Don\'t Trip!"', 'Deldrimor', 'Unlock_don_t_trip', 'Shout. (3...5 seconds.) Prevents knock-down; affects party within earshot.'),
    ('alkars_alchemical_acid', "Alkar's Alchemical Acid", 'Deldrimor', 'Unlock_alkar_s_alchemical_acid', 'Spell. Projectile: deals 40...50 damage. Deals extra vs Destroyers and inflicts Cracked Armor (14...20 seconds).'),
    ('black_powder_mine', 'Black Powder Mine', 'Deldrimor', 'Unlock_black_powder_mine', 'Trap. (90 seconds.) Deals 20...30 dmg. Inflicts Blindness and Bleeding (7...10 seconds).'),
    ('brawling_headbutt', 'Brawling Headbutt', 'Deldrimor', 'Unlock_brawling_headbutt', 'Touch Skill. Deals 45...70 damage; causes knock-down.'),
    ('breath_of_the_great_dwarf', 'Breath of the Great Dwarf', 'Deldrimor', 'Unlock_breath_of_the_great_dwarf', 'Spell. Removes burning and heals for 50...60 Health. Affects party members.'),
    ('drunken_master', 'Drunken Master', 'Deldrimor', 'Unlock_drunken_master', 'Stance. (72...90 seconds.) Move/attack faster; more if drunk.'),
    ('dwarven_stability', 'Dwarven Stability', 'Deldrimor', 'Unlock_dwarven_stability', 'Enchantment. (24...30 seconds.) Stances last longer. Cannot be knocked down if activated while drunk.'),
    ('ear_bite', 'Ear Bite', 'Deldrimor', 'Unlock_ear_bite', 'Touch. Deals 50...70 piercing dmg and inflicts Bleeding (15...25 seconds).'),
    ('great_dwarf_armor', 'Great Dwarf Armor', 'Deldrimor', 'Unlock_great_dwarf_armor', 'Enchantment. +24 armor and +60 max HP; extra vs Destroyers.'),
    ('great_dwarf_weapon', 'Great Dwarf Weapon', 'Deldrimor', 'Unlock_great_dwarf_weapon', 'Weapon Spell. +15...20 dmg and chance to KD. Cannot self-target.'),
    ('light_of_deldrimor', 'Light of Deldrimor', 'Deldrimor', 'Unlock_light_of_deldrimor', 'Spell. Holy dmg in area and pings hidden objects on compass.'),
    ('low_blow', 'Low Blow', 'Deldrimor', 'Unlock_low_blow', 'Touch. Deals 45...70 dmg. Extra dmg + Cracked Armor if target was knocked down.'),
    ('snow_storm', 'Snow Storm', 'Deldrimor', 'Unlock_snow_storm', "Spell. Deals cold damage each second (5 seconds). Hits foes adjacent to target's initial location."),
]
CHECKPOINT_LABEL_OVERRIDES = {
    "IAU:TAKE_ANYTHING_YOU_CAN_DO": "Take Anything You Can Do",
    "IAU:HUNT_AVARR_AND_WHITEOUT": "Hunt Avarr and Whiteout",
    "IAU:FRAGMENT_OF_ANTIQUITIES": "Start Fragment of Antiquities",
    "IAU:CLAIM_ANYTHING_YOU_CAN_DO": "Claim Anything You Can Do",
    "IAU:COLD_AS_ICE": "Cold as Ice solo fight",
    "IAU:CLAIM_FINAL_REWARD": "Claim final reward",
}



