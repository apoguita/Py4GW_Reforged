"""Exercise the Messaging resign handler with the game APIs doubled."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


MESSAGING = Path(__file__).resolve().parents[2] / "Widgets/System/Messaging.py"


class SharedResignTests(unittest.TestCase):
    def run_request(self, sender="peer", *, map_id=104, party_id=7, member_name="Peer",
                    roster_ids=(25, 30), recipient="local", loaded=True):
        tree = ast.parse(MESSAGING.read_bytes(), filename=str(MESSAGING))
        tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in {"Resign", "_is_resign_sender_in_local_party"}]
        account = NS(
            IsSlotActive=True,
            IsAccount=True,
            AgentPartyData=NS(PartyID=party_id),
            AgentData=NS(AgentID=30, CharacterName="Peer",
                         Map=NS(MapID=map_id, Region=0, District=1, Language=0)),
        )
        commands, running, finished = [], [], []
        env = {
            "SharedMessageStruct": object,
            "GLOBAL_CACHE": NS(
                ShMem=NS(GetAccountDataFromEmail=lambda email: account if email == "peer" else None,
                         MarkMessageAsRunning=lambda *args: running.append(args),
                         MarkMessageAsFinished=lambda *args: finished.append(args)),
                Party=NS(
                    IsPartyLoaded=lambda: loaded, GetPartyID=lambda: 7,
                    GetPlayers=lambda: [NS(login_number=agent_id) for agent_id in roster_ids],
                    Players=NS(GetAgentIDByLoginNumber=lambda login: login,
                               GetPlayerNameByLoginNumber=lambda _login: member_name),
                ),
            ),
            "Map": NS(GetMapID=lambda: 104, GetRegion=lambda: (0,), GetDistrict=lambda: 1,
                      GetLanguage=lambda: (0,)),
            "Player": NS(GetAccountEmail=lambda: "local", GetAgentID=lambda: 25,
                         SendChatCommand=commands.append),
            "Routines": NS(Checks=NS(Map=NS(MapValid=lambda: loaded)), Yield=NS(wait=lambda _ms: iter(()))),
            "ConsoleLog": lambda *_args: None,
            "Console": NS(MessageType=NS(Warning=0, Info=1)),
            "MODULE_NAME": "Messaging",
            "time": NS(monotonic=lambda: 100),
            "_RESIGN_DEDUP_MS": 500,
            "_last_resign_ms_by_email": {},
        }
        exec(compile(tree, str(MESSAGING), "exec"), env)
        for index in (1, 2):
            list(env["Resign"](index, NS(SenderEmail=sender, ReceiverEmail=recipient)))
        self.assertEqual(finished, [(recipient, 1), (recipient, 2)])
        self.assertEqual(bool(running), bool(commands))
        return commands

    def test_rejects_separate_party_and_unverified_sender(self):
        self.assertEqual(self.run_request(map_id=333), [])
        self.assertEqual(self.run_request(party_id=8), [])
        self.assertEqual(self.run_request(member_name="Another Character"), [])
        self.assertEqual(self.run_request(roster_ids=(25,)), [])
        self.assertEqual(self.run_request(roster_ids=(30,)), [])
        self.assertEqual(self.run_request(sender="unknown"), [])
        self.assertEqual(self.run_request(recipient="another-client"), [])
        self.assertEqual(self.run_request(loaded=False), [])

    def test_preserves_same_party_and_solo_self_resign_and_deduplication(self):
        self.assertEqual(self.run_request(), ["resign"])
        self.assertEqual(self.run_request(sender="local", roster_ids=(25,)), ["resign"])
        self.assertEqual(self.run_request(sender="local", roster_ids=()), [])


if __name__ == "__main__":
    unittest.main()
