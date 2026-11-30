"""The queries for the settings, kept with every change."""

from datetime import UTC, datetime

from sqlalchemy import Connection, RowMapping, insert, select

from backend.platform_settings import Settings
from backend.schema import settings
from backend.settings_models import SettingsChange
from backend.store.statements import write


def change_of(row: RowMapping) -> SettingsChange:
    return SettingsChange(
        settings=Settings.model_validate_json(row["data"]),
        changed_by=row["changed_by"],
        changed_at=row["changed_at"],
    )


def history(conn: Connection) -> list[SettingsChange]:
    """Every change, newest first."""
    query = select(settings).order_by(settings.c.id.desc())
    return [change_of(row) for row in conn.execute(query).mappings()]


def current(conn: Connection) -> Settings:
    """The settings as they stand."""
    query = select(settings).order_by(settings.c.id.desc()).limit(1)
    return change_of(conn.execute(query).mappings().one()).settings


def add(conn: Connection, values: Settings, changed_by: str) -> None:
    write(
        conn,
        insert(settings).values(
            data=values.model_dump_json(),
            changed_by=changed_by,
            changed_at=datetime.now(UTC).isoformat(),
        ),
    )
