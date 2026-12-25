
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.texture_enums import get_texture_for_model
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.model_enums import ModelID

BOT_NAME = "The Crystalline Farm"
MODEL_ID_TO_FARM = ModelID.Feathered_Crest
OUTPOST_TO_TRAVEL = 206  # Deldrimor war camp
COORD_TO_EXIT_MAP = (-2854, -3613)  # Deldrimor war camp exit to Grenth Footprint
EXPLORABLE_TO_TRAVEL = 191  # Grenth Footprint

opened_chests: set[int] = set()
bot = Botting(BOT_NAME)


# ==================== FONCTIONS ====================

def DetectChestAndOpen(bot: Botting, max_distance=1000, max_attempts=3):
    """Detecte et ouvre les coffres via GetNearestGadget avec tentatives multiples"""
    coord = Player.GetXY()
    ConsoleLog(BOT_NAME, f"[DEBUG] Position: {coord}", PySystem.Console.MessageType.Info)
    
    yield from Routines.Yield.wait(2000)
    
    for attempt in range(max_attempts):
        chest_id = Routines.Agents.GetNearestGadget(max_distance)
        
        ConsoleLog(BOT_NAME, f"[DEBUG] Tentative {attempt + 1}/{max_attempts} - GetNearestGadget = {chest_id}", PySystem.Console.MessageType.Warning)
        
        if chest_id == 0:
            ConsoleLog(BOT_NAME, f"[INFO] Aucun coffre trouve (tentative {attempt + 1})", PySystem.Console.MessageType.Info)
            if attempt < max_attempts - 1:
                yield from Routines.Yield.wait(1000)
                continue
            else:
                break
        
        if chest_id in opened_chests:
            ConsoleLog(BOT_NAME, f"[INFO] Coffre {chest_id} deja traite", PySystem.Console.MessageType.Info)
            break
        
        chest_pos = Agent.GetXY(chest_id)
        player_num = Agent.GetPlayerNumber(chest_id)
        ConsoleLog(BOT_NAME, f"[SUCCESS] Coffre trouve - ID:{chest_id}, PlayerNum:{player_num}", PySystem.Console.MessageType.Warning)
        
        if chest_pos:
            chest_x, chest_y = chest_pos
            ConsoleLog(BOT_NAME, f"[ACTION] Deplacement vers ({chest_x:.0f}, {chest_y:.0f})", PySystem.Console.MessageType.Info)
            yield from Routines.Yield.Movement.FollowPath(path_points=[(chest_x, chest_y)])
            yield from Routines.Yield.wait(500)
            
            ConsoleLog(BOT_NAME, f"[ACTION] Interaction avec coffre {chest_id}...", PySystem.Console.MessageType.Info)
            yield from Routines.Yield.Agents.InteractWithAgentXY(chest_x, chest_y)
            yield from Routines.Yield.wait(1500)
            
            chest_still_exists = Agent.GetXY(chest_id)
            if not chest_still_exists:
                ConsoleLog(BOT_NAME, f"[SUCCESS] Coffre {chest_id} ouvert avec succes!", PySystem.Console.MessageType.Info)
                opened_chests.add(chest_id)
                break
            else:
                ConsoleLog(BOT_NAME, f"[WARNING] Coffre {chest_id} toujours present, nouvelle tentative...", PySystem.Console.MessageType.Warning)
                if attempt < max_attempts - 1:
                    yield from Routines.Yield.wait(500)
                else:
                    ConsoleLog(BOT_NAME, f"[WARNING] Abandon apres {max_attempts} tentatives, passage au suivant", PySystem.Console.MessageType.Warning)
                    opened_chests.add(chest_id)
    
    yield


def ResetOpenedChests():
    """Reinitialise la liste des coffres ouverts pour le prochain run"""
    global opened_chests
    opened_chests = set()
    yield




# ==================== ROUTINE PRINCIPALE ====================

def bot_routine(bot: Botting) -> None:
    bot.Events.OnPartyWipeRestartAt(f"[H]{BOT_NAME}_loop_3", also_from_town=True)
    bot.States.AddHeader(BOT_NAME)
    bot.Templates.Multibox_Aggressive()
    bot.Templates.Routines.PrepareForFarm(map_id_to_travel=OUTPOST_TO_TRAVEL)
    bot.States.AddHeader(f"{BOT_NAME}_loop")
    # At the start: after a wipe or a resign the bot jumps here, past the end of the routine.
    bot.States.AddCustomState(lambda: ResetOpenedChests(), "Reinitialiser Coffres Ouverts")
    bot.Party.SetHardMode(False)
    bot.Move.XYAndExitMap(*COORD_TO_EXIT_MAP, target_map_id=EXPLORABLE_TO_TRAVEL)
    bot.Wait.ForTime(4000)
    
    # Premier chemin de farming - Grenth Footprint
    bot.Move.XY(-2844.9, -3954.6)
    bot.Move.XY(-1120.8, -338.3)
    bot.Move.XY(-4416.6, -2605.6)
    bot.Move.XY(-5546.1, -6445.4)
    
    bot.Move.XYAndInteractNPC(-5893.00, -7661.00)
    bot.Multibox.SendDialogToTarget(0x1)  # Get quest
    
    # Deuxieme chemin de farming - Nouveau chemin optimise
    bot.Move.XY(-5345.56, -7053.34)
    bot.Move.XY(-5953.41, -5875.99)
    bot.Move.XY(-7233.55, -5920.48)
    bot.Move.XY(-8573.38, -5871.67)
    bot.Move.XY(-10648.20, -4579.88)
    bot.Move.XY(-9987.77, -3375.22)
    bot.Move.XY(-8032.36, -2356.49)
    bot.Move.XY(-6379.28, -887.81)
    bot.Move.XY(-6012.41, 380.61)
    bot.Move.XY(-8336.88, 3129.62)
    bot.Move.XY(-6269.52, 4507.12)
    bot.Move.XY(-8713.16, 6788.40)
    
    bot.Wait.ForTime(3000)  # Regroupement avant changement de map
    
    bot.Move.XYAndExitMap(-10168, 8616, 190)  # Sorrow's Furnace
    
    bot.Wait.ForTime(5000)  # Timer apres le changement de map
    
    bot.Move.XYAndInteractNPC(-16345.22, 16792.16)
    bot.Multibox.SendDialogToTarget(0x80ED01)  # Get quest
    
    # Troisieme chemin de farming - Sorrow's Furnace
    bot.Move.XY(-17021.99, 15775.23)
    # bot.Wait.ForTime(35000)   CANT SKIP CINEMATIC SINCE     
    bot.Move.XY(-14593.18, 13944.71)
    bot.Move.XY(-7829.34, 17260.79)
    bot.Move.XY(-4117.31, 14745.04)
    bot.Move.XY(-889.62, 15426.97)
    bot.Move.XY(328.98, 16636.02)
    bot.Move.XY(-730.90, 18166.77)  # XY24
    
    # PREMIER COFFRE
    bot.Move.XY(-732.62, 18188.91)
    bot.States.AddCustomState(lambda: DetectChestAndOpen(bot, max_distance=1000), "Ouvrir Premier Coffre")
    
    bot.Move.XY(3107.73, 13533.00)
    bot.Move.XY(6993.74, 12703.58)
    bot.Move.XY(12059.48, 16139.21)
    bot.Move.XY(14444.08, 16538.68)
    bot.Move.XY(16801.18, 15074.61)
    bot.Move.XY(18324.47, 17511.60)
    
    # DEUXIEME COFFRE
    bot.Move.XY(16740.12, 16897.12)
    bot.Move.XY(17000, 17000)  # Point plus proche du coffre
    bot.States.AddCustomState(lambda: DetectChestAndOpen(bot, max_distance=1000), "Ouvrir Deuxieme Coffre")
    
    bot.Move.XY(18162.17, 13624.02)
    bot.Move.XY(17290.40, 10190.77)  # Pont start
    bot.Move.XY(13950.53, 7026.81)
    bot.Wait.ForTime(9000)  # Regroupement
    bot.Move.XY(13235.83, 6349.28)  # Pont fin
    
    bot.Move.XY(10027.94, 2944.84)  # XY37
    bot.Wait.ForTime(9000)  # Regroupement
    
    bot.Move.XY(4266.01, 5921.17)  # XY38
    bot.Wait.ForTime(9000)  # Regroupement
    
    bot.Move.XY(2028.40, 5763.65)  # XY39
    bot.Wait.ForTime(9000)  # Regroupement
    
    bot.Move.XY(-987.32, 8226.98)  # XY40
    
    bot.Move.XY(-3537.40, 6402.52)  # XY41
    bot.Move.XY(-4407.11, 8117.99)  # XY42
    bot.Move.XY(-2982.06, 9292.26)  # XY43
    
    # TROISIEME COFFRE
    bot.Move.XY(-3795.37, 9128.38)
    bot.Move.XY(-3800, 9200)  # Point plus proche du coffre
    bot.States.AddCustomState(lambda: DetectChestAndOpen(bot, max_distance=1000), "Ouvrir Troisieme Coffre")
    
    bot.Move.XYAndInteractNPC(-4763.24, 9548.95)
    bot.Multibox.SendDialogToTarget(0x80ED07)  # Turn in quest
    
    bot.Wait.UntilOutOfCombat()
    bot.Multibox.ResignParty()
    bot.Wait.ForTime(1000)
    bot.Wait.UntilOnOutpost()
    
    bot.States.JumpToStepName(f"[H]{BOT_NAME}_loop_3")


# ==================== MAIN ====================

bot.SetMainRoutine(bot_routine)

def main():
    bot.Update()
    texture = get_texture_for_model(model_id=MODEL_ID_TO_FARM)
    bot.UI.draw_window(icon_path=texture)

if __name__ == "__main__":
    main()
