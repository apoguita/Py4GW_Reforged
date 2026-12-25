"""Path helpers for BT-native modular recipe tooling."""

from __future__ import annotations

from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[5]


def project_root() -> str:
    try:
        import PySystem

        root = str(PySystem.Console.get_projects_path() or "").strip()
        if root:
            return str(Path(root).resolve())
    except (ImportError, AttributeError, OSError, TypeError, ValueError):
        # Offline tools do not have the embedded PySystem module. Resolve from
        # this package instead of the process working directory, which is not
        # stable in an injected client.
        pass
    return str(_REPOSITORY_ROOT)


def modular_data_root() -> str:
    return str(Path(project_root()) / "apps" / "py4gw" / "engine" / "bot_building" / "modular" / "recipes")


def campaigns_root() -> str:
    """The folder of the campaigns, which hold the recipes of the Missions bot.

    ``missions/<campaign>/<name>.json`` means the file ``<campaign>/missions/<number>_<name>/recipe.json`` in here.
    """
    return str(Path(project_root()) / "apps" / "py4gw" / "widgets" / "campaigns")


def recipe_file(relative_path: str | Path) -> Path:
    path = Path(relative_path)
    saved = Path(modular_data_root()) / path
    if path.parts[:1] == ("missions",) and len(path.parts) == 3 and not saved.is_file():
        folder = Path(campaigns_root(), path.parts[1], "missions")
        return next(folder.glob(f"[0-9][0-9]_{path.stem}/recipe.json"), folder / path.stem / "recipe.json")
    return saved


def recipe_files() -> dict[str, Path]:
    """Every recipe by the relative path ``recipe_file`` takes."""
    data = Path(modular_data_root())
    recipes = Path(campaigns_root()).glob("*/missions/*/recipe.json")
    found = {f"missions/{path.parents[2].name}/{path.parent.name[3:]}.json": path for path in recipes}
    found.update({path.relative_to(data).as_posix(): path for path in data.rglob("*.json")})
    return found


def modular_settings_root() -> str:
    return str(Path(project_root()) / "Settings" / "ModularBot")


def modular_logs_root() -> str:
    return str(Path(project_root()) / "Logs" / "modular_bot")
