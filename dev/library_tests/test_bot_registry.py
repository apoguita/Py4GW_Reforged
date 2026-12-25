"""BotRegistry pauses only running bots and resumes only the ones it paused."""

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[2]


def _load_registry():
    # Load by path: importing the py4gw package would pull in native modules.
    spec = importlib.util.spec_from_file_location(
        "bot_registry_under_test", ROOT / "apps/py4gw/engine/systems/widget_loader/bot_registry.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeFSM:
    def __init__(self, paused=False, finished=False):
        self.paused = paused
        self.finished = finished

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def is_paused(self):
        return self.paused


class FsmBot:
    """Shape of BottingClass: config.fsm_running + config.FSM."""

    def __init__(self, running=True, paused=False):
        self.config = NS(fsm_running=running, FSM=FakeFSM(paused=paused))


class TreeBot:
    """Shape of BottingTree: IsStarted/IsPaused/Pause."""

    def __init__(self, started=True, paused=False):
        self.started = started
        self.paused = paused

    def IsStarted(self):
        return self.started

    def IsPaused(self):
        return self.paused

    def Pause(self, pause=True):
        self.paused = pause


class BotRegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = _load_registry()

    def test_pauses_only_running_bots_of_both_kinds(self):
        running_fsm, idle_fsm = FsmBot(), FsmBot(running=False)
        running_tree, user_paused_tree = TreeBot(), TreeBot(paused=True)
        bots = [running_fsm, idle_fsm, running_tree, user_paused_tree]
        for bot in bots:
            self.reg.register(bot)

        paused = self.reg.pause_running()

        self.assertCountEqual(paused, [running_fsm, running_tree])
        self.assertTrue(running_fsm.config.FSM.is_paused())
        self.assertTrue(running_tree.IsPaused())
        self.assertFalse(idle_fsm.config.FSM.is_paused())

        self.reg.resume(paused)

        self.assertFalse(running_fsm.config.FSM.is_paused())
        self.assertFalse(running_tree.IsPaused())
        # A bot the user paused is left paused.
        self.assertTrue(user_paused_tree.IsPaused())

    def test_gadgets_are_reserved_only_while_the_bot_runs(self):
        bot, other = TreeBot(), TreeBot()
        setattr(bot, "reserved_gadget_ids", (8932,))
        self.reg.register(bot)
        self.reg.register(other)

        self.assertEqual(self.reg.reserved_gadgets(), {8932})

        bot.Pause()
        self.assertEqual(self.reg.reserved_gadgets(), set())

    def test_bot_stopped_while_paused_can_start_again(self):
        fsm_bot, tree_bot = FsmBot(), TreeBot()
        self.reg.register(fsm_bot)
        self.reg.register(tree_bot)
        paused = self.reg.pause_running()

        fsm_bot.config.fsm_running = False
        tree_bot.started = False
        self.reg.resume(paused)

        # FSM.start() keeps the paused flag, so a stopped FSM bot is still unpaused here or it
        # would stay frozen after its next start. BottingTree.Start() clears its own flag.
        self.assertFalse(fsm_bot.config.FSM.is_paused())
        self.assertTrue(tree_bot.IsPaused())

    def test_hold_repauses_a_bot_that_resumed_itself(self):
        fsm_bot, user_bot = FsmBot(), FsmBot()
        self.reg.register(fsm_bot)
        paused = self.reg.pause_running()
        self.reg.register(user_bot)

        # The bot's own event coroutine ends with FSM.resume() during the hold.
        fsm_bot.config.FSM.resume()
        self.reg.hold(paused)

        self.assertTrue(fsm_bot.config.FSM.is_paused())
        # Only bots this module paused are held.
        self.assertFalse(user_bot.config.FSM.is_paused())

        self.reg.resume(paused)
        self.assertFalse(fsm_bot.config.FSM.is_paused())

    def test_finished_fsm_is_not_running(self):
        bot = FsmBot()
        bot.config.FSM.finished = True
        self.reg.register(bot)
        self.assertEqual(self.reg.running_bots(), [])

    def test_unloaded_bot_drops_out(self):
        bot = FsmBot()
        self.reg.register(bot)
        del bot
        self.assertEqual(self.reg.running_bots(), [])


if __name__ == "__main__":
    unittest.main()
