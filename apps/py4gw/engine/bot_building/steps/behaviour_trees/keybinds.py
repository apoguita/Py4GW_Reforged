"""`BT.Keybinds`: press the game's own key bindings."""

from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.game.UIManager import UIManager


def _log(source: str, message: str, *, log: bool = False, message_type=Console.MessageType.Info) -> None:
    ConsoleLog(source, message, message_type, log=log)


def _fail_log(source: str, message: str, message_type=Console.MessageType.Warning) -> None:
    ConsoleLog(source, message, message_type, log=True)


class BTKeybinds:
    """
    Public BT helper group for keybind-trigger routines.

    Meta:
      Expose: true
      Audience: advanced
      Display: Keybinds
      Purpose: Group public BT routines related to pressing configured keybinds.
      UserDescription: Built-in BT helper group for keybind-trigger routines.
      Notes: Public `PascalCase` methods in this class are discovery candidates when marked exposed.
    """
    @staticmethod
    def PressKeybind(keybind_index:int, duration_ms:int=125, log:bool=False):
        """
        Build a tree that presses a configured keybind for a short duration.

        Meta:
          Expose: true
          Audience: intermediate
          Display: Press Keybind
          Purpose: Press and release a UI keybind by index.
          UserDescription: Use this when you want a behavior tree to trigger a configured keybind.
          Notes: Holds the key down for `duration_ms`, then releases it and logs the action when enabled.
        """
        def _keydown():
            """
            Press the configured keybind down.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Key Down Helper
              Purpose: Issue the low-level key-down event for the configured keybind.
              UserDescription: Internal support routine.
              Notes: Returns success immediately after the key-down request.
            """
            if keybind_index < 0:
                _fail_log("PressKeybind", f"Failed to press keybind: invalid keybind index {keybind_index}.")
                return BehaviorTree.NodeState.FAILURE
            UIManager.Keydown(keybind_index,0)
            return BehaviorTree.NodeState.SUCCESS
        
        def _keyup():
            """
            Release the configured keybind.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Key Up Helper
              Purpose: Issue the low-level key-up event for the configured keybind.
              UserDescription: Internal support routine.
              Notes: Returns success immediately after the key-up request.
            """
            if keybind_index < 0:
                _fail_log("PressKeybind", f"Failed to release keybind: invalid keybind index {keybind_index}.")
                return BehaviorTree.NodeState.FAILURE
            UIManager.Keyup(keybind_index,0)
            return BehaviorTree.NodeState.SUCCESS
        
        def _log_action():
            """
            Log the completed keybind press action.

            Meta:
              Expose: false
              Audience: advanced
              Display: Internal Keybind Log Helper
              Purpose: Emit the optional log message for the enclosing keybind routine.
              UserDescription: Internal support routine.
              Notes: Returns success whether logging is enabled or not.
            """
            _log("PressKeybind", f"Pressed keybind index {keybind_index} for {duration_ms}ms.", log=log)
            return BehaviorTree.NodeState.SUCCESS
        
        tree = BehaviorTree.SequenceNode(
                children=[
                    BehaviorTree.ActionNode(name="KeyDown", action_fn=_keydown, aftercast_ms=duration_ms),
                    BehaviorTree.ActionNode(name="KeyUp", action_fn=_keyup, aftercast_ms=50 ),
                    BehaviorTree.ActionNode(name="LogAction", action_fn=_log_action)
                ]
        )
        bt = BehaviorTree(root=tree)
        return bt
