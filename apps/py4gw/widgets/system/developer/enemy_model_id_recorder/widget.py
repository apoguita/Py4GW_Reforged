from collections import OrderedDict

import PyImGui

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.storage.JsonFactory import JsonFactory
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range

_agents = JsonFactory("Bots/marks_coding_corner/recorded_agents.json")
recorded_agents = OrderedDict()


def save_agents():
    """Save recorded agent data (sorted by name)."""
    _agents.set_json("agents", dict(recorded_agents))


def load_agents():
    """Load saved agents."""
    data = _agents.get_json("agents", {})
    # Sort alphabetically by name
    return OrderedDict(sorted(data.items()))


def record_current_enemies():
    """Scan nearby enemies and record their names + model IDs."""
    global recorded_agents

    player_x, player_y = Player.GetXY()
    enemy_agent_ids = Routines.Agents.GetFilteredEnemyArray(
        player_x, player_y, Range.SafeCompass.value
    )

    added = 0
    for agent_id in enemy_agent_ids:
        agent = Agent.GetAgentByID(agent_id)
        if not agent or agent.agent_id == 0:
            continue

        name = Agent.GetNameByID(agent.agent_id)
        model_id = Agent.GetModelID(agent.agent_id)
        if not name:
            continue

        # Only record if name not already present
        if name not in recorded_agents:
            recorded_agents[name] = {
                "model_id": model_id,
                "agent_id": agent.agent_id
            }
            added += 1

    if added:
        # Keep alphabetical order
        recorded_agents = OrderedDict(sorted(recorded_agents.items()))
        save_agents()
        ConsoleLog("Agent Recorder", f"Added {added} new agent(s).")
    else:
        ConsoleLog("Agent Recorder", "No new agents found.")


def main():
    global recorded_agents

    if not recorded_agents:
        recorded_agents = load_agents()

    if PyImGui.begin("Agent Recorder"):
        PyImGui.text("Enemy Agent Name Recorder")
        PyImGui.separator()

        if PyImGui.button("SCAN & RECORD"):
            record_current_enemies()

        if PyImGui.button("CLEAR ALL"):
            recorded_agents.clear()
            save_agents()
            ConsoleLog("Agent Recorder", "Cleared all recorded agents.")

        PyImGui.separator()

        if PyImGui.begin_table("Recorded Agents", 3):
            PyImGui.table_setup_column("Model ID")
            PyImGui.table_setup_column("Name")
            PyImGui.table_setup_column("")  # remove button
            PyImGui.table_headers_row()

            remove_key = None
            for name, info in recorded_agents.items():
                PyImGui.table_next_row()
                PyImGui.table_next_column()
                PyImGui.text(str(info["model_id"]))
                PyImGui.table_next_column()
                PyImGui.text(name)
                PyImGui.table_next_column()
                if PyImGui.button(f"Remove##{name}"):
                    remove_key = name

            PyImGui.end_table()

            if remove_key:
                recorded_agents.pop(remove_key, None)
                save_agents()
                ConsoleLog("Agent Recorder", f"Removed: {remove_key}")

        PyImGui.end()


if __name__ == "__main__":
    main()
