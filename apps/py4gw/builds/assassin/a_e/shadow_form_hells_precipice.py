import math

from py4gw.builds._shared.build_danger_helper import BuildDangerHelper
from py4gw.builds._shared.shadow_form import keep_shroud_of_distress
from py4gw.builds._shared.shadow_form import target_enemy_behind
from py4gw.builds._shared.shadow_form import wait_until_ready
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.ui.DXOverlay import DXOverlay
from py4gw.engine.basics.ui.Overlay import Overlay
from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Profession
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

dx = DXOverlay()
ShowDXoverlay = False

#region SFAssassinBarbarous
class SF_Assassin_Hells_Precipice(BuildMgr):
    def __init__(self, build_danger_helper: BuildDangerHelper | None = None, match_only: bool = False):
        super().__init__(
            name="SF Hells Precipice Assassin Runner",
            required_primary=Profession.Assassin,
            required_secondary=Profession.Elementalist,
            template_code="OwZSg4PTSfHQ6MTQ3lIQrg4O",
            is_combat_automator_compatible=False,
            required_skills=[
                GLOBAL_CACHE.Skill.GetID("Glyph_of_Swiftness"),
                GLOBAL_CACHE.Skill.GetID("Shroud_of_Distress"),
                GLOBAL_CACHE.Skill.GetID("Shadow_Form"),
                GLOBAL_CACHE.Skill.GetID("Dash"),
                GLOBAL_CACHE.Skill.GetID("Dwarven_Stability"),
                GLOBAL_CACHE.Skill.GetID("Heart_of_Shadow"),
                GLOBAL_CACHE.Skill.GetID("Shadow_Sanctuary_kurzick"),
                GLOBAL_CACHE.Skill.GetID("Deaths_Charge"),
            ],
        )
        if match_only:
            return
        
        # Skill IDs
        self.glyph_of_swiftness = GLOBAL_CACHE.Skill.GetID("Glyph_of_Swiftness")
        self.shroud_of_distress = GLOBAL_CACHE.Skill.GetID("Shroud_of_Distress")
        self.shadow_form = GLOBAL_CACHE.Skill.GetID("Shadow_Form")
        self.dash = GLOBAL_CACHE.Skill.GetID("Dash")
        self.dwarven_stability = GLOBAL_CACHE.Skill.GetID("Dwarven_Stability")
        self.heart_of_shadow = GLOBAL_CACHE.Skill.GetID("Heart_of_Shadow")
        self.shadow_sanctuary = GLOBAL_CACHE.Skill.GetID("Shadow_Sanctuary_kurzick")
        self.deaths_charge = GLOBAL_CACHE.Skill.GetID("Deaths_Charge")

        # Internal dash cooldown
        self.timer = ThrottledTimer(12000)
        self.timer.Start()
        
        # States
        self.is_looting = False
        self.routine_finished = False

        self.build_danger_helper = build_danger_helper if build_danger_helper is not None else BuildDangerHelper()

    def SetRoutineFinished(self, routine_finished: bool):
        self.routine_finished = routine_finished

    def SetLootingSignal(self, is_looting: bool):
        self.is_looting = is_looting


    # Shroud of Distress watcher
    def ShroudOfDistressWatcher(self):
        yield from keep_shroud_of_distress(self)


    # Taken from YAVB HoS logic, casts an optimal Heart of Shadow target
    def CastHeartOfShadow(self):
        yield from target_enemy_behind()
        

        yield from self.CastSkillID(self.heart_of_shadow, log=False, aftercast_delay=350)
    

    def ShadowFormWatcher(self):
        # Initial vars
        player_agent_id = Player.GetAgentID()
        has_shadow_form = Routines.Checks.Effects.HasBuff(player_agent_id, self.shadow_form)
        is_sf_about_to_expire = has_shadow_form and GLOBAL_CACHE.Effects.GetEffectTimeRemaining(player_agent_id, self.shadow_form) <= 4000
        is_sf_ready = Routines.Checks.Skills.IsSkillIDReady(self.shadow_form)

        # Cast Shadow Form if not active or about to expire
        if (not has_shadow_form or is_sf_about_to_expire) and is_sf_ready:
            yield from self.CastSkillID(self.glyph_of_swiftness, log=False, aftercast_delay=200)
            yield from self.CastSkillID(self.shadow_form, log=False, aftercast_delay=1250)

    def StanceWatcher(self):
        # Initial vars
        player_agent_id = Player.GetAgentID()
        is_sf_about_to_expire = Routines.Checks.Effects.HasBuff(player_agent_id, self.shadow_form) and GLOBAL_CACHE.Effects.GetEffectTimeRemaining(player_agent_id, self.shadow_form) <= 4000
        has_stability = Routines.Checks.Effects.HasBuff(player_agent_id, self.dwarven_stability)
        has_stance = Routines.Checks.Effects.HasBuff(player_agent_id, self.dash)

        # Dont handle stance if shadow form is about to expire -- SF has priority
        if is_sf_about_to_expire:
            yield

        # With high enough dwarven skill, this will only run at the start of the run
        if not has_stability and not has_stance:
            yield from self.CastSkillID(self.dwarven_stability, log=False, aftercast_delay=1250)
            yield from self.CastSkillID(self.dash, log=False, aftercast_delay=200)

        # Continuation vars
        remaining_stability_duration = GLOBAL_CACHE.Effects.GetEffectTimeRemaining(player_agent_id, self.dwarven_stability)
        remaining_stance_duration = GLOBAL_CACHE.Effects.GetEffectTimeRemaining(player_agent_id, self.dash)

        # Refresh dwarven stability if it's about to expire
        if (not has_stability or remaining_stability_duration <= 2000) and Routines.Checks.Skills.IsSkillIDReady(self.dwarven_stability): 
            yield from self.CastSkillID(self.dwarven_stability, log=False, aftercast_delay=200)

        # Refresh stance if it's about to expire
        if (not has_stance or remaining_stance_duration <= 2000) and self.timer.IsExpired():
            self.timer.Reset()
            yield from self.CastSkillID(self.dash, log=False, aftercast_delay=200)


    # def IAUWatcher(self):
    #     player_agent_id = Player.GetAgentID()
    #     (px, py) = Player.GetXY()

    #     if Agent.IsCrippled(player_agent_id) or self.build_danger_helper.check_cripple_kd(px, py):
    #         has_iau = Routines.Checks.Effects.HasBuff(player_agent_id, self.i_am_unstoppable)
    #         is_iau_ready = Routines.Checks.Skills.IsSkillIDReady(self.i_am_unstoppable)

    #         if is_iau_ready and not has_iau:
    #             yield from Routines.Yield.Skills.CastSkillID(self.i_am_unstoppable, aftercast_delay=200)


    def DefensiveWatcher(self):
        player_agent_id = Player.GetAgentID()
        is_ss_ready = Routines.Checks.Skills.IsSkillIDReady(self.shadow_sanctuary)
        is_hos_ready = Routines.Checks.Skills.IsSkillIDReady(self.heart_of_shadow)
        is_low_health = Agent.GetHealth(player_agent_id) <= 0.45
        is_emergency_health = Agent.GetHealth(player_agent_id) <= 0.2

        # Some checks to ensure Shadow Sanctuary is used optimally
        if is_ss_ready and is_low_health:
            yield from self.CastSkillID(self.shadow_sanctuary, log=False, aftercast_delay=500)

        if is_emergency_health and is_hos_ready:
            yield from self.CastHeartOfShadow()


    def BlockedEscapeWatcher(self):
        is_stuck = self.build_danger_helper.body_block_detection(seconds=4)
        is_hos_ready = Routines.Checks.Skills.IsSkillIDReady(self.heart_of_shadow)
        is_ds_ready = Routines.Checks.Skills.IsSkillIDReady(self.deaths_charge)

        if is_stuck and is_hos_ready:
            yield from self.CastHeartOfShadow()

        elif is_stuck and is_ds_ready:
            yield from self.DeathsChargeToBestEnemy()

    def ProcessSkillCasting(self):
        while True:
            if not (yield from wait_until_ready(self)):
                continue

            # === Skill Watchers ===

            # Shroud of Distress watcher
            yield from self.ShroudOfDistressWatcher()

            # Shadow Form watcher
            yield from self.ShadowFormWatcher()

            # Stance watcher
            yield from self.StanceWatcher()

            # IAU Watcher === Anti Cripple/KD ===
            # yield from self.IAUWatcher()

            # Shadow Sanctuary watcher
            yield from self.DefensiveWatcher()

            # Blocked Escape watcher
            yield from self.BlockedEscapeWatcher()

            # === IDLE WAIT ===
            yield from Routines.Yield.wait(150)




    # Taken from aC's Build_Manager for Death's Charge targeting 
    def DeathsChargeToBestEnemy(self):
        def angle_between_player_and_enemy(facing_vec, enemy_vec):
            """
            Returns absolute angle (0..180°) between player's facing vector
            and the vector from player -> enemy.
            """
            fx, fy = facing_vec
            ex, ey = enemy_vec
            dot = fx * ex + fy * ey            
            det = fx * ey - fy * ex            
            angle_rad = math.atan2(det, dot)
            angle_deg = abs(math.degrees(angle_rad))

            return angle_deg
        

        SPELLCAST_RANGE = 1248.0
        px, py = Player.GetXY()
        pz = Overlay().FindZ(px, py)
        heading = Agent.GetRotationAngle(Player.GetAgentID())
        facing_vec = (math.cos(heading), math.sin(heading))

        enemy_array = Routines.Agents.GetFilteredEnemyArray(px, py, max_distance=SPELLCAST_RANGE)

        best_15deg = None
        best_15deg_dist = -1
        best_30deg = None
        best_30deg_dist = -1

        for enemy in enemy_array:
            if Agent.IsDead(enemy):
                continue

            ex, ey = Agent.GetXY(enemy)
            enemy_vec = (ex - px, ey - py)
            dist = math.hypot(enemy_vec[0], enemy_vec[1])
            angle = angle_between_player_and_enemy(facing_vec, enemy_vec)

            if angle <= 15.0:
                if dist > best_15deg_dist:
                    best_15deg_dist = dist
                    best_15deg = enemy
            elif angle <= 60.0:
                if dist > best_30deg_dist:
                    best_30deg_dist = dist
                    best_30deg = enemy

        best_target = best_15deg if best_15deg else best_30deg

        if not best_target:
            ConsoleLog(self.build_name, "Deaths Charge Handler ::: No valid target in 15° or 30° cone → skip", PySystem.Console.MessageType.Debug)
            return

        ex, ey = Agent.GetXY(best_target)
        ez = Overlay().FindZ(ex, ey)
        target_dist = math.hypot(ex - px, ey - py)
        ConsoleLog(
            self.build_name,
            f"Chosen enemy at ({ex:.1f}, {ey:.1f}) | Cone: {'15°' if best_target == best_15deg else '30°'} | Distance={target_dist:.1f}",
            PySystem.Console.MessageType.Debug
        )

        if ShowDXoverlay:
            overlay = Overlay()
            overlay.BeginDraw()
            overlay.DrawLine3D(px, py, pz, ex, ey, ez, 0xFFFFFF00, 3.0)  # thick yellow/white line
            overlay.EndDraw()

        yield from Routines.Yield.Agents.ChangeTarget(best_target)
        yield from self.CastSkillID(self.deaths_charge, aftercast_delay=1000)
