        

from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.engine.game.UIManager import UIManager
from py4gw.widgets.interface.map.sulfurous_runner.globals import Global
from py4gw.widgets.interface.map.sulfurous_runner.pathing import search_paths
from py4gw.widgets.interface.map.sulfurous_runner.pathing import update_waypoints
from py4gw.widgets.interface.map.sulfurous_runner.settings import Settings
from py4gw.widgets.interface.map.sulfurous_runner.ui import draw_configure
from py4gw.widgets.interface.map.sulfurous_runner.ui import draw_flags
from py4gw.widgets.interface.map.sulfurous_runner.ui import draw_paths

g = Global()

settings = Settings()

draw_throttle = ThrottledTimer(2000)
path_throttle = ThrottledTimer(250)


def configure():
    draw_configure()
    pass

def main():            
    if Routines.Checks.Map.IsLoading():
        draw_throttle.Reset()
        return
      
    if not Routines.Checks.Map.IsMapReady():
        draw_throttle.Reset()
        return
        
    if not Routines.Checks.Map.IsExplorable():
        draw_throttle.Reset()
        return
    
    if UIManager.IsWorldMapShowing():
        draw_throttle.Reset()
        return
        
    if not settings.draw_flags and not settings.draw_paths:
        return

    update_waypoints()
    search_paths()
    
    if draw_throttle.IsExpired():
        if settings.draw_flags:
            draw_flags(
                g.waypoints.get(Map.GetMapID(), []),
                settings.flag_color,
                settings.use_flag_collision
            )
        
        if settings.draw_paths:
            draw_paths(
                g.paths,
                settings.path_color,
                g.closest_waypoint,
                settings.use_path_collision
            )

__all__ = ["main", "configure"]
