import logging

import feedparser
import httpx

from .config import Settings

log = logging.getLogger(__name__)
FALLBACK = (
    "No headlines today. Pick a popular mood instead: supernatural mystery, cyberpunk noir, time loop, "
    "fantasy twist or emotional slice of life."
)


def headlines(settings: Settings, limit: int = 10) -> str:
    """The news feed only adds flavour, so a run never fails because of it."""
    if settings.demo:
        return FALLBACK
    try:
        response = httpx.get(settings.rss_url, timeout=20, follow_redirects=True, headers={"User-Agent": "shorts-swarm/1.0"})
        response.raise_for_status()
        titles = [" ".join(e.get("title", "").split())[:200] for e in feedparser.parse(response.content).entries]
    except Exception as e:
        log.warning("Could not read the news feed: %s", e)
        return FALLBACK
    unique = list(dict.fromkeys(t for t in titles if t))[:limit]
    return "\n".join(f"{i}. {t}" for i, t in enumerate(unique, 1)) or FALLBACK
