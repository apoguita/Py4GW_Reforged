# Bridge and MCP Documentation Map

This folder contains the architecture note for exposing Py4GW capabilities to
external operators and MCP clients. It is separate from the shared-memory
implementation records and from `apps/bridge/`, which contains the bridge
implementation and its local operator guide.

## Authority and status

- `mcp-bridge.md` is the MCP-facing architecture and planning note, not the
  complete conceptual architecture source.
- `docs/architecture/reference/py4-gw-conceptual-model.md` remains the conceptual source of truth.
- `apps/bridge/README.md` documents daemon, injected client, CLI, MCP, and
  transport operation.
- `apps/bridge/mcp_server.py`, `apps/bridge/daemon.py`, and `apps/bridge/cli.py` are current
  implementation entry points; inspect them before treating the note's
  "missing" list as current.
- The adapter intentionally exposes a narrow safe tool set. Do not infer that
  arbitrary reflective or mutating bridge calls are supported.

## Related integration records

- `../shared-memory/README.md` — Python/C++ shared-memory writer migration and
  layout invariants.
- `../../../apps/py4gw/engine/systems/accounts/shared_memory_manager.py` — shared-memory consumer
  implementation.
- `../../../apps/py4gw/widgets/system/developer/bridge_client/widget.py` — injected bridge client.

## Review order

1. Read the conceptual model for layer ownership.
2. Read `mcp-bridge.md` for bridge namespace and exposure assumptions.
3. Inspect the daemon, CLI, MCP adapter, and injected client for current
   behavior.
4. Consult `apps/bridge/README.md` for bridge operator procedures.
