"""What other accounts reported about their inventory.

The Messaging widget stores each reply here; bots ask for a report over shared memory and read the answer.
"""

from py4gw.engine.systems.global_cache import GLOBAL_CACHE


# Reply cache lives on GLOBAL_CACHE (singleton). A plain module-level dict
# would split when a module is loaded twice.
def inventory_cache() -> dict:
    cache = getattr(GLOBAL_CACHE, "_inventory_count_cache", None)
    if cache is None:
        cache = {}
        GLOBAL_CACHE._inventory_count_cache = cache
    return cache


def get_inventory_count(sender_email: str, model_id_min: int, model_id_max: int) -> int:
    return inventory_cache().get(
        (sender_email, int(model_id_min), int(model_id_max)), -1
    )


def reset_inventory_count(sender_email: str, model_id_min: int, model_id_max: int) -> None:
    inventory_cache().pop(
        (sender_email, int(model_id_min), int(model_id_max)), None
    )


def inventory_state_cache() -> dict:
    cache = getattr(GLOBAL_CACHE, "_inventory_state_query_cache", None)
    if cache is None:
        cache = {}
        GLOBAL_CACHE._inventory_state_query_cache = cache
    return cache


def get_inventory_state(sender_email: str, request_id: str):
    """Return (occupied, capacity, id_kits, salvage_kits) for a completed query."""
    return inventory_state_cache().get(
        (str(sender_email or "").strip(), str(request_id or "").strip())
    )


def reset_inventory_state(sender_email: str, request_id: str) -> None:
    inventory_state_cache().pop(
        (str(sender_email or "").strip(), str(request_id or "").strip()),
        None,
    )
