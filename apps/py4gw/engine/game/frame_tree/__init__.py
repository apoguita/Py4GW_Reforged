"""FrameTree - the single handler for Guild Wars native UI frames.

    from py4gw.engine.game.frame_tree import Frame, FrameId

    f = Frame(FrameId.SalvageWindow.Options.Option1)
    if f.exists:
        f.click()

Modules:
  frame          the Frame handle and the tree snapshot
  frame_ids      generated key constants (Pylance-checkable)
  frame_registry nested registry: anchor name + relative child codes
  frame_names    hash <-> engine frame name
  frame_aliases  legacy label-keyed paths, kept as the registry's source data

See docs/ui/frame-tree/frame-tree-design.md.
"""

from .frame import RELATION_FIRST_CHILD
from .frame import RELATION_LAST_CHILD
from .frame import RELATION_NEXT_SIBLING
from .frame import RELATION_PREV_SIBLING
from .frame import Frame
from .frame import FrameError
from .frame import FrameKeyError
from .frame import FrameNotFound
from .frame import FrameState
from .frame import FrameTree
from .frame import alias_by_path
from .frame import key_by_path
from .frame import resolve_key
from .frame_ids import FrameId
from .frame_names import FRAME_NAMES
from .frame_names import FRAME_NAMES_CONFIRMED
from .frame_names import FRAME_NAMES_HARVESTED
from .frame_names import FRAME_NAMES_OBSERVED
from .frame_names import FRAME_NAMES_RECONSTRUCTED
from .frame_names import NAME_TO_HASH
from .frame_registry import DYNAMIC_KEYS
from .frame_registry import REGISTRY
from .frame_window_keys import WINDOW_FRAME_KEYS

__all__ = [
    "Frame",
    "FrameId",
    "FrameTree",
    "FrameError",
    "FrameKeyError",
    "FrameNotFound",
    "FrameState",
    "RELATION_FIRST_CHILD",
    "RELATION_LAST_CHILD",
    "RELATION_NEXT_SIBLING",
    "RELATION_PREV_SIBLING",
    "resolve_key",
    "alias_by_path",
    "key_by_path",
    "REGISTRY",
    "DYNAMIC_KEYS",
    "WINDOW_FRAME_KEYS",
    "FRAME_NAMES",
    "FRAME_NAMES_CONFIRMED",
    "FRAME_NAMES_OBSERVED",
    "FRAME_NAMES_HARVESTED",
    "FRAME_NAMES_RECONSTRUCTED",
    "NAME_TO_HASH",
]
