
class ServerRegionStruct():
    region_id: int


class ServerRegion:
    @staticmethod
    def get_ptr() -> int:...   
    @staticmethod
    def _update_ptr():...
    @staticmethod
    def enable():...
    @staticmethod
    def disable():...
    @staticmethod
    def get_context() -> ServerRegionStruct | None:...
        