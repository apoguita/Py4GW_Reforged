# Reload imports
import importlib
import os

from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.widgets.campaigns.eye_of_the_north.minigames.polymock import gui
from py4gw.widgets.campaigns.eye_of_the_north.minigames.polymock._shared import combat
from py4gw.widgets.campaigns.eye_of_the_north.minigames.polymock._shared import state

importlib.reload(gui)
importlib.reload(combat)
importlib.reload(state)

throttle_timer = ThrottledTimer(250)
script_directory = os.path.dirname(os.path.abspath(__file__))

combat_handler = combat.Combat()
widget_state = state.WidgetState()
ui = gui.UI()

def main():    
    if not Routines.Checks.Map.MapValid():
        return    
            
    widget_state.update()
    ui.draw()
    
    if not Map.IsExplorable():
        return                    
                     
    if throttle_timer.IsExpired():
        throttle_timer.Reset()
        
        combat_handler.Fight()
        
        
        

__all__ = ['main']
