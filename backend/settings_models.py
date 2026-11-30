"""The shapes of the settings as the API gives them."""

from datetime import datetime

from pydantic import BaseModel

from backend.allowed_models import AllowedModel
from backend.platform_settings import Settings


class SettingsChange(BaseModel):
    """The settings as one change left them, with who made it and when. The
    starting settings were set by nobody."""

    settings: Settings
    changed_by: str | None
    changed_at: datetime


class SettingsView(BaseModel):
    settings: Settings
    # Every change, newest first.
    history: list[SettingsChange]
    models: list[AllowedModel]
