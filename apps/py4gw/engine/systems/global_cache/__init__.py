"""`GLOBAL_CACHE`: cached game data, and shared memory for talking to the other accounts (`ShMem`)."""

from .GlobalCache import GlobalCache

# Optional: ready-to-use singleton
GLOBAL_CACHE = GlobalCache()

__all__ = ["GLOBAL_CACHE"]
