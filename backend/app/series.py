"""The reels come in series: about ten on one theme, then the next theme, for as long as the studio runs. What it has collected stays.

The first themes are set here. After them the scout thinks of a new one each time.
"""
from .config import Settings
from .db import DB, now_iso
from .schemas import Theme

FIRST = [Theme(name=name, theme=theme) for name, theme in (
    ("Train Ke Raaz", "Trains and railways: the track, the wheels, the coaches and their berths, the engine and its wire, signals and points, brakes, stations, bridges and tunnels, "
                      "and everything passengers see, hear and feel on a journey"),
    ("Rasoi Ke Raaz", "The kitchen: the cooker, the stove and the gas cylinder, pans, roti and rice, milk and tea, salt, oil and spices, onions and eggs, the fridge, the microwave, "
                      "the clay pot, and what happens to food when it is cut, heated or kept"),
    ("Sadak Ke Raaz", "The road and what drives on it: tyres, brakes, engines and gears, trucks, buses, autos and bikes, helmets, seat belts and airbags, signals and signs, petrol pumps, "
                      "and the road itself with its curves, layers and markings"),
    ("Ghar Ke Raaz", "The home: switches, plugs and wires, fans, lights, the AC and the cooler, taps, tanks and the flush, locks and doors, the pen, the zip and the mirror, "
                     "and the small things that everybody touches every day"),
)]


def begun(db: DB) -> list[Theme]:
    """All series so far, oldest first. The last one is running."""
    return [Theme(name=s["name"], theme=s["theme"]) for s in db.get("series", [])]


def begin(db: DB, theme: Theme) -> None:
    db.set("series", [*db.get("series", []), {**theme.model_dump(), "began_at": now_iso()}])


def reels(db: DB, name: str) -> list[dict]:
    """The reels of a series, oldest first. One that was given up doesn't count, so the next reel gets its number."""
    return db.all("SELECT json_extract(spec, '$.topic') AS topic, views FROM videos WHERE json_extract(spec, '$.series') = ? AND status != 'Not finished' "
                  "ORDER BY created_at, part_key", name)


def running(db: DB, settings: Settings) -> Theme | None:
    """The series that the next reel belongs to, or None when the scout has to think of a new one."""
    past = begun(db)
    if past and len(reels(db, past[-1].name)) < settings.series_length:
        return past[-1]
    used = {t.name for t in past}
    return next((t for t in FIRST if t.name not in used), None)


def history(db: DB) -> str:
    """For the scout, who chooses the next theme."""
    lines = []
    for theme in begun(db):
        made = reels(db, theme.name)
        lines.append(f"- {theme.name}: {len(made)} reels, {sum(r['views'] for r in made)} views. {theme.theme}")
    return "\n".join(lines) or "None yet"


def view(db: DB, settings: Settings, run: dict) -> dict | None:
    """For the page: the series of the reel that is being made, given by the state of its run, or of the next one."""
    theme = Theme(**run["series"]) if run.get("series") else running(db, settings)
    if not theme:
        return None
    return {"name": theme.name, "reel": run.get("episode") or len(reels(db, theme.name)) + 1, "of": settings.series_length}
