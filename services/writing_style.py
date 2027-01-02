"""The mail writing style of one person. It can hold their name and sign-off,
so it is kept per person, never shared."""

from typing import Optional

_KEY = "email_writing_style"


def _is_admin(owner: str) -> bool:
    from core.auth import AuthManager

    return AuthManager().is_admin(owner)


def get(owner: Optional[str]) -> str:
    from routes.prefs_routes import _load_for_user
    from src.settings import load_settings

    if owner:
        prefs = _load_for_user(owner)
        if _KEY in prefs:
            return str(prefs[_KEY] or "")
        # Older versions kept one style for everybody, set up by the admin.
        if not _is_admin(owner):
            return ""
    return str(load_settings().get(_KEY, "") or "")


def put(owner: Optional[str], style: str) -> None:
    if owner:
        from routes.prefs_routes import _load_for_user, _save_for_user

        prefs = _load_for_user(owner)
        prefs[_KEY] = style
        _save_for_user(owner, prefs)
        return
    from src.settings import load_settings, save_settings

    settings = load_settings()
    settings[_KEY] = style
    save_settings(settings)
