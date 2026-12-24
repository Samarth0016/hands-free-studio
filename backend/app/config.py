from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    demo: bool = False  # canned agents and voice, no upload; no keys needed
    data_dir: Path = Path("/data")

    timezone: str = "Asia/Kolkata"
    analytics_time: str = "08:00"
    production_time: str = "09:00"
    max_attempts: int = 3

    openai_api_key: str = ""
    openai_model: str = "gpt-6.2-sol"  # scout, writer, critic, director
    openai_fast_model: str = "gpt-5.4-mini"  # analyst, publisher
    gemini_api_key: str = ""  # reads the scripts aloud, and writes them when there is no OpenAI key; the free tier is enough
    gemini_models: str = "gemini-helium,gemini-4-hydrogen,gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash"  # scout, writer, critic, director; the next one takes over
    gemini_fast_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"  # analyst, publisher
    series_length: int = 10  # reels on one theme, then the next series begins
    writer_count: int = 3
    pass_score: float = 8.0
    max_revisions: int = 2

    gemini_voice_models: str = "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts"
    gemini_voice: str = "Charon"
    gemini_voice_style: str = "lively, curious Hindi explainer, fast and conversational"

    channel_handle: str = "@SochaKabhi3D"  # written on every reel
    scene_rounds: int = 3  # how often the director may look at the scenes and improve them
    film_width: int = 1080
    film_workers: int = 0  # browsers that film at the same time; 0 picks what the computer can carry
    ffmpeg_timeout_seconds: int = 900

    google_client_id: str = ""
    google_client_secret: str = ""
    youtube_auto_schedule: bool = False
    youtube_privacy: str = "private"
    youtube_category_id: str = "27"  # Education

    instagram_access_token: str = ""
    instagram_account_id: str = ""
    instagram_api_version: str = "v21.0"
    instagram_graph_host: str = ""  # defaults to graph.instagram.com for IG* tokens, else graph.facebook.com
    instagram_share_to_feed: bool = True
    instagram_upload_when_private: bool = True

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def root(self) -> Path:
        """Demo runs keep their own database and files, so they never mix with real ones."""
        return self.data_dir / "demo" if self.demo else self.data_dir

    @property
    def voices_dir(self) -> Path:
        return self.data_dir / "voices"

    @property
    def google_token_path(self) -> Path:
        return self.data_dir / "google_token.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
