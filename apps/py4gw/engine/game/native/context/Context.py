from typing import Any
from typing import Generic
from typing import Optional
from typing import Type
from typing import TypeVar

# native context structs + facades
from py4gw.engine.game.native.context.AccAgentContext import AccAgentContext
from py4gw.engine.game.native.context.AccAgentContext import AccAgentContextStruct
from py4gw.engine.game.native.context.AgentContext import AgentArray
from py4gw.engine.game.native.context.AgentContext import AgentArrayStruct
from py4gw.engine.game.native.context.AvailableCharacterContext import AvailableCharacterArray
from py4gw.engine.game.native.context.AvailableCharacterContext import AvailableCharacterArrayStruct
from py4gw.engine.game.native.context.CharContext import CharContext
from py4gw.engine.game.native.context.CharContext import CharContextStruct
from py4gw.engine.game.native.context.CinematicContext import Cinematic
from py4gw.engine.game.native.context.CinematicContext import CinematicStruct
from py4gw.engine.game.native.context.GameplayContext import GameplayContext
from py4gw.engine.game.native.context.GameplayContext import GameplayContextStruct
from py4gw.engine.game.native.context.GuildContext import GuildContext
from py4gw.engine.game.native.context.GuildContext import GuildContextStruct
from py4gw.engine.game.native.context.InstanceInfoContext import AreaInfoStruct
from py4gw.engine.game.native.context.InstanceInfoContext import InstanceInfo
from py4gw.engine.game.native.context.InstanceInfoContext import InstanceInfoStruct
from py4gw.engine.game.native.context.MapContext import MapContext
from py4gw.engine.game.native.context.MapContext import MapContextStruct
from py4gw.engine.game.native.context.MissionMapContext import MissionMapContext
from py4gw.engine.game.native.context.MissionMapContext import MissionMapContextStruct
from py4gw.engine.game.native.context.PartyContext import PartyContext
from py4gw.engine.game.native.context.PartyContext import PartyContextStruct
from py4gw.engine.game.native.context.PreGameContext import PreGameContext
from py4gw.engine.game.native.context.PreGameContext import PreGameContextStruct
from py4gw.engine.game.native.context.ServerRegionContext import ServerRegion
from py4gw.engine.game.native.context.ServerRegionContext import ServerRegionStruct
from py4gw.engine.game.native.context.WorldContext import WorldContext
from py4gw.engine.game.native.context.WorldContext import WorldContextStruct
from py4gw.engine.game.native.context.WorldMapContext import WorldMapContext
from py4gw.engine.game.native.context.WorldMapContext import WorldMapContextStruct

# the struct type
TStruct = TypeVar("TStruct")

class _GWContextBase(Generic[TStruct]):
    """
    Base class for context facades.
    Subclasses must set:
      _struct_type: the ctypes.Structure
      _facade:      facade class w/ get_ptr() and get_context()
    """
    _struct_type: Type[TStruct]
    _facade: Any   # facade like InstanceInfo, MapContext, CharContext...

    @classmethod
    def GetPtr(cls) -> int:
        return cls._facade.get_ptr()

    @classmethod
    def GetContext(cls) -> Optional[TStruct]:
        return cls._facade.get_context()

    @classmethod
    def IsValid(cls) -> bool:
        return cls.GetContext() is not None



class GWContext:
    class AccAgent(_GWContextBase[AccAgentContextStruct]):
        _struct_type = AccAgentContextStruct
        _facade = AccAgentContext
        
    class AgentArray(_GWContextBase[AgentArrayStruct]):
        _struct_type = AgentArrayStruct
        _facade = AgentArray
        
    class AvailableCharacterArray(_GWContextBase[AvailableCharacterArrayStruct]):
        _struct_type = AvailableCharacterArrayStruct
        _facade = AvailableCharacterArray
        
    class Char(_GWContextBase[CharContextStruct]):
        _struct_type = CharContextStruct
        _facade = CharContext
        
    class Cinematic(_GWContextBase[CinematicStruct]):
        _struct_type = CinematicStruct
        _facade = Cinematic

    class Gameplay(_GWContextBase[GameplayContextStruct]):
        _struct_type = GameplayContextStruct
        _facade = GameplayContext
        
    class Guild(_GWContextBase[GuildContextStruct]):
        _struct_type = GuildContextStruct
        _facade = GuildContext

    class InstanceInfo(_GWContextBase[InstanceInfoStruct]):
        _struct_type = InstanceInfoStruct
        _facade = InstanceInfo
        
        def GetMapInfo(self) -> Optional[AreaInfoStruct]:
            instance_info = self.GetContext()
            if not instance_info:
                return None
            return instance_info.current_map_info

    class Map(_GWContextBase[MapContextStruct]):
        _struct_type = MapContextStruct
        _facade = MapContext

    class MissionMap(_GWContextBase[MissionMapContextStruct]):
        _struct_type = MissionMapContextStruct
        _facade = MissionMapContext

    class Party(_GWContextBase[PartyContextStruct]):
        _struct_type = PartyContextStruct
        _facade = PartyContext

    class PreGame(_GWContextBase[PreGameContextStruct]):
        _struct_type = PreGameContextStruct
        _facade = PreGameContext
        
    class ServerRegion(_GWContextBase[ServerRegionStruct]):
        _struct_type = ServerRegionStruct
        _facade = ServerRegion

    class World(_GWContextBase[WorldContextStruct]):
        _struct_type = WorldContextStruct
        _facade = WorldContext

    class WorldMap(_GWContextBase[WorldMapContextStruct]):
        _struct_type = WorldMapContextStruct
        _facade = WorldMapContext
