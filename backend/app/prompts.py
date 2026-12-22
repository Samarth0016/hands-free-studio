from .crew import AGENTS
from .db import DB, now_iso

MAX_CHARS = 20_000


def current(db: DB, agent_id: str) -> tuple[int, str]:
    """Version 0 is the default that ships with the app."""
    row = db.one("SELECT version, prompt FROM prompts WHERE agent_id = ? ORDER BY version DESC LIMIT 1", agent_id)
    return (row["version"], row["prompt"]) if row else (0, AGENTS[agent_id][2])


def snapshot(db: DB) -> dict[str, dict]:
    """Frozen at the start of a run, so an edit made halfway through never mixes two versions."""
    out = {}
    for agent_id in AGENTS:
        version, prompt = current(db, agent_id)
        out[agent_id] = {"version": version, "prompt": prompt}
    return out


def save(db: DB, agent_id: str, prompt: str) -> dict:
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("The prompt can't be empty. Use reset to go back to the default.")
    if len(prompt) > MAX_CHARS:
        raise ValueError(f"The prompt is too long. Keep it under {MAX_CHARS:,} characters.")
    version, existing = current(db, agent_id)
    if prompt != existing.strip():
        db.run("INSERT INTO prompts VALUES (?, ?, ?, ?)", agent_id, version + 1, prompt, now_iso())
    return item(db, agent_id)


def reset(db: DB, agent_id: str) -> dict:
    return save(db, agent_id, AGENTS[agent_id][2])


def item(db: DB, agent_id: str) -> dict:
    name, role, default = AGENTS[agent_id]
    history = db.all("SELECT version, prompt, created_at FROM prompts WHERE agent_id = ? ORDER BY version DESC LIMIT 30", agent_id)
    version, prompt = current(db, agent_id)
    return {
        "agent_id": agent_id, "name": name, "role": role, "prompt": prompt, "default_prompt": default,
        "is_default": prompt.strip() == default.strip(), "version": version,
        "updated_at": history[0]["created_at"] if history else None, "history": history,
    }
