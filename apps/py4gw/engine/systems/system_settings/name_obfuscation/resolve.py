"""Resolve (possibly obfuscated) display names back to their real value.

Name obfuscation rewrites INCOMING names to aliases, so anything the user sees can be a fake. But
some game actions are sent BY NAME and the server needs the REAL name — e.g. party invite
(``/invite <name>``). Call :func:`require_real_name` on such a name right before sending it.

The reverse resolver stays dependency-free; the account display formatter lazily accesses the global
controller. ``PyNameObfuscator`` is imported lazily, so this is import-safe offline.
"""


def require_real_name(name: str) -> str:
    """Return the real name for a display name, or the input unchanged.

    Uses the obfuscator's own reverse mapping (observed cache, then alias reverse). Safe in every
    case: obfuscation off / name not aliased / obfuscator unavailable (offline) all return the input.
    """
    try:
        import PyNameObfuscator

        resolved = PyNameObfuscator.require_real_name(str(name))
        return resolved if resolved else str(name)
    except Exception:
        return str(name)


def display_account_name(character_name: str | None, fallback: str = "Unknown account") -> str:
    """Format an account label without changing its real identity or storage key.

    Use the live global controller, including after a System Settings reload.
    Never expose a fallback (which may be an email) while masking is enabled.
    """
    from .controller import get_controller

    controller = get_controller()
    name = character_name or ""
    if not controller.enabled:
        return name or fallback
    if not name:
        return "Anonymous"

    alias = controller.alias_for(name)
    if alias:
        return alias
    # Native/shared-memory names may already be obfuscated.
    resolved = require_real_name(name)
    alias = controller.alias_for(resolved)
    if alias:
        return alias
    if name in controller.aliases.values():
        return name
    return "Anonymous"
