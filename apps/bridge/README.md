# Py4GW Bridge (Daemon, Injected Client, CLI, and MCP)

This document explains the bridge infrastructure added for Py4GW and how to use it.

It is the operator document for the Py4GW bridge stack:

- what the bridge components are
- how to run them
- how to use the daemon, widget client, and CLI
- what control/runtime behaviors are available

It is not the canonical full architecture document.

For the full explicit architecture model, use [docs/architecture/reference/py4-gw-conceptual-model.md](../docs/architecture/reference/py4-gw-conceptual-model.md).

The bridge lets you talk to **live injected Py4GW clients** from a normal Python process (outside injection) using a local TCP protocol.

It is designed for:

- AI-assisted scripting and code generation
- live runtime introspection
- multi-client orchestration
- stress testing / repeated action execution
- MCP adapter integration

## Foundational Base

The bridge ultimately sits on top of the game process and the extraction mechanisms used to read from it:

- `Gw.exe`
- C++ binding-backed extraction
  - C++-backed primitives represented by forward declarations in the `stubs` folder
- Native function callers
  - Pure-Python primitives in `apps/py4gw/engine/game/native`

These are the foundational extraction mechanisms. They feed the Python-level source-of-truth libraries in `apps/py4gw/engine/game`.

The C++ binding-backed primitives and the native function callers are the same conceptual abstraction level implemented through different access paths. The project is migrating from C++-backed primitives to Python-native primitives.

When both primitive paths exist for the same domain, native primitives should be treated as the preferred implementation and C++-backed primitives as secondary.

For UI handling specifically, `PyImGui` stubs are the primitive source-of-truth interface. They should be treated as the low-level immediate-mode UI API, including core window/layout/widget primitives, IO/input state, UI enums/flags, interaction queries, and draw-list primitives. Higher UI-facing passes built on top of that are derivative, even when they remain important.

`ImGui_Py` is legacy and should not be referenced as part of the current conceptual model.

Additional foundational primitive systems also exist at this level:

- `PyScanner` for low-level memory positioning and function resolution used by `native_src`
- `PyPointers` for shared pointer access from C++ into `native_src`
- `PyCallback` for queued/sequenced execution through the library/C++ side
- `Py4GW` for miscellaneous low-level system functions such as window handling, logging, and client/window data
- `PyPathing` for primitive access to the in-game pathing system
- `PyKeystroke` for client-side keypress injection into the game
- `PyTrading` for primitive player-to-player trading flow
- `Py2DRenderer` as the primitive base of `DXOverlay`
- `PyOverlay` as the primitive base of `Overlay`

## Engine Source-of-Truth Layer

Above the foundational extraction mechanisms, the project uses `apps/py4gw/engine/game` as the first authoritative Python-facing source-of-truth layer.

For project architecture, this is the single primary Python-facing source-of-truth layer.

This is where Py4GW semantics begin. `stubs` and `native_src` are primitives; `apps/py4gw/engine/game` is where project/library semantics start.

For UI semantics, this means modules such as `ImGui_Legacy`, `DXOverlay`, `Overlay`, and `UIManager` are higher-level project-facing layers built on top of the lower-level `PyImGui` primitive interface.

This includes project-facing modules such as:

- `Agent` (typed per-entity property/introspection surface across living, item, and gadget agents)
- `AgentArray` (authoritative classified collection/query layer for world-entity sets)
- `Camera` (project-facing camera-state, camera-motion, and view-control layer over the lower-level `PyCamera` primitive surface)
- `CombatEvents` (combat telemetry plus derived combat-state and reactive callback layer)
- `Context` (typed native-context gateway over `native_src`, exposing structured context domains such as gameplay, world, map, party, cinematic, and pre-game state)
- `DXOverlay` (structured DirectX geometry/texture rendering engine)
- `Effect` (layered status-state plus buff/effect query and limited control surface)
- `ImGui_Legacy` (higher-level themed UI toolkit over `ImGui_src`, including style/theme management, textured controls, and managed window modules above raw `PyImGui`)
- `Inventory` (bag/storage state, capacity accounting, and item-handling workflow/action layer)
- `Item` (per-item definition, properties, customization, and trade introspection layer)
- `ItemArray` (cross-bag item collection and item-set filtering/manipulation/sorting layer)
- `Map` (instance-state gatekeeper, travel/world-transition surface, and map UI/projection hub)
- `Merchant` (broader NPC trade/crafting/exchange transaction surface)
- `Overlay` (singleton drawlist/UI overlay composition layer)
- `Party` (group-composition state plus party/hero/henchman/pet management and control)
- `Pathing` (project-facing path-planning and route-shaping layer combining native `PyPathing` planning with custom navmesh/A* fallback, smoothing, and map-group caching)
- `Scanner` (structured project-facing binary scanning and address-resolution layer over `PyScanner`)
- `Player` (local-player identity, progression/title state, chat, and queued local actions)
- `Quest` (quest-log state plus staged quest-metadata retrieval interface)
- `Skill` (per-skill definition, metadata, and descriptive knowledge layer)
- `Skillbar` (active combat-loadout state and execution layer)
- `UIManager` (foundational UI frame/message orchestration layer)
- `Routines`
- `IniManager`
- `HotkeyManager`

These libraries are distinct from the foundational base. They consume or organize lower-level capabilities into the Python-facing surfaces commonly used by the bridge.

Within this layer, `Routines` should be treated as a middle-tier task/routine facade over the `routines_src` package. That package is split by both task family and execution style: guard checks, spatial/task helpers, transition helpers, blocking sequential flows, cooperative yield routines, and task-specific behavior-tree routines.

Within this same layer, `IniManager` should be treated as the higher-level multi-account configuration manager above the lower-level `IniHandler`, including account-specific vs global config paths and callback-driven deferred flushing.

Within this same layer, `HotkeyManager` should be treated as the project-facing runtime hotkey layer: it manages identified key/modifier bindings and dispatches callbacks from the embedded `PyImGui` input state.

## Combat Automation Layer

Above the core library, cache, and shared-memory coordination, the project has a combat automation layer built around two near-parallel systems:

- `py4gw.engine.systems.hero_ai.skill_manager.Autocombat` for single-account local combat automation
- `HeroAI.CombatClass` for the multibox/party-aware analog

Both use the same broad combat scheduler model:

- custom-skill metadata
- skill prioritization
- staged readiness checks
- tactical target selection
- cast-condition evaluation
- aftercast/ping-aware timing
- final skill dispatch through the skillbar

The main difference is context:

- `SkillManager` is the local single-account path
- `HeroAI` wraps the same logic in shared-memory-backed account caches, options, commands, and UI for coordinated multibox behavior

## Bot Orchestration Layer

Above combat automation, the project has a higher bot orchestration layer centered on `py4gw.engine.bot_building.botting.Botting.BottingClass`.

This is the main automation-composition runtime:

- it owns a named `FSM`
- it builds configured bot step graphs through a main `Routine()`
- it schedules both normal FSM states and coroutine-backed self-managed yield steps
- it attaches long-lived managed background coroutines for upkeep/services
- it exposes grouped wrapper namespaces (`States`, `Move`, `Wait`, `Events`, `Items`, `Party`, `Target`, `Multibox`, etc.) that act as a bot-scripting layer over the scheduler

In practice:

- `Routines` provides reusable task units
- combat automation provides autonomous combat execution
- `Botting` sequences them into a full bot lifecycle with staged and reactive FSM-driven automation

## `py4gwcorelib_src` Support Infrastructure

Above the `apps/py4gw/engine/game` source-of-truth libraries, the project also uses complementary support infrastructure in `apps/py4gw/engine/basics`.

This is not another primitive layer and not another source-of-truth layer. It is shared Python-side infrastructure used by higher abstractions built on top of the source-of-truth modules.

Examples currently identified in this support layer include:

- `BehaviorTree` as a major decision/execution orchestration framework with composite, repeater, wait, decorator, and subtree node families for higher automation logic
- `FSM` as a major finite-state-machine orchestration framework with delayed steps, event transitions, sub-FSMs, and both global and FSM-managed coroutine step models
- `VectorFields` as orchestration-adjacent steering infrastructure that combines attraction/repulsion from agent arrays and custom positions into local movement vectors
- `WidgetManager` as a major callback-driven script orchestration layer for running multiple widgets/scripts through the callback system
- `ActionQueue` for serialized in-game action dispatch
- `Timer` / `ThrottledTimer` for shared timing and throttling infrastructure
- `MultiThreading` for thread lifecycle management and watchdog support
- `IniHandler` for INI-backed configuration infrastructure
- `Lootconfig_src` as specialized shared-file configuration infrastructure for synchronized loot-picking across accounts
- `Keystroke` for higher-level key and key-combo dispatch
- `AutoInventoryHandler` for timer-driven identify/salvage support automation
- `Utils` for miscellaneous shared conversions and helper functions
- `Profiling` as diagnostics/profiling infrastructure used by system-activity tooling
- `Color` for shared color conversion and mutation utilities
- `Console` as a thin interface into `Py4GW` console/system functions

## `GLOBAL_CACHE` Consumer Layer

`GLOBAL_CACHE` sits above `apps/py4gw/engine/game` and consumes those source-of-truth libraries.

It is desirable because it provides caching support, but it is optional. The bridge can validly expose either `apps/py4gw/engine/game` libraries directly or `GLOBAL_CACHE` projections.

When a corresponding cache getter exists, `GLOBAL_CACHE` should be preferred for read access. When no corresponding cache surface exists, direct `apps/py4gw/engine/game` access remains valid.

The same preference rule applies to actions and mutating operations when a corresponding cache-backed operation exists.

`GLOBAL_CACHE` is derivative of `apps/py4gw/engine/game`, not a parallel peer source-of-truth layer.

It is also a managed cache-runtime layer, not only a loose set of mirrors: the root `GlobalCache` singleton owns shared throttled update cadence, a shared action queue, and shared cache substrates such as the raw item cache.

Beyond the cache surfaces currently exposed by the bridge, the actual cache layer also includes additional important domains such as `Camera`, `Item`, `ItemArray`, `Trading`, and `Skill`.

## Shared Memory / Multiboxing Coordination Layer

In the multiboxing environment, multiple clients can be interacted with through a shared-memory-driven coordination layer.

This layer lives inside `GLOBAL_CACHE`, centered around shared memory support.

It supports multi-client interaction, provides pushed cross-account data so accounts can read data from other accounts, and handles account messaging. It also has a large typed `shared_memory_src` schema for account, agent, party, map, quest, skillbar, title, and message data. It should be treated as a coordination layer built on top of the data-access stack.

## Components

### 1. Injected Bridge Client (widget)

Current widget path in this repo:

- `apps/py4gw/widgets/system/developer/bridge_client/widget.py`

This runs inside each injected GW/Py4GW client and:

- connects to the daemon over TCP
- executes requests on the injected/runtime side
- exposes selected capabilities from the `apps/py4gw/engine/game` source-of-truth layer and `GLOBAL_CACHE` over TCP
- tracks async operations (queued actions, shmem commands)

The current bridge-facing handle into the shared memory / multiboxing coordination layer is the `shmem` namespace.

### 2. Bridge Daemon (server)

File:

- `apps/bridge/daemon.py`

This runs outside injection and:

- accepts connections from multiple injected clients
- identifies clients by `HWND` (primary) and `PID` (fallback)
- exposes a control API for tools/CLI/MCP
- routes requests to a specific target client

The `--token` it takes guards the **widget ingress only**: a client whose
`hello` carries a different token is refused. The control API that the CLI and
the MCP server talk to does not authenticate at all, and it is bound to
`127.0.0.1` for that reason. Do not point `--control-host` at another interface
unless you accept that anything on that interface can drive every client.

### 3. Bridge CLI (tester/operator tool)

File:

- `apps/bridge/cli.py`

This is a local CLI for testing and using the daemon without writing raw socket code.

### 4. MCP server (agent-facing adapter)

File:

- `apps/bridge/mcp_server.py`

A JSON-RPC 2.0 server over **stdio** — no port of its own, no second token. It
sits in front of the daemon control API and exposes the curated command set as
tools, plus `tools/list` as the authoritative contract:

```powershell
python -m apps.bridge.mcp_server --host 127.0.0.1 --port 47812 --timeout 5.0
```

- `--host` / `--port`: the daemon **control** endpoint, not the widget ingress
- `--timeout`: default per-request timeout; the tools that wait on a client
  (`enable_widget`, `set_widget_config`, `reload_widgets`…) raise it to at least 15s
- every tool takes `hwnd` or `pid` to pick the client, except `list_clients`,
  which asks the daemon

Running it through an MCP host means the host owns the process and the stdio
pipes; running it by hand in a terminal only makes sense to inspect
`tools/list`.

## Architecture (brief)

```text
[apps/bridge/cli.py / apps/bridge/mcp_server.py]
            |
            v
      [apps/bridge/daemon.py]
            |
   (routes by HWND / PID)
            |
            v
[Injected Bridge Client widget]  (one per GW client/account)
            |
            +--> binding-backed runtime surface
            +--> native migration surface
            +--> GLOBAL_CACHE-backed state and shared memory
```

## Protocol notes (implementation)

- Local TCP
- Length-prefixed JSON (4-byte little-endian length + UTF-8 JSON)
- Request/response protocol
- Immediate ack for async/queued operations + status polling

## Prerequisites

- Py4GW environment working (injection already working)
- Python (same Win32 Python runtime is recommended for consistency)
- At least one injected client with the bridge widget enabled

## Start the server (daemon)

Run outside injection:

```powershell
python -m apps.bridge.daemon --token mytoken
```

Defaults:

- Widget ingress server: `127.0.0.1:47811`
- Control API server (CLI/MCP talks here): `127.0.0.1:47812`

Optional flags:

- `--widget-host`
- `--widget-port`
- `--control-host`
- `--control-port`
- `--token`

Example custom ports:

```powershell
python -m apps.bridge.daemon --widget-port 50011 --control-port 50012 --token mytoken
```

## Connect the injected bridge client (widget)

In the Py4GW Widget Manager:

1. Enable `Bridge Client`
2. Set:
   - `Host`: `127.0.0.1`
   - `Port`: `47811`
   - `Token`: `mytoken`
3. Click `Apply Connection Settings`

The widget UI should show:

- connection status
- daemon endpoint
- `HWND`
- `PID`
- session id
- pending op count / request counts

## CLI quick start

The CLI talks to the daemon **control API** (default `47812`).

### Ping the daemon

```powershell
python -m apps.bridge.cli ping
```

### List connected clients

```powershell
python -m apps.bridge.cli list-clients
```

This returns connected injected clients with:

- `hwnd`
- `pid`
- `account_email`
- `character_name`
- session metadata

## Targeting one account among several

Every request names its client. There is no "current" or "default" client and no
broadcast: `list_clients` returns one record per connected client, and you pass
the `hwnd` (or the `pid`) of the one you mean.

- `hwnd` is the stable identity while the window lives. A restarted client gets a
  new one, so resolve it at the start of each session instead of caching it
  across restarts.
- `pid` is the fallback the daemon accepts when the handle is not at hand.
- `character_name` says who is behind it; `account_email` is the key the
  shared-memory layer uses, which is what you match on when two clients belong to
  accounts you coordinate between.
- Everything a bridge command does happens to **one** client. Enabling a widget,
  travelling, sending a shmem command: one call, one account. To act on all of
  them, loop over `list_clients`.

Telling which client is *the one you care about* is not something the bridge can
answer: eight clients in a guild hall all report themselves as their party's
leader. The per-account settings tree is the honest signal — `Settings` writes to
`settings/<account>/<path>`, rooted at the projects path a client reports through
`console.call {"method": "get_projects_path"}`:

```python
# "which of these eight clients actually ran the vanquish bot?"
root = Path(projects) / "settings"
for account_dir in root.iterdir():
    ini = account_dir / "Widgets/Automation/Bots/Vanquish/PyQuishAI_BT/PyQuishAI_BT.ini"
    ...  # the account whose [Settings] is populated is the one with history
```

## Response envelope

A relayed answer is an envelope around the client's own answer. Read the inner
one: the outer one only says who replied.

```json
{
  "type": "response",
  "request_id": "5fbbfee9...",
  "ok": true,
  "result": {
    "target": {"session_id": "...", "hwnd": 123456, "pid": 4567,
               "character_name": "Example Hero"},
    "bridge_response": {
      "type": "response",
      "ok": true,
      "result": {"id": "Automation\\Bots\\Vanquish/PyQuishAI_BT.py",
                 "name": "PyQuishAI_BT", "config": {}}
    }
  }
}
```

- `result.target` — which client answered, from the daemon's records.
- `result.bridge_response.result` — **the data**. Everything the client reports
  lives here, and nowhere else.
- `list_clients` is the exception: the daemon answers it itself, from its own
  records, so it has no `bridge_response` and its `result` is the client list.
- `result.bridge_response` is absent when the client never answered (timeout,
  disconnect); `ok` is then `false` and `error.code` says which, usually
  `client_not_found` or `timeout`.
- A refusal keeps the same envelope with `ok: false` and
  `error: {code, message, retryable}`. `guard_map_loading` carries
  `retryable: true`; a validation error does not.

The MCP tools return this envelope as-is, as JSON text in the tool result. So a
caller that reads `result.config` finds nothing; the config sits at
`result.bridge_response.result.config`.

## Typical workflow

1. Start daemon
2. Connect one or more injected clients (via widget)
3. Get `HWND` from `list-clients`
4. Query data or call methods on that client using `python -m apps.bridge.cli request`

## CLI command reference

### `ping`

Ping the daemon.

```powershell
python -m apps.bridge.cli ping
```

### `list-clients`

List all connected injected clients.

```powershell
python -m apps.bridge.cli list-clients
```

### `namespaces`

List bridge namespaces available on a specific client.

The CLI uses the daemon control command `client.list_namespaces`, which normalizes the target client's `system.list_namespaces` response into a top-level control API result.

By `HWND` (preferred):

```powershell
python -m apps.bridge.cli namespaces --hwnd 123456
```

By `PID` (fallback):

```powershell
python -m apps.bridge.cli namespaces --pid 12340
```

### `commands`

List bridge command metadata available on a specific client.

The CLI uses the daemon control command `client.list_commands`, which normalizes the target client's `system.list_commands` response into a top-level control API result.

By `HWND` (preferred):

```powershell
python -m apps.bridge.cli commands --hwnd 123456
```

By `PID` (fallback):

```powershell
python -m apps.bridge.cli commands --pid 12340
```

### `request`

Send a bridge request to a target client.

```powershell
python -m apps.bridge.cli request --hwnd 123456 --cmd player.get_state
```

Parameters:

- `--hwnd` or `--pid`
- `--cmd` bridge command
- `--params-json` JSON object for payload params
- `--request-id` optional custom request id
- `--poll` poll async status after request
- `--poll-timeout`
- `--poll-interval`

### `status`

Poll the status of a previously submitted async/queued request.

```powershell
python -m apps.bridge.cli status --hwnd 123456 --tracked-request-id abc123
```

## First Safe Control Subset

The daemon now exposes a first stable, validated control-layer subset intended for higher-level tooling (including the MCP adapter) to prefer over generic `client.request`:

- `client.describe_runtime`
- `client.get_map_state`
- `client.get_player_state`
- `client.list_agents`
- `client.list_namespaces`
- `client.list_commands`

These commands:

- resolve the target client at the daemon layer
- validate simple inputs where applicable
- return normalized top-level results
- keep the underlying bridge response attached for traceability

Use generic `client.request` for broader access, but prefer the validated subset when a matching control command exists.

## Testing plan (recommended)

Run these in order.

### 1. Infrastructure test

```powershell
python -m apps.bridge.cli ping
python -m apps.bridge.cli list-clients
```

Expected:

- daemon responds
- at least one client appears

### 2. Basic runtime state reads

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.get_state
python -m apps.bridge.cli request --hwnd <HWND> --cmd map.get_state
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent.list --params-json "{\"group\":\"enemy\"}"
```

### 3. Namespace discovery

```powershell
python -m apps.bridge.cli namespaces --hwnd <HWND>
```

### 4. Method introspection (whole layer)

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.list_methods
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent.list_methods
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent_array.list_methods
python -m apps.bridge.cli request --hwnd <HWND> --cmd party.list_methods
python -m apps.bridge.cli request --hwnd <HWND> --cmd inventory.list_methods
python -m apps.bridge.cli request --hwnd <HWND> --cmd shmem.list_methods
```

### 5. Generic method calls (read-only first)

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.call --params-json "{\"method\":\"GetName\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.call --params-json "{\"method\":\"GetAgentID\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd map.call --params-json "{\"method\":\"GetMapID\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent_array.call --params-json "{\"method\":\"GetEnemyArray\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd party.call --params-json "{\"method\":\"GetPartyID\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd inventory.call --params-json "{\"method\":\"GetFreeSlotCount\",\"args\":[]}"
```

### 6. Curated queued action test (safe)

Travel example (polls until completion/timeout):

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd map.travel --params-json "{\"map_id\":55}" --poll
```

Skip cinematic (only when in cinematic):

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd map.skip_cinematic --poll
```

### 7. Async status polling (manual)

If you want to control request IDs yourself:

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd map.travel --params-json "{\"map_id\":55}" --request-id travel_test_001
python -m apps.bridge.cli status --hwnd <HWND> --tracked-request-id travel_test_001
```

## Curated bridge commands (stable helpers)

These are explicitly implemented and useful for common tasks.

- `system.ping`
- `system.list_namespaces`
- `system.list_commands`
- `client.describe`
- `map.get_state`
- `player.get_state`
- `agent.list`
- `agent.get_info`
- `map.travel`
- `map.skip_cinematic`
- `ops.get_status`
- `shmem.send_command`
- `widgets.list`
- `widgets.status`
- `widgets.enable`
- `widgets.disable`
- `widgets.start`
- `widgets.start_at_step`
- `widgets.stop`
- `widgets.reload`
- `widgets.config.get`
- `widgets.config.set`

### Widgets, and running a widget's botting tree

A widget is owned by `WidgetManager`: it has its own module instance, its own
callbacks and its own settings. The manager is the only owner that can start it,
record that it is enabled and keep its state, so everything that touches a widget
goes through `widgets.*`:

- `widgets.list` — every widget the manager knows, with its enabled state and the
  state of the botting tree it owns.
- `widgets.status` — the same record for one widget. Its `botting_tree` also
  reports `current_step` (the named planner step marked by the latest tick, or
  null before one is marked) and `steps` (the named planner steps available for
  the Start At control). `widgets.list` deliberately omits the per-widget
  `steps` arrays so the all-widget listing stays small.
- `widgets.enable` / `widgets.disable` — what ticking the box in the widget
  manager does. Enabling loads the module and registers its callbacks;
  disabling pauses them and runs the widget's `on_disable` hook, which is how a
  bot stands itself down on purpose. Enabling is refused while a map is loading,
  because the module runs its first frame against a half-loaded map. Disabling
  the bridge widget itself closes the socket that would carry the answer, so that
  one call ends without a reply.
- `widgets.start` / `widgets.stop` — the widget's own Start/Stop buttons, for
  widgets that own a botting tree. `widgets.start` requires the widget to be
  enabled and refuses while a map is loading; `widgets.stop` restores what
  starting took over (widget states, account isolation, the HeroAI hand-off).
  A widget without a botting tree answers `widget_has_no_botting_tree`, and one
  whose module is not loaded answers `widget_module_missing`.
- `widgets.start_at_step` — rebuild the planner from a named step and start it,
  the same effect as choosing that step in the widget's Start At control. It
  requires `name` and `step`; the widget must be enabled, own a botting tree and
  not be loading a map. A missing or unknown step answers `validation_step`
  with the valid names (also listed in `widgets.status` under
  `botting_tree.steps`).
- `widgets.reload` — the manager's own "reload widgets" action: every enabled
  widget is disabled, its file re-imported, and it is enabled again if it was
  enabled before. It refuses while a map is loading, and a botting tree that was
  running is stopped by the reload, not restarted after it.
- `widgets.config.get` / `widgets.config.set` — the settings a widget declares
  for the bridge. Nothing generic can read a widget's configuration: it lives in
  the widget's own module and INI, not in the manager. So a widget opts in by
  declaring `bridge_config_get()` and `bridge_config_set(values)`, exactly as it
  declares `ensure_botting_tree()` for `widgets.start`. One that declares neither
  answers `widget_config_unavailable`.

The target is a widget **id** or its **plain name**. `widgets.list` reports both:
`id` is the manager's primary key, the widget's folder path plus its file name
(`Automation\Bots\Vanquish/PyQuishAI_BT.py`; pass it back verbatim, folder
separators included), and `name` is the script file stem (`PyQuishAI_BT`). Use
the id in write commands: two widgets can share a file name in different folders,
and the plain name cannot tell them apart. The plain name still resolves as the
fallback, which keeps a one-off `PyQuishAI_BT` convenient.

Each of these commands acts on the one client you target, and both the enabled
state and a widget's own settings are **per account**: a multibox rig needs one
call per client, and enabling a widget on the main says nothing about the alts.

### What a remote caller is allowed to change, and how it is reached

The write commands (`widgets.enable`, `widgets.disable`, `widgets.start`,
`widgets.start_at_step`, `widgets.stop`, `widgets.reload`, `widgets.config.set`)
are the same actions the widget manager's own window performs. The bridge grants
no privilege of its own; what gates them is reachability and per-call guards:

- The control API binds `127.0.0.1` only (`--control-host` defaults to it), so
  nothing off the machine can call it. **It has no authentication of its own**: a
  process on the same machine that can open the loopback port can drive any of
  these commands. The `--token` handshake protects the widget ingress, not the
  control API. Do not point `--control-host` at a routable address or forward the
  port.
- `widgets.enable`, `widgets.start`, `widgets.start_at_step` and `widgets.reload`
  refuse while a map is loading, because the module would run its first frame
  against a half-loaded map.
- `widgets.start` requires the widget to be enabled and to own a botting tree;
  `widgets.start_at_step` has the same requirement plus an exact named step;
  `widgets.stop` restores what starting took over.
- `widgets.config.set` only reaches a widget that declares `bridge_config_set`,
  and the widget itself may refuse a value in a state its own window forbids.

`widgets.status` reports `botting_tree: null` until the widget has built its tree,
which a freshly enabled widget does on its first frame. Reading status never
creates one. Once a tree exists, single-widget responses carry
`botting_tree.current_step` and `botting_tree.steps`; `current_step` mirrors the
step the UI's Current line shows and advances on the planner's next tick.

The MCP server exposes them as `list_widgets`, `get_widget_status`,
`enable_widget`, `disable_widget`, `start_widget`, `start_widget_at_step` and
`stop_widget`, each taking the usual `hwnd`/`pid` plus `name`;
`start_widget_at_step` also takes `step`; `reload_widgets` takes only
`hwnd`/`pid`.

### Reloading widgets to pick up code changes

`widgets.reload` is the supported way to get a change under a personal `Widgets/` folder or
`apps/py4gw/` into a client that is already running. The manager imports a
widget file fresh on every load, but a plain `import` of a support package
resolves from `sys.modules`, so the widget file has to drop its own package
first: the bridge client widget clears `apps.bridge` before importing it. Any other
widget that wraps a package needs the same treatment, or a reload only rebinds
the module it already had.

Two behaviours follow from how the manager reloads, and both surprise the first
time:

- The reload is **deferred to the next frame**. `reload_widgets()` disables every
  enabled widget before rediscovering them, and this widget's `on_disable` closes
  the bridge socket. A command's reply is queued after its handler returns and
  the socket loop is what flushes it, so a reload run inside the handler would
  answer into a closed socket. The command answers `scheduled: true` and the
  `main()` of the next frame does the work.
- The bridge **reconnects under a new session id**. Give it a moment before the
  next call, or `client.request` will still be resolving the session that just
  closed. `started_before` in the reply lists the botting trees the reload
  stopped, so a run is not lost silently.

The response also carries the `note` that says all of this, for clients that read
the payload instead of this file.

### Configuring a widget

`widgets.config.get` reports what a widget exposes; `widgets.config.set` writes
through the widget's own setter, so the widget keeps ownership of its state and
of the rules around it. Nothing is written behind the widget's back: it decides
what it accepts, and answers with the reason when it refuses.

`PyQuishAI_BT` is the first widget to declare the surface:

```text
get_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT"}
  -> config: {"automatic_zquest": false, "take_zquest": true, "loop_runs": false,
              "queue": [], "regions": ["Proph_Ascalon", ...], "locked": false,
              "writable": true,
              "writable_keys": ["automatic_zquest", "queue_add_map", "queue_add_region",
                                "queue_add", "queue_remove_map", "clear_queue"]}

set_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT", "values": {"automatic_zquest": true}}
set_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT",
                   "values": {"queue_add_map": {"region": "Proph_Ascalon", "map": "The_Great_Northern_Wall"}}}
set_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT", "values": {"queue_add_region": "Proph_Ascalon"}}
set_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT",
                   "values": {"queue_add": [{"region": "Proph_Ascalon"},
                                            {"region": "Proph_NorthernShiverpeaks",
                                             "map": "Ice_Tooth_Cave"}]}}
set_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT",
                   "values": {"queue_remove_map": {"region": "Proph_Ascalon", "map": "The_Great_Northern_Wall"}}}
set_widget_config {"hwnd": 123456, "name": "PyQuishAI_BT", "values": {"clear_queue": true}}
```

Its queue keys accept the names the catalogue uses, which is what `regions`
reports and what the widget's own combos show:

- `queue_add_map` takes one `{region, map}`; `queue_add_region` appends every map
  of a region in catalogue order.
- `queue_add` takes a **list** of additions and is the one to use for more than
  one: an entry with a `map` queues that map, an entry with only a `region`
  queues the whole region, and both shapes can be mixed in the same list. The
  batch is validated as a whole — one bad entry adds nothing and the error names
  it — because a queue half-applied by a typo is worse than one that refused.
- `queue_remove_map` drops one queued `{region, map}` and is deliberately not
  validated against the catalogue: the queue is the authority on what it holds.
- `clear_queue` empties it.

The adds answer `added` and the removals answer `removed`, both counting what
actually changed. A map that was already queued (or was never there) comes back
`0` instead of an error: repeating is an intent a caller holds in a loop across
clients, and "already done" is not a failure.

Its refusals are the ones its own Config panel already enforces:

| Error | Why |
|---|---|
| `guard_widget_running` | that panel is disabled while the botting tree is started |
| `guard_queue_not_empty` | automatic ZQuest handling cannot be switched on with a queued run: a queue picks its own maps and `take_zquest` would be forced off anyway |
| `guard_automatic_zquest` | and the mirror of it: nothing is queued while automatic handling is on, because its own queue buttons are disabled too. Switching it off in the same call is allowed — the keys apply in the order listed above |
| `unknown_setting` | the key is not in `writable_keys` |
| `unknown_region` / `unknown_map` | the name is not in the catalogue; the message lists what is |
| `invalid_value` | `clear_queue` only accepts `true`, `queue_add_map` and `queue_remove_map` need both names, and `queue_add` needs a non-empty list |

A widget that is not enabled yet answers `widget_module_missing`: there is no
module to ask, so enable it first.

The writes go through the same helpers the panel uses, so switching automatic
handling on clears `loop_runs`, re-derives `take_zquest`, drops the stale
auto-definition, rebuilds the plan and persists the change to the widget's own
INI. That is the whole reason the surface exists: a caller that set the module
global itself would leave every one of those behind.

Typical run of a bot widget, end to end:

```text
enable_widget  {"hwnd": 123456, "name": "PyQuishAI_BT"}
start_widget   {"hwnd": 123456, "name": "PyQuishAI_BT"}   -> botting_tree.started = true
get_widget_status {"hwnd": 123456, "name": "PyQuishAI_BT"}
stop_widget    {"hwnd": 123456, "name": "PyQuishAI_BT"}
```

`system.list_namespaces` now returns both:

- `namespaces`: the ordered list of bridge namespace handles
- `details`: per-namespace metadata including source (`py4gw` vs `GLOBAL_CACHE`), kind (`corelib` vs `cache`), and whether the label is historically ambiguous

The daemon also exposes:

- `client.list_namespaces` for normalized namespace metadata at the control layer

`system.list_commands` returns structured command metadata including:

- `command`
- `access` (`read`, `write`, or `dynamic`)
- `safety` (`safe`, `guarded`, or `restricted`)
- `kind` (`curated` or `reflection`)
- `scope`
- optional `guards`

The daemon also exposes:

- `client.list_commands` for normalized command metadata at the control layer

## From an instruction to the calls

A request of the shape *"connect to this account, enable that widget with this
setting, start it"* always needs the same handful of calls, in the same order.
The vocabulary maps like this:

| The instruction says | The call is | What it needs |
|---|---|---|
| "connect to `<account>`" | `list_clients`, then match `character_name` or `account_email` | the bridge has no "current" client |
| "enable `<widget>`" | `enable_widget` | the plain name, exact case; refused while a map loads |
| "with `<setting>`" | `set_widget_config` | **before** starting |
| "start it" | `start_widget` | enabled, and it must own a botting tree |
| "stop it" / "disable it" | `stop_widget` / `disable_widget` | stopping does not disable; disabling does not stop |
| "reload it" | `reload_widgets` | stops whatever was running |
| just "tell me its configuration" | `get_widget_config` | read only, no side effects |

The sequence, with the check each step gives back:

```text
1. list_clients                  -> the hwnd, matched by character or account
2. enable_widget                 -> enabled: true, module_loaded: true
3. get_widget_config             -> writable_keys: what step 4 will accept
4. set_widget_config             -> applied: [...], config: {...}
5. start_widget                  -> botting_tree.started: true
```

Step 3 is not ceremony: the settings belong to the widget, not to the bridge, so
`writable_keys` is the only authority on what a given widget takes. Step 4 must
come before step 5 because `bridge_config_set` refuses while the tree runs — a
running plan was already built from the old settings, and half-applying new ones
would leave the two disagreeing.

When a step is refused, the bridge names the reason (`guard_map_loading`,
`guard_queue_not_empty`, `unknown_setting`, `widget_not_found`…). Only the ones
carrying `retryable: true` are worth retrying; the rest need a different
decision, not a second attempt.

### Names that have to be exact

- The widget is its **file stem, exact case**: `PyQuishAI_BT`, not `PyQuishAI`
  and not `pyquishai_bt`. A near miss answers `widget_not_found`, and no amount
  of fuzzy matching on the caller's side fixes a name the manager does not index.
- The settings use the names `writable_keys` reports, in their own casing:
  `automatic_zquest`, not the label its window shows (`Automatic ZQuest
  handling`). The label is for humans, the key is for the bridge.
- The account can be named by character or by account email — both are in the
  `list_clients` record. The character name is shorter and is what the daemon
  shows; the email is the only stable key across renames.

Worked example, instruction first:

```text
"connect to Example Hero, enable PyQuishAI_BT with automatic zquest on, start it"

list_clients                    -> hwnd 123456, character_name "Example Hero"
enable_widget    123456         -> enabled: true, module_loaded: true
get_widget_config 123456        -> writable_keys: [automatic_zquest, clear_queue]
set_widget_config automatic_zquest = true
                                -> applied: [automatic_zquest], take_zquest: false -> true
start_widget     123456         -> botting_tree.started: true, was_started: false
get_widget_status 123456        -> started: true, paused: false
```

That last line is worth insisting on: `start_widget` answers with the tree as it
is *after* the call (`botting_tree.started`) and, separately, `was_started` with
what it was before — so one response already tells you both, and a follow-up
`get_widget_status` is only there to confirm nothing dropped it back.

## Bridge Namespaces (generic access)

The bridge exposes namespace projections via `<namespace>.list_methods` and `<namespace>.call`.

These names are bridge-facing handles. They are not the authoritative architectural layer definitions for the underlying library.

### Bridge namespaces mapped to `apps/py4gw/engine/game` source-of-truth libraries

- `map`
- `player`
- `agent`
- `agent_array`
- `party_raw`
- `party_corelib`
- `party_wrapper`
- `skill`
- `skillbar_raw`
- `skillbar_corelib`
- `skillbar_wrapper`
- `inventory_raw`
- `inventory_corelib`
- `inventory_wrapper`
- `quest_raw`
- `quest_corelib`
- `quest_wrapper`
- `effects_raw`
- `effects_corelib`
- `effects_wrapper`

### Bridge namespaces mapped to `GLOBAL_CACHE`

- `party`
- `party.players`
- `party.heroes`
- `party.henchmen`
- `party.pets`
- `skillbar`
- `inventory`
- `quest`
- `effects`
- `shmem`

In practical terms:

- `map`, `player`, `agent`, `agent_array`, `party_raw`, `skill`, `skillbar_raw`, `inventory_raw`, `quest_raw`, and `effects_raw` are bridge projections over `apps/py4gw/engine/game` source-of-truth libraries.
- Those `apps/py4gw/engine/game` libraries themselves sit above the foundational base (`Gw.exe` plus the primitive extraction paths).
- `party`, `party.players`, `party.heroes`, `party.henchmen`, `party.pets`, `skillbar`, `inventory`, `quest`, `effects`, and `shmem` are bridge projections over `GLOBAL_CACHE`.
- The `_raw` suffixes in bridge namespace names are historical bridge labels and do not mean the bridge is bypassing `apps/py4gw/engine/game` and exposing the lowest-level base directly.
- Preferred clear aliases are now `party_corelib`, `skillbar_corelib`, `inventory_corelib`, `quest_corelib`, and `effects_corelib`.
- Older compatibility aliases remain available: `party_wrapper`, `skillbar_wrapper`, `inventory_wrapper`, `quest_wrapper`, and `effects_wrapper`.
- These bridge namespaces are implementation handles for remote access, not a canonical statement of the full Py4GW architecture.

## Generic call examples by layer

### Player

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.call --params-json "{\"method\":\"GetXY\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.call --params-json "{\"method\":\"GetTargetID\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd player.call --params-json "{\"method\":\"IsPlayerLoaded\",\"args\":[]}"
```

### Agent / AgentArray

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent_array.call --params-json "{\"method\":\"GetAllyArray\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent.call --params-json "{\"method\":\"GetXY\",\"args\":[12345]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd agent.call --params-json "{\"method\":\"IsDead\",\"args\":[12345]}"
```

### Party (cache/service layer)

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd party.call --params-json "{\"method\":\"GetPartyID\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd party.call --params-json "{\"method\":\"GetPartySize\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd party.call --params-json "{\"method\":\"IsPartyLoaded\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd party.players.call --params-json "{\"method\":\"GetAgentIDByLoginNumber\",\"args\":[1]}"
```

### Inventory (cache/service layer)

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd inventory.call --params-json "{\"method\":\"GetFreeSlotCount\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd inventory.call --params-json "{\"method\":\"GetGoldOnCharacter\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd inventory.call --params-json "{\"method\":\"GetModelCount\",\"args\":[2992]}"
```

### Skillbar (cache/service layer)

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd skillbar.call --params-json "{\"method\":\"GetZeroFilledSkillbar\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd skillbar.call --params-json "{\"method\":\"GetCasting\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd skillbar.call --params-json "{\"method\":\"GetHoveredSkillID\",\"args\":[]}"
```

### Quest

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd quest.call --params-json "{\"method\":\"GetActiveQuest\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd quest_raw.call --params-json "{\"method\":\"GetQuestLogIds\",\"args\":[]}"
```

### Shared Memory / Multibox state

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd shmem.call --params-json "{\"method\":\"GetNumActivePlayers\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd shmem.call --params-json "{\"method\":\"GetAllMessages\",\"args\":[]}"
python -m apps.bridge.cli request --hwnd <HWND> --cmd shmem.call --params-json "{\"method\":\"GetAllAccountData\",\"args\":[]}"
```

## Cross-account command examples (shmem)

Use the curated `shmem.send_command` helper when you want to send commands through the existing Messaging/shared-memory pipeline.

### Example: Send a remote message (generic)

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd shmem.send_command --params-json "{\"receiver_email\":\"alt@example.com\",\"command\":\"TravelToMap\",\"msg_params\":[55,0,1,0]}" --poll
```

Notes:

- `command` can be enum name (string) or numeric enum value
- `msg_params` maps to `SharedMessageStruct.Params` (up to 4 numbers)
- `extra_data` can be provided as a list of strings

With `extra_data`:

```powershell
python -m apps.bridge.cli request --hwnd <HWND> --cmd shmem.send_command --params-json "{\"receiver_email\":\"alt@example.com\",\"command\":\"LoadSkillTemplate\",\"msg_params\":[0,0,0,0],\"extra_data\":[\"OQhjUxmM5QAA\"]}" --poll
```

## Async / status model

For queued or shmem-backed operations:

- the bridge returns an immediate response
- the daemon request id is the tracked operation id
- poll with `status` or `request --poll`

States typically include:

- `queued`
- `running`
- `completed`
- `failed`
- `expired`

## What this is useful for (practical)

### AI-assisted scripting

An AI tool (later MCP adapter) can:

- inspect methods on real runtime layers
- read live state
- test generated calls against a real client
- iterate faster with less guesswork

### Multi-client orchestration

One daemon can manage multiple clients and route by `HWND`. There is no fan-out:
the loop is yours, and it is small.

```python
# Each tool(...) is one tools/call. The client list is resolved per run.
clients = tool("list_clients")["result"]["clients"]
for client in clients:
    tool("enable_widget", {"hwnd": client["hwnd"], "name": "PyQuishAI_BT"})
    tool("get_widget_config", {"hwnd": client["hwnd"], "name": "PyQuishAI_BT"})
```

Two rules keep that loop honest:

- Resolve the list **per run**, never from a cached file: a restarted client
  answers to a new `hwnd`, and the old one answers `client_not_found`.
- Do not assume the clients share a state. One that is mid-map-load refuses
  `enable_widget`, `start_widget` and `set_widget_config` with
  `guard_map_loading` and `retryable: true`: retry that client, do not abort the
  loop.

`shmem.send_command` is the exception worth knowing: it is the only thing that
reaches another account in a single call, because it writes to shared memory
instead of asking the daemon to route somewhere else. The receiver's Messaging
widget is what acts on it.

### Stress testing (live)

You can script repeated calls via CLI or a future adapter and collect structured responses/status from real clients.

## Troubleshooting

### `list-clients` is empty

- Ensure daemon is running
- Ensure the Bridge Client widget is enabled
- Verify host/port/token match in widget UI
- Click `Apply Connection Settings`

### Auth token mismatch

- The daemon token and widget token must match exactly
- If daemon runs without `--token`, token check is effectively disabled

### `client_not_found`

- The target `HWND`/`PID` is not currently connected
- Run `list-clients` again and use the current value

### `guard_*` errors (e.g., map loading/cinematic)

- These are runtime guard checks from the bridge/action layer
- Retry when the client is in a valid state

### Generic `.call` returns `repr(...)`

- Some return values are complex native/Python objects
- Use curated endpoints for stable structured output where available
- Or call smaller methods that return primitives/lists

### `player.get_state` reports `player: null`

- Map transitions and loading screens have no player to read
- Treat `player` as optional: `player = state.get("player") or {}`
- The same applies to `position` inside it, and to any monitor that samples while
  the party crosses a portal
- `map.get_state` also reports `Unknown Map ID`, `map_id: 0` and `(0, 0)` in that
  window

### A poller gets no output back

- `client.request` answers with the call's payload, never with the script's
  stdout: the console text stays in the client
- Write results to a file and read it, or expose them through a namespace method
  and call it

## Next steps (recommended)

1. Build higher-level MCP tools on top of the `apps.bridge.daemon` control API
2. Add more curated commands for common workflows (`party.*`, `inventory.*`, `skillbar.*`)
3. Add `test.*` namespace for stress/repeat/analyze helpers
4. Add logging/capture tools for automated test runs
