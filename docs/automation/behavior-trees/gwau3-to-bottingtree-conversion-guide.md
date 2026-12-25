# Converting GwAu3 Scripts to BottingTree Widgets

Status: current; individual findings labelled below
Scope: porting GwAu3 (AutoIt) mission and quest scripts to Py4GW Reforged `BottingTree` widgets
Authority: current Reforged source and stubs; live-client observations from the Vizunah Square pilot (2026-12-12)

This guide records what went wrong, and why, while porting the GwAu3
ZaishenRunner Factions missions to Reforged. It is written for a person or an
LLM agent about to do a similar conversion. The worked example is
`apps/py4gw/widgets/campaigns/factions/missions/03_vizunah_square/script.py`, on the shared
`apps/py4gw/engine/bot_building/steps/behaviour_trees/loops.py` and `apps/py4gw/widgets/campaigns/_shared/missions/`.

Labels used per finding:

- **source** — read from current Reforged source or stubs.
- **observed** — seen in the live client during the pilot.
- **fix unverified** — the fix follows from source and GwAu3 parity but has not
  yet been confirmed live.

## 1. Before writing code

- **Port the engine, not just the mission.** GwAu3 mission scripts are thin; the
  behaviour lives in shared engine calls (`Msn_*` in ZaishenRunner's
  `Missions/Missions.au3`). Count prefixes before scoping: in ZaishenRunner the
  engine was called ~14,000 times against ~3,000 raw `Agent_*` calls. Read every
  engine function the mission calls, in full, before porting it.
- **Do not "simplify" an engine function you have not read to the end.** Every
  live bug in the pilot came from a part of an engine function that the first
  port dropped as incidental (see sections 3-5).
- **Port everything; nothing in a mission script is there by accident.** The
  timings, ranges and odd-looking checks each fix a failure someone hit. In the
  pilot the fight leash was left out as "later", and it is the main protection
  against the best-known failure of that mission (Togo running off and dying).
  Build the mission's transitive call graph (every `Func` it reaches, minus
  the raw API layer) and keep a ledger of each function: ported, replaced by a
  named Reforged owner, or not reached under the mission's settings. Ask the
  owner before leaving anything out.
- **Start the call graph at the dispatcher, not the mission.** GwAu3 runs every
  mission through `Msn_RunMission`, which skips the closing cinematic and waits
  for the outpost (`Msn_AwaitMissionEnd`) after a completed mission. Starting
  the graph at `Msn_RunVizunahSquare` missed it, and the closing cutscene played
  out unskipped. (observed)
- **Check the option defaults.** Many engine branches depend on host GUI options
  (LegendaryGuardian: consumables, res scrolls, chests, Pathfinder; all off by
  default). Port the default path first, record which option each branch
  needs, and port the options as settings the widget exposes.
- **Use the Stealth route map as a lookup table, not as a converter.**
  `Py4GW_Stealth/docs/GWA3_ROUTE_MAP.md` maps GwAu3 function names to the
  Reforged-named member with the same effect. Its file/line citations point into
  Stealth, so confirm each name in Reforged source before using it. Stealth's
  `py4gw/gwa3` layer runs AutoIt scripts against Stealth; it does not emit
  Reforged code. (source)

## 2. Where files go

- **A mission goes in its own folder, `apps/py4gw/widgets/campaigns/<campaign>/missions/<number>_<mission>/`,
  and code several missions need in `apps/py4gw/widgets/campaigns/_shared/missions/`** (see `CONTRIBUTING.md`). (source)
- **Extra tabs need a label BottingTree doesn't use.** `UI.draw_window(extra_tabs=...)`
  adds tabs after BottingTree's own (Main, Navigation, Settings, Help, Debug,
  in `apps/py4gw/engine/bot_building/botting_tree/ui.py`). A tab called "Settings" clashes with the
  built-in one, and ImGui reports "2 visible items with conflicting ID". The
  Factions runner's tab is "Mission Options". (observed, then source)
- **Reload:** a widget imports its other modules once, so restart Py4GW
  after editing them; toggling the widget may run stale code. (inferred from
  Python import caching; not separately tested)

## 3. Blocking loops become BT nodes

GwAu3 scripts are timed blocking loops (`While TimerDiff(...) < N ... Sleep(500)
... WEnd`). BottingTree ticks once per frame. Port each loop as one behavior-tree
node whose function runs one pass of the loop per tick, with the loop's
variables kept on a small state object (`loop()` in `apps/py4gw/engine/bot_building/steps/behaviour_trees/loops.py`):

- The loop's exit conditions return SUCCESS or FAILURE; every other pass returns
  RUNNING. `Sleep(ms)` between passes is not needed: the node is ticked again
  next frame, and timers compare against the loop's start time.
- A GwAu3 `Func` returning True/False -> a node returning SUCCESS/FAILURE;
  callers chain them with sequences and selectors.
- What a loop needs done over a few ticks (a walk, a talk, a fight) runs as a
  child tree the loop ticks (`Child` in `mission.py`); a new key replaces it.
- Walks, fights, the fight leash, hero formations, travel and consumables are
  library owners (`BTMovement.MoveAndKill`, `BTAgents.ClearEnemiesInArea`,
  `FightLeashService`, `HeroesAndPets.Formation`, `BTMap`, `BTConsumables`):
  compose them, and add what GwAu3 needs to the owner rather than a private copy.

Runtime facts this depends on (source):

- The planner keeps ticking during combat. "Pause on combat" is only the
  blackboard flag `COMBAT_ACTIVE` (`apps/py4gw/engine/bot_building/botting_tree/ticks.py`); movement
  routines check it themselves. A custom node must do the same.
- Every child node shares the planner's `blackboard` dict, so a custom node can
  read `COMBAT_ACTIVE`.
- A **failed named planner step is restarted**, not abandoned. A step that can
  never succeed (e.g. an outpost not unlocked) will retry until stopped.

## 4. Fighting: keep GwAu3's order of actions

This was the largest source of live bugs.

GwAu3's `Msn_MissionFight` runs a fight in a fixed order: foes within 1200 stop
the walk; the heroes are fanned out facing the foes; the fight runs until none
are left; the formation is cleared (unless a hold keeps it); only then does the
walk resume. BottingTree's headless HeroAI does the actual combat, but **the
port must keep that ordering itself**.

What went wrong when the port only checked `COMBAT_ACTIVE` (observed):

- The party did not engage foes properly and ran back and forth along the route.
- Heroes were only flagged after the fight at the first hold had ended.

Why (source): headless HeroAI sets `COMBAT_ACTIVE` from a living enemy within
its scan range (Earshot ~1000, `apps/py4gw/engine/systems/hero_ai/cache_data.py`), not GwAu3's 1200, and
the flag flickers mid-fight (the library's own `movement.py` has a release
delay for exactly this). Every frame the flag dropped, the port's walk or
escort loop issued `Player.Move`, cancelling attacks and pulling the party
away.

Fix (fix unverified): one `fighting()` check that every loop calls before it
moves. It is true while `COMBAT_ACTIVE` is set **or** foes are within the
GwAu3 fight range; it fans the heroes out at the start of a fight
(`Msn_FormFight`); it steps toward foes inside 1200 but outside HeroAI's scan
so HeroAI engages them; and it stays true for a 1.5 s quiet window after the
fight so flicker cannot trigger a move.

The rest of `Msn_MissionFight` and its exit callback must come along too
(source: Missions.au3, Fight.au3; ported, fix unverified):

- **Leash** (`$g_i_MsnLeashR`, set every tick by the mission's
  `$g_s_MsnFightTick`): beyond the radius from the escort or hold spot the
  fight breaks off and the player walks back. HeroAI owns targeting, so
  "breaking off" means asking it to stop fighting
  (`blackboard["combat_enabled_request"] = False`, applied on its next tick)
  and moving back; combat is turned on again 150 inside the radius so it does
  not flap at the edge. Never step after a foe outside the leash.
- **Give-up:** after 120 s, a fight whose foes are not losing health (checked
  every 20 s, hard cap 600 s) and are not attacking or casting is given up.
  Those foes no longer stop a walk (`Msn_FoesToFight`), but other loops still
  count them, as in GwAu3.
- **Back to the party:** after a fight, unless half the living heroes are
  within 1200, walk back to the fight's anchor if it pulled us more than
  range + 500 from it. The anchor is where the fight was called, which is not
  always the player: Vizunah's guard fights at the escort.
- **Formation follow:** mid-fight, re-form round the player every 2 s at most
  once it has moved 600 from the formation; never for a mission's own spot or
  a hold.
- **Loot:** `PickUpLoot` ran after full-range fights only. HeroAI does the
  picking up; the port keeps still while `LOOTING_ACTIVE` is set and turns
  looting off for short-range fights (it only turns it back on if it was the
  one to turn it off).
- **One log line per place** (`$g_s_MsnMAt`): "Fighting N foes near <place>",
  so the log shows which hold or waypoint a fight was at.

**Per-mission engine switches** (source: Missions.au3 `Msn_MissionStart`):
`Msn_MissionStart` resets the engine's mission choices (formations off, form
range 0, no leash, no fight tick) and each mission sets its own afterwards:
Vizunah turns formations on; a mission can also set `$g_i_MsnFormRange` so
heroes are first flagged at a longer range than 600. Port them as the
mission's own services and state (Vizunah: `hero_formation_service` on while
the mission runs, `EnsureFightLeashService(fight_leash)`), never as library
defaults:
the Vizunah port first hard-coded formations on, which would have been wrong
for every mission that leaves them off.

The combat itself (`UAI_Fight`: targeting, skills) is replaced by HeroAI and is
not ported. Mission options that steer UAI targeting (priority and ignored
models, monk boss first) need a HeroAI-side owner before a mission that sets
them can be ported.

## 5. Walking: port the unstick logic

What went wrong (observed): the party stuck against a wall while the escort NPC
walked on.

Why: the first port replaced `Msn_MissionWalk` with "move to each waypoint,
skip after 60 s". GwAu3's walk also: detects no progress in 3 s and runs
`Msn_MissionUnstick` (back off toward the previous point, then left, right,
further), skips a point after 4 tries, gives up after 5 min with no waypoint
reached, and after a fight resumes from a nearer waypoint ahead
(`Msn_MissionAhead`) instead of walking back. All four are now ported.
(fix unverified)

## 6. Heroes: flagging and unflagging

- Hero party positions are **1-based**; resolve the agent id with
  `Party.Heroes.GetHeroAgentIDByPartyPosition(pos)`. `FlagHero` takes the
  **agent id**. (source)
- Direct `Party.Heroes.FlagHero` calls for all heroes in one frame did place
  flags. (observed) The port nonetheless uses `GLOBAL_CACHE.Party.Heroes.*`,
  which routes through the action queue as other bots do, so flag and unflag
  calls keep their order.
- **`UnflagAllHeroes()` alone does not clear per-hero flags.** It is native
  `flag_all(HUGE_VALF, HUGE_VALF)`: the party-wide flag only. Heroes flagged
  individually stayed planted when the bot moved on. (observed) GwAu3's
  `Msn_GcUnflagHeroes` cancels each hero, then the party-wide flag; Reforged's
  `apps/py4gw/widgets/party/team/combat_prep/widget.py` does the same.
- **`UnflagHero` takes the party position, not the agent id**, even though the
  stub names its parameter `agent_id`. Native `unflag_hero(hero_index)` is
  `flag_hero(hero_index, HUGE_VALF)`, while `FlagHero` binds to
  `flag_hero_agent(agent_id, pos)`. (source: native `party_bindings.cpp` and
  `party_methods.cpp` as quoted in `Py4GW_Stealth/py4gw/party.py`) Passing
  agent ids to `UnflagHero` left heroes flagged or only partly unflagged.
  (observed) Flag by agent id, unflag by position. (fix unverified)

## 6a. The shared action queue

`Player.Move`, `GLOBAL_CACHE.Party.Heroes.FlagHero/UnflagHero/UnflagAllHeroes`
and HeroAI's actions all go through `ActionQueueManager` queue `"ACTION"`, which
sends one call per 50 ms (`apps/py4gw/engine/basics/ActionQueue.py`). (source) GwAu3's
calls were blocking (`Party_CommandHero` then `Sleep(100)` per hero), which
throttled them for free. A direct port that re-flags 7 heroes every loop pass
or issues a move every frame floods the queue: later commands, unflags
included, arrive seconds late, and the player walks off while the heroes are
still flagged. (observed: delayed unflag; player ran ahead of the party)

- Rate-limit anything a loop can repeat: the pilot re-pins the square hold at
  most every 3 s, and the walk issues a move every 500 ms.
- After unflagging, wait about 1 s before moving
  (`Formation.settling()`), as GwAu3's blocking unflag effectively did.
  (fix unverified)

## 6b. Consumables and res scrolls: library owners first

GwAu3 scripts carry their own consumable loops (`_Vanquisher_ApplyConsumables`)
and scroll readers (`Msn_ResScroll`). Reforged already owns both, so a port
puts the library to work and keeps only what the library can't do. (proposed,
pilot; live-unverified)

- **Consumables:** one `BTUpkeepers.ConsumableService(model)` per item, as
  BottingTree service trees. Presets in `CONSUMABLE_UPKEEP_PRESETS` supply the
  effects. GwAu3's "use A, else B" choices (Trifecta before the separate conset,
  Empowering Feast before its pcons, a DP-remover eating order) map to
  `defer_to_model_ids`. Items with no effect to track (Bird's Eye Compass) map to
  `once_per_map`. Summoning stones use `BTUpkeepers.SummoningStoneService`.
- **Installing them:** `SetServiceTrees` replaces every service tree, including
  the party-wipe recovery service that named planner steps add. Put it back with
  `EnsurePartyWipeRecoveryService`. Rebuild between ticks, from the widget's
  `main()`, when the options change (`apps/py4gw/widgets/campaigns/_shared/missions/consumables.py`
  `configure`).
- **Res scrolls:** HeroAI's resurrection scroll reads it
  (`apps/py4gw/engine/systems/hero_ai/resurrection_scroll.py`). A bot that needs GwAu3's gates
  renews `lease_bot_policy(skip_if_res_available=True, enemies_within=...,
  enemy_limit=...)` every frame while it runs (the scroll waits while
  `enemy_limit` or more foes are in range; 1 is GwAu3's "no foes"). Only the
  lease counts the bot's own heroes and GwAu3's extra res skill ids, so players
  using HeroAI without a bot see no change. The lease is never saved and lapses
  a few seconds after the bot stops. Movement (walking into earshot) and the pause after a
  scroll stay in the port; it notices the read by the scroll count dropping.
- **Write down what changes.** The library services poll on their own clock and
  have their own rules. List every behaviour that differs from GwAu3 in the
  mission's port ledger.

## 7. API equivalents used in the pilot

| GwAu3 | Reforged | Note |
|---|---|---|
| `Agent_GetAgentInfo(id, "PlayerNumber")` | `Agent.GetPlayerNumber(id)` / `Agent.GetModelID(id)` | both read `player_number` (NPC model) |
| `Mission_GetObjectiveInfo(i, "ObjectiveID")` | `GWContext.World.GetContext().mission_objectives[i].objective_id` | no high-level wrapper exists |
| Enter Mission; after 4 s re-enter with 0 (= Yes) for other-campaign heroes | `Map.EnterChallenge()`; for the other-campaign Yes/No prompt, `Listeners.SkipCampaignPrompt.Enable()` | `Map.ConfirmEnterChallenge()` is NOT the equivalent: it clicks the extra confirm button some missions show (Ruins of Surmia), a different window. A user reported that from script the other-campaign prompt never even appears (early Prophecies missions with foreign heroes), and that `EnterChallenge`, `ConfirmEnterChallenge` (repeated) and a queued Y key all fail; the listener fixed it. A Y key sent from the bot thread froze their client. The Factions runner's `enter_mission` turns the listener on for the entry only and restores the player's setting after |
| `Game_GetGameInfo("IsCinematic")`, `Cinematic_SkipCinematic()` | `Map.IsInCinematic()`, `Map.SkipCinematic()` | |
| `EnemyFilter` over the living array | `AgentArray.GetEnemyArray()` filtered by `Agent.IsAlive` | |
| `Chat_SendChat("resign", "/")` | `Player.SendChatCommand("resign")` | |
| `GetPartyDefeated() Or Party_IsWiped()` | `GLOBAL_CACHE.Party.IsPartyDefeated()` or `Checks.Party.IsPartyWiped()` | |
| `SwitchMode(1/0)` | `Party.SetHardMode()` / `Party.SetNormalMode()` | |
| `Party_CommandHero(n, x, y)` | `GLOBAL_CACHE.Party.Heroes.FlagHero(agent_id, x, y)` | see section 6 |
| `Agent_GoSignpost(chest)`, `Ui_OpenChest(True)` | `Player.Interact(chest)`, wait for `UIManager.IsLockedChestWindowVisible()`, then `Player.SendDialog(2)` until it closes | `Ui_OpenChest` is a raw interact command that needs no window; `SendDialog(2)` is a dialog answer and is dropped unless the lockpick prompt is up. Messaging's `OpenChest` handler is the reference |
| `Msn_Log` | `ConsoleLog(sender, msg, type)` | `type` is an int: 0 info, 1 warning, 2 error, 4 success |

Team setup (GwAu3 `Teams.ini`, `Team_Apply`) has no Reforged equivalent as a
preset system. The building blocks exist: `Party.Heroes.KickAllHeroes`,
`AddHero`, `LoadHeroSkillTemplate`, `SetHeroBehavior`, `Map.GetMaxPartySize`,
and the hero-name catalogue in `apps/py4gw/engine/bot_building/modular/hero_setup_model.py`.

## 8. Checklist for the next conversion

1. List every engine call the script makes; read each one to its end.
2. Port loops as BT nodes (one pass per tick); keep the GwAu3 order inside each loop.
3. Route every "fight if foes in range" through one fight check that blocks
   movement and debounces `COMBAT_ACTIVE` (`Fight` in `apps/py4gw/engine/bot_building/steps/behaviour_trees/loops.py`); hero
   formations follow fights as a service (`Formation.update_for_fight`).
4. Port walk unstick, fight-overshoot and no-progress handling with the walk.
5. Flag and unflag heroes through `HeroesAndPets.Formation` (it unflags each
   hero, then party-wide); let the unflag settle before moving.
6. Rate-limit anything queued in a loop; every action shares one 50 ms queue.
7. Keep GwAu3's log lines; they are the only way to see which branch ran.
8. Restart Py4GW after editing a file in `apps/py4gw/`, then test live.
9. Keep a port ledger per mission (call graph, function by function) and ask
   before leaving anything out.
10. Use library owners (upkeep services, HeroAI) for consumables and res scrolls;
    extend the owner when GwAu3 needs a rule it lacks, and list the differences.
11. Give the mission module a `NOTES: MissionNotes` and the widget a `tooltip()`
    that draws it (`apps/py4gw/widgets/campaigns/_shared/missions/tooltip.py`). Port the mission's
    GwAu3 `Missions/Notes.ini` entry into it, and add what a user needs before
    Start: outpost, party and required builds or heroes, quests, Hard Mode, and
    recommended consumables.
12. Port each `Msn_MissionStart` setting the mission changes (formations, form
    range, leash, fight tick) as the mission's own services or state; add an
    option to the library owner if one is missing rather than changing its default.
