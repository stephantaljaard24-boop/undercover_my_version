"""The platform's settings, which a senior handler can change."""

from fastapi import APIRouter
from sqlalchemy import Connection

from backend import allowed_models, rules
from backend.platform_settings import Settings
from backend.routes.dependencies import Db, SignedIn, SignInRequired
from backend.settings_models import SettingsView
from backend.store import settings

router = APIRouter()


def view(conn: Connection) -> SettingsView:
    history = settings.history(conn)
    return SettingsView(
        settings=history[0].settings,
        history=history,
        models=allowed_models.allowed(),
    )


@router.get("/settings", operation_id="get_settings", dependencies=[SignInRequired])
def get_settings(conn: Db) -> SettingsView:
    """Get the settings, their changes and the models the claim agent may use."""
    return view(conn)


@router.put("/settings", operation_id="change_settings")
def change_settings(values: Settings, handler: SignedIn, conn: Db) -> SettingsView:
    """Change the settings, as a handler who can sign off over the limit."""
    rules.require_senior(handler, "change the settings")
    settings.add(conn, values, handler.name)
    return view(conn)
