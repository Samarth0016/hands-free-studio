"""Local model observations. Google keeps the authoritative quota and credit balances."""
import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from .db import DB

log = logging.getLogger(__name__)
PACIFIC = ZoneInfo("America/Los_Angeles")
Record = Callable[[str, bool], None]


def record(db: DB, mode: str, model: str, limited: bool = False) -> None:
    now = datetime.now(PACIFIC)
    try:
        db.run(
            "INSERT INTO model_usage (day, mode, model, responses, limited, last_response) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(day, mode, model) DO UPDATE SET responses = responses + excluded.responses, limited = limited + excluded.limited, "
            "last_response = MAX(last_response, excluded.last_response)",
            now.date().isoformat(), mode, model.removeprefix("models/"), int(not limited), int(limited),
            "" if limited else now.astimezone(UTC).isoformat(),
        )
    except sqlite3.Error:
        log.warning("Could not record model usage", exc_info=True)


def snapshot(db: DB, now: datetime) -> dict:
    day = now.astimezone(PACIFIC).date()
    recent = db.all(
        "SELECT mode, model FROM model_usage WHERE last_response != '' "
        "AND (mode, last_response) IN (SELECT mode, MAX(last_response) FROM model_usage GROUP BY mode)",
    )
    return {
        "latest": {row["mode"]: row["model"] for row in recent},
        "models": db.all(
            "SELECT mode, model, responses, limited FROM model_usage WHERE day = ? ORDER BY mode, responses DESC, model",
            day.isoformat(),
        ),
    }
