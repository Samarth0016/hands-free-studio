import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS prompts (agent_id TEXT, version INTEGER, prompt TEXT, created_at TEXT, PRIMARY KEY (agent_id, version));
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, date TEXT, status TEXT, attempt INTEGER DEFAULT 0, next_attempt_at TEXT,
  error TEXT DEFAULT '', state TEXT DEFAULT '{}', started_at TEXT, finished_at TEXT, kind TEXT DEFAULT 'daily');
CREATE TABLE IF NOT EXISTS videos (
  part_key TEXT PRIMARY KEY, run_id INTEGER, spec TEXT, status TEXT, result TEXT DEFAULT '{}',
  youtube_id TEXT DEFAULT '', youtube_tried INTEGER DEFAULT 0, instagram_id TEXT DEFAULT '',
  instagram_url TEXT DEFAULT '', instagram_container_id TEXT DEFAULT '', views INTEGER DEFAULT 0,
  likes INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, created_at TEXT, watched REAL, shares INTEGER,
  followers INTEGER, checked_at TEXT, thumbnail TEXT DEFAULT '', youtube_publish_at TEXT DEFAULT '', content_sha256 TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT, agent TEXT, level TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS things (id TEXT PRIMARY KEY, spec TEXT, used_at TEXT);
CREATE TABLE IF NOT EXISTS model_usage (
  day TEXT, mode TEXT, model TEXT, responses INTEGER NOT NULL, limited INTEGER NOT NULL, last_response TEXT NOT NULL,
  PRIMARY KEY (day, mode, model));
"""

# Videos used to be filed in Google Drive and a Google Sheet too.
OLD_VIDEO_COLUMNS = ("drive_id", "drive_url", "in_sheet")
NEW_VIDEO_COLUMNS = {
    "watched": "REAL", "shares": "INTEGER", "followers": "INTEGER", "checked_at": "TEXT", "thumbnail": "TEXT DEFAULT ''",
    "instagram_id": "TEXT DEFAULT ''", "instagram_url": "TEXT DEFAULT ''", "instagram_container_id": "TEXT DEFAULT ''",
    "youtube_publish_at": "TEXT DEFAULT ''", "content_sha256": "TEXT DEFAULT ''",
}

# The first version allowed one run a day. The button adds more, so only the daily run stays unique.
MANY_RUNS_A_DAY = """
BEGIN;
ALTER TABLE runs RENAME TO runs_old;
CREATE TABLE runs (
  id INTEGER PRIMARY KEY, date TEXT, status TEXT, attempt INTEGER DEFAULT 0, next_attempt_at TEXT,
  error TEXT DEFAULT '', state TEXT DEFAULT '{}', started_at TEXT, finished_at TEXT, kind TEXT DEFAULT 'daily');
INSERT INTO runs (id, date, status, attempt, next_attempt_at, error, state, started_at, finished_at)
  SELECT id, date, status, attempt, next_attempt_at, error, state, started_at, finished_at FROM runs_old;
DROP TABLE runs_old;
COMMIT;
"""

# The studio used to make stories in two parts. Their prompts are kept under another name, and a story that was being made starts again as a reel.
STORIES_TO_REELS = """
BEGIN;
UPDATE prompts SET agent_id = 'story ' || agent_id;
UPDATE videos SET status = 'Not finished' WHERE status IN ('Rendering', 'Rendered') AND youtube_id = '';
UPDATE runs SET state = '{}', attempt = 0, status = 'retrying', next_attempt_at = NULL WHERE status IN ('running', 'retrying', 'waiting');
PRAGMA user_version = 1;
COMMIT;
"""


# Keep rendered files and save the output of previously scheduled runs locally.
REMOVE_SCHEDULED_POSTS = """
BEGIN;
UPDATE runs
SET state = json_set(json_remove(state, '$.schedule', '$.schedule_missed'), '$.keep_local', json('true'))
WHERE json_type(state, '$.schedule') = 'object';
UPDATE videos SET status = 'Rendered' WHERE status = 'Scheduled';
PRAGMA user_version = 2;
COMMIT;
"""


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class DB:
    """One SQLite connection behind a lock. Workers write to it from threads."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._con = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.executescript(SCHEMA)
        self._upgrade()
        self.run("CREATE UNIQUE INDEX IF NOT EXISTS one_daily_run ON runs (date) WHERE kind = 'daily'")

    def _upgrade(self) -> None:
        def columns(table: str) -> set[str]:
            return {c["name"] for c in self.all(f"PRAGMA table_info({table})")}

        if "kind" not in columns("runs"):
            self._con.executescript(MANY_RUNS_A_DAY)
        videos = columns("videos")
        for name in videos.intersection(OLD_VIDEO_COLUMNS):
            self.run(f"ALTER TABLE videos DROP COLUMN {name}")
        for name in NEW_VIDEO_COLUMNS.keys() - videos:
            self.run(f"ALTER TABLE videos ADD COLUMN {name} {NEW_VIDEO_COLUMNS[name]}")
        version = self.one("PRAGMA user_version")["user_version"]
        if version < 1:
            self._con.executescript(STORIES_TO_REELS)
        if version < 2:
            self._con.executescript(REMOVE_SCHEDULED_POSTS)

    def all(self, sql: str, *args: Any) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._con.execute(sql, args).fetchall()]

    def one(self, sql: str, *args: Any) -> dict | None:
        rows = self.all(sql, *args)
        return rows[0] if rows else None

    def run(self, sql: str, *args: Any) -> None:
        with self._lock:
            self._con.execute(sql, args)

    def update(self, table: str, key: str, key_value: Any, **fields: Any) -> None:
        cols = ", ".join(f"{c} = ?" for c in fields)
        self.run(f"UPDATE {table} SET {cols} WHERE {key} = ?", *fields.values(), key_value)

    # --- small JSON values ---
    def get(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM kv WHERE key = ?", key)
        return json.loads(row["value"]) if row else default

    def set(self, key: str, value: Any) -> None:
        self.run("INSERT INTO kv VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 key, json.dumps(value, ensure_ascii=False))

    # --- what the page shows ---
    def event(self, agent: str, message: str, level: str = "info") -> None:
        self.run("INSERT INTO events (ts, agent, level, message) VALUES (?, ?, ?, ?)", now_iso(), agent, level, message[:500])
        self.run("DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - 2000")

    def crew(self, agent: str, status: str, detail: str = "") -> None:
        with self._lock:
            crew = self.get("crew", {})
            old = crew.get(agent, {})
            starting = status == "working" and old.get("status") != "working"
            crew[agent] = {
                "status": status,
                "detail": detail[:200],
                "started_at": now_iso() if starting else old.get("started_at"),
                "finished_at": now_iso() if status in ("done", "failed") else None,
            }
            self.set("crew", crew)
