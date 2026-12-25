from ctypes import POINTER
from ctypes import Structure
from ctypes import c_int32
from ctypes import cast


#region_id_addr
class ServerRegionStruct(Structure):
    _pack_ = 1
    _fields_ = [
        ("region_id", c_int32),      # +0x0000
    ]
    
#ServerRegion_GetPtr = NativeSymbol(
#    name="ServerRegion_GetPtr",
#    pattern=b"\x6a\x54\x8d\x46\x24\x89\x08",
#    mask="xxxxxxx",
#    offset=-0x4,  
#    section=ScannerSection.TEXT
#)

#region facade
class ServerRegion:
    _ptr: int = 0
    _cached_ctx: ServerRegionStruct | None = None
    _callback_name = "ServerRegion.UpdatePtr"

    @staticmethod
    def get_ptr() -> int:
        return ServerRegion._ptr    
    @staticmethod
    def _update_ptr():
        from ..ShMem.SysShaMem import SystemShaMemMgr
        if (SSM := SystemShaMemMgr.get_pointers_struct()) is None: return
        ptr = SSM.ServerRegionContext
        #ptr = ServerRegion_GetPtr.read_ptr()
        ServerRegion._ptr = ptr
        if not ptr:
            ServerRegion._cached_ctx = None
            return
        
        ServerRegion._cached_ctx = cast(
            ptr,
            POINTER(ServerRegionStruct)
        ).contents

    @staticmethod
    def enable():
        import PyCallback
        PyCallback.PyCallback.Register(
            ServerRegion._callback_name,
            PyCallback.Phase.PreUpdate,
            ServerRegion._update_ptr,
            priority = 0,
            context=PyCallback.Context.Draw
        )

    @staticmethod
    def disable():
        import PyCallback
        PyCallback.PyCallback.RemoveByName(ServerRegion._callback_name)
        ServerRegion._ptr = 0
        ServerRegion._cached_ctx = None

    @staticmethod
    def get_context() -> ServerRegionStruct | None:
        return ServerRegion._cached_ctx
        
        
        
ServerRegion.enable()
