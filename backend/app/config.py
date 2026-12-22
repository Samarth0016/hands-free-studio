from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    demo: bool = False  # fake LLM, images, voices and uploads; no keys needed
    data_dir: Path = Path("/data")

    timezone: str = "Asia/Kolkata"
    analytics_time: str = "08:00"
    production_time: str = "09:00"
    max_attempts: int = 3
    keep_days: int = 14  # rendered files older than this are removed once uploaded

    openai_api_key: str = ""
    openai_base_url: str | None = None
    openai_model: str = "gpt-6.2-sol"  # writer, critic, director
    openai_fast_model: str = "gpt-5.4-mini"  # analyst, scout, publisher
    gemini_api_key: str = ""  # used for the scripts when there is no OpenAI key; the free tier is enough
    gemini_models: str = "gemini-3.8-flash,gemini-3.7-flash,gemini-3.6-flash"  # writer, critic, director; the next one takes over at the daily limit
    gemini_fast_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"  # analyst, scout, publisher
    writer_count: int = 3
    pass_score: float = 8.0
    max_revisions: int = 2

    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cf_anchor_model: str = "@cf/black-forest-labs/flux-2-klein-9b"
    cf_shot_model: str = "@cf/black-forest-labs/flux-2-klein-4b"
    image_timeout_seconds: int = 90

    gemini_voices: bool = False  # acted Hindi voices; one request a line, more than the free tier allows
    gemini_voice_model: str = "gemini-3.8-flash-tts"

    hf_token: str = ""
    enable_free_i2v: bool = True
    i2v_space: str = "Lightricks/ltx-video-distilled"
    i2v_clip_timeout_seconds: int = 90
    i2v_total_budget_seconds: int = 240  # per part

    ffmpeg_timeout_seconds: int = 900

    google_client_id: str = ""
    google_client_secret: str = ""
    google_sheet_id: str = ""
    google_sheet_tab: str = "Sheet1"
    google_drive_folder_id: str = "root"
    youtube_privacy: str = "private"
    youtube_category_id: str = "1"

    rss_url: str = "https://www.animenewsnetwork.com/all/rss.xml?ann-edition=in"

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
