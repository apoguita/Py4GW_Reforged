
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.UIManager import UIManager
from py4gw.engine.game_data.ui_enums import EnumPreference
from py4gw.engine.game_data.ui_enums import FrameLimiter

update_timer = ThrottledTimer(5000)  # 1 second timer

def main():
    global update_timer
    if not Routines.Checks.Map.MapValid():
        return
    
    if update_timer.IsExpired():
        update_timer.Reset()
        frame_limit = UIManager.GetEnumPreference(EnumPreference.FrameLimiter.value)
        if FrameLimiter._None.value < frame_limit > FrameLimiter._60.value:
            UIManager.SetEnumPreference(EnumPreference.FrameLimiter, FrameLimiter._60.value)

if __name__ == "__main__":
    main()
