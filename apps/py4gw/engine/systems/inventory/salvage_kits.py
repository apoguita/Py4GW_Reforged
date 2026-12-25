"""Which salvage kits belong to which tier."""

from collections.abc import Callable

from py4gw.engine.game_data.model_enums import ModelID


def kit_matches_tier(
    item_id: int,
    model_id: int,
    tier_model_ids: tuple[ModelID, ...],
    tier_checks: tuple[Callable[[int], bool], ...] = (),
) -> bool:
    """Whether a kit belongs to a salvage tier by known model ID or by a native capability check.

    The native checks (e.g. ``Item.Usage.IsExpertSalvageKit``) keep newer kits such as the
    Infinite Superior Salvage Kit working without a per-model whitelist entry; the model IDs
    preserve the previous behavior for existing kits.
    """
    if model_id in tier_model_ids:
        return True
    return any(check(item_id) for check in tier_checks)
