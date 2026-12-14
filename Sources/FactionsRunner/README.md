# Factions Mainland Campaign Runner

Ports of the GwAu3 ZaishenRunner / LegendaryGuardian Factions missions to
BottingTree.

Ported by ig354sell.

- `engine.py` - the ported `Msn_*` mission engine (walk, fight ordering, hero
  formation, NPC talk, enter/leave) and `GeneratorStep`, which runs a ported
  GwAu3 loop as one behavior-tree node.
- `consumables.py` - the mission options, the library upkeep services that
  stand in for MasterVanquisherReforged's `_Vanquisher_ApplyConsumables` block,
  and the `CheckForChest` port.
- `settings.py` - the "Mission Options" tab every Factions widget shows:
  LegendaryGuardian's mission options (hard mode, tries, consumables, res
  scrolls, chests), saved per account in
  `Widgets/Automation/Bots/Missions/Factions/FactionsRunner.ini`. Loot uses the
  account's shared loot filter.
- `tooltip.py` - the hover tooltip every mission widget draws from its
  mission module's `NOTES` (the port of GwAu3 `Missions/Notes.ini`, plus what a
  user needs before Start).
- `vizunah_square.py` - Vizunah Square, the pilot mission.
- Widget: `Widgets/Automation/Bots/Missions/Factions/Vizunah Square.py`.

Before converting another script, read
`docs/automation/behavior-trees/gwau3-to-bottingtree-conversion-guide.md`.

## Port ledger: Vizunah Square

Every function `Msn_RunVizunahSquare` reaches in GwAu3 (Missions.au3,
VizunahSquare.au3 and the MasterVanquisherReforged layer under them), and
where it went. "Off by default" means a LegendaryGuardian option that is off
unless the user turns it on; that branch does not run in a default go.

Live runs confirmed by the user:

- Normal Mode, full mission (before the consumables moved to library owners).
- Hard Mode, full mission (2026-12-13, after the library
  consumables, res-scroll lease, chest-prompt and campaign-listener changes).
  Confirmed in it: the closing cinematic skip, and the consumables option (the
  library upkeep services fired).
- Re-run on the final branch (2026-12-13, after formations became a
  per-mission setting and the res-scroll lease gating): full mission.
  Confirmed in it: heroes still form up in fights (`set_formations`), and
  chests along the route were opened (the lockpick prompt answered).
- Not exercised live: res-scroll read (including the fewer-than-4-foes rule
  and the lease gating; the user chose not to test it, as it only applies
  while a bot holds the lease) and other-campaign heroes at entry.

Ported (live-unverified unless the user has confirmed it):

| GwAu3 | Port |
|---|---|
| All `Msn_Vs*` mission functions, paths and constants | `vizunah_square.py` |
| `Msn_VsFightTick`, `$g_i_MsnLeashR` leash in `Msn_MissionFightExit` | `fight_tick`, `set_leash`, `_leashed_back` |
| `Msn_MissionStart` resets | `reset_fight_state` |
| `Msn_MissionWalk` (unstick, ahead, no-progress, stale-position check, reverse paths, aggro range, consumables per point) | `mission_walk` (kept as a port, see below) |
| `Msn_MissionFight`, `Msn_MissionFightExit` (give-up, form follow, leash), `Msn_BackToParty`, `_Vanquisher_BackToFightAnchor`, `Msn_HeroesWithUs`, `Msn_GiveUpFoes`, `Msn_FoesToFight`, `Msn_FoeActing`, `_Vanquisher_FightStillProgressing`, `_Vanquisher_FoeHPInRange` | `fighting` and helpers |
| `Msn_FormFight`, `Msn_FormFollow`, `Msn_FormSet` (Wide), `Msn_FormClear`, `Msn_FormHold` | `_form_fight`, `_form_follow`, `form_set`, `form_clear`, `form_hold` |
| `$g_b_MsnFormations` (a mission's choice, off in `Msn_MissionStart`), `$g_i_MsnFormRange` | `set_formations(on, form_range)`; Vizunah turns formations on |
| `Msn_MissionConsumables` -> `Msn_ResScroll` gates, walk into earshot, 20 s hold; `Msn_ResSkillStanding`, dead-member helpers | `mission_consumables`, `res_scroll` (HeroAI reads the scroll, see below) |
| `CheckForChest` after each waypoint | `consumables.check_for_chest`; `Ui_OpenChest(True)` became interact, wait for the lockpick prompt, answer it until it closes (up to 3 interacts); confirmed live |
| LegendaryGuardian's mission options (`LG_Settings.au3`, `Msn_ApplyEngineOptions`), `Msn_Attempts` | `settings.py`, `vizunah_square.run(tries=...)` |
| `Msn_MissionAwaitEnd` | `mission_await_end`, called at the end of `vizunah_square.end` |
| `Msn_RunMission` -> `Msn_AwaitMissionEnd`, `Msn_MissionOut` (closing cinematic skipped, loaded into the outpost) | `run_mission`, `await_mission_end`, `mission_out` |
| Talk, walk-up, enter, leave, travel, mission mode, cinematics, mission down | engine helpers of the same names |
| `Msn_EnterMission`'s other-campaign confirm (after 4 s, re-enter with 0 = Yes) | `enter_mission` turns on `Listeners.SkipCampaignPrompt` for the entry (restored after) and keeps the 4 s log; the re-enter is dropped because from script the prompt never shows and the listener answers it |

Replaced by a Reforged owner:

| GwAu3 | Owner |
|---|---|
| `UAI_Fight` (targeting, skill use) | BottingTree headless HeroAI |
| `PickUpLoot` after full-range fights and chests | HeroAI looting; the port holds still while `LOOTING_ACTIVE` |
| LegendaryGuardian's loot checkboxes | the account's shared loot filter (user's choice) |
| `Msn_ShouldStop` | BottingTree Stop |
| `_Vanquisher_ApplyConsumables`: Conset, pcons (`_Vanquisher_UseBUBuffered`), Bird's Eye, DP removers | `BTUpkeepers.ConsumableService` per item, built by `consumables.service_steps`; "Trifecta, else the conset", "feast, else its pcons", "infinite compass, else the normal one" and the DP eating order use `defer_to_model_ids`; Bird's Eye uses `once_per_map` |
| `_Vanquisher_UseStonesBuffered`, `UseSummoningStone` | `BTUpkeepers.SummoningStoneService` (2 min retry) and Messaging's `UseSummoningStone` handler (the Cracked Ascalonian War Horn was added to it) |
| `Msn_ResScroll`'s scroll read | HeroAI's resurrection scroll, leased by the widget to skip while a living member (heroes included) has a res skill and to wait while 4 or more foes are within `FIGHT_RANGE` (see below) |

What moving the consumables to library owners changes against GwAu3 (accepted
with the user's go-ahead to use the library; revisit if a run shows harm):

- The services look every 5 s whenever the map is explorable, not after each
  waypoint, and log nothing at info level (GwAu3 logged each use).
- Each service uses its item when none of its effects is on. A Trifecta in the
  bags waits for all three conset effects to lapse (they lapse together); the
  separate conset waits while a Trifecta is in the bags.
- GwAu3's "the feast didn't take, use the separate pcons" fallback is gone: while
  an Empowering Feast is in the bags, its pcons wait.
- GwAu3 stopped eating DP removers when one didn't raise morale; the services
  don't. The party-wide ones (clover, oath, honeycomb, rainbow cane) look at the
  party's lowest morale, GwAu3 at the player's.
- Summoning stones: the handler's own order (Legionnaire first, Igneous below
  level 20 only), not the first in the bags; a living summon is told by the
  library's `has_active_party_summon`, not by which NPCs joined after our stone.
- The infinite Bird's Eye Compass is found by ModelID 38616 only; GwAu3 also
  scanned item names.
- Pumpkin Pie, Skalefin Soup and War Supplies are kept up by their effects (the
  library presets track them); GwAu3 used them once per map.
- HeroAI reads the scroll on whoever is dead in earshot, after its 8 s
  skill-bar wait on entering a map; the runner notices the read by the scroll
  count and holds 20 s as GwAu3 did.

Changed on purpose by the user (not a library side effect): GwAu3 read a
scroll only with no foe within `FIGHT_RANGE`; the runner reads one while fewer
than 4 are (`RES_SCROLL_FOE_LIMIT`), both in HeroAI's lease and in its own
walk into earshot. A party is overrun when groups gang up on it; with three or
fewer foes on it, it can take the raise.

Kept as a port: `Msn_MissionWalk`. The library's `BTMovement.Move` fails the
step when a waypoint times out and has no per-waypoint hook, while the mission
script needs fights between points, a skip-ahead after a fight, the unstick
tries and "go on to the next point" when one is blocked, the res scroll and
chest after each point, and the mission's own `at_point` checks.

Not ported, MasterVanquisher-only: `_Vanquisher_RecheckTitle` (its GUI title
readout) and the `$g_s_Vanquisher_LockedGate` check (vanquishes).

Not reached under Vizunah's settings (port with the first mission that uses it):
`Msn_DodgeStorm` (`$g_b_MsnDodgeStorms`), `Msn_MonkBoss` and priority/ignored
models (need a HeroAI targeting owner), Narrow formation and
`Msn_FormMisfits` (Pathfinder, off by default).

Open, awaiting the user's decision:

- Team setup (`Msn_PrepareParty`, Teams.ini): deferred by the user.
- Watchdog resume (`Msn_Step`, `Msn_SaveStep`, `WD_*`), `Msn_Disconnected`,
  `Msn_GameFrozen`: reconnect handling for the AutoIt host process.
- `Msn_TravelInto` party-limit check and outpost unlock,
  `Msn_SetMissionMode`'s Embark Beach round trip after a team change, and
  `Msn_NowAttempt` / run stats.
