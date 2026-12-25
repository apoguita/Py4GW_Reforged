from ctypes import Structure
from ctypes import c_int
from ctypes import c_uint


class MapStruct(Structure):
    _pack_ = 1
    _fields_ = [
        ("MapID", c_uint),
        ("Region", c_int),
        ("District", c_uint),
        ("Language", c_int),
    ]
    
    MapID: int
    Region: int
    District: int
    Language: int

    def reset(self) -> None:
        """Reset all fields to zero."""
        self.MapID = 0
        self.Region = 0
        self.District = 0
        self.Language = 0
        
    def from_context(self) -> None:
        from py4gw.engine.game.Map import Map
        self.MapID = Map.GetMapID()
        self.Region = Map.GetRegion()[0]
        self.District = Map.GetDistrict()
        self.Language = Map.GetLanguage()[0]

