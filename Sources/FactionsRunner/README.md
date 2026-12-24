# Factions Mainland Campaign Runner

Ports of the GwAu3 ZaishenRunner / LegendaryGuardian Factions missions to
BottingTree.

Ported by ig354sell.

- `mission.py` - shared BT pieces on the library's owners: each GwAu3 loop as
  one BT node (`loop`, `Child`), the fight check (`Fight`), walks
  (`BTMovement.MoveAndKill`), travel, Hard Mode, entering and leaving
  (`BTMap`, `BTParty`), the cinematic-skip and hero-formation services.
- `consumables.py` - LegendaryGuardian's mission options on library owners:
  `BTConsumables.Upkeep` services, BottingTree's summoning-stone service,
  HeroAI's resurrection scroll and its bot lease, and chests through
  Messaging's `OpenChest` command.
- `settings.py` - the "Mission Options" tab every Factions widget shows
  (hard mode, tries, consumables, res scrolls, chests), saved per account in
  `Widgets/Automation/Bots/Missions/Factions/FactionsRunner.ini`. Loot uses the
  account's shared loot filter.
- `tooltip.py` - the hover tooltip every mission widget draws from its
  mission module's `NOTES` (the port of GwAu3 `Missions/Notes.ini`, plus what a
  user needs before Start).
- `vizunah_square.py` - Vizunah Square, the pilot mission.
- Widget: `Widgets/Automation/Bots/Missions/Factions/Vizunah Square.py`.

Library pieces added for this port: `HeroesAndPets.Formation` (hero fight
formations and holds), BottingTree's `FightLeashService`, and
`give_up_after_ms` on `BTAgents.ClearEnemiesInArea` / `BTMovement.MoveAndKill`
(foes out of reach given up on).

Before converting another script, read
`docs/automation/behavior-trees/gwau3-to-bottingtree-conversion-guide.md`.

Not ported: reconnect resume (`Msn_Step`) and team setup.
