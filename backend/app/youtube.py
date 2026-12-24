"""Uploading to YouTube and reading the numbers back. An upload can be repeated safely: a retry looks for the video first."""
import json
import logging
import threading
import time
from datetime import UTC, date, datetime, timedelta

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .config import Settings
from .db import DB, now_iso
from .errors import DROPPED_CONNECTION, QuotaError, SetupError
from .schemas import Reel

log = logging.getLogger(__name__)
SIGN_IN = "docker compose run --rm --service-ports signin"
QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}
SCOPES = [f"https://www.googleapis.com/auth/{s}" for s in ("youtube.upload", "youtube.readonly", "youtube.force-ssl", "yt-analytics.readonly")]


# A past publishAt makes a video public immediately. Leave time for YouTube to receive the update.
PUBLISH_NOTICE = timedelta(minutes=1)
PUBLISH_NOTICE_MESSAGE = "Choose a publish time at least one minute from now"
MAX_SCHEDULED = 6
FULL_QUEUE_MESSAGE = "Six videos are already scheduled on YouTube. The studio will wait for an opening."
PRESERVED_STATUS = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")


def scheduled_count(db: DB, excluding: str = "") -> int:
    return db.one(
        "SELECT COUNT(DISTINCT youtube_id) AS total FROM videos "
        "WHERE youtube_id != '' AND youtube_id != ? AND youtube_publish_at != '' AND status != 'Removed from YouTube'",
        excluding,
    )["total"]


def can_schedule(settings: Settings) -> bool:
    try:
        scopes = json.loads(settings.google_token_path.read_text()).get("scopes", [])
    except (OSError, ValueError):
        return False
    return any(scope in scopes for scope in ("https://www.googleapis.com/auth/youtube.force-ssl", "https://www.googleapis.com/auth/youtube"))


def explain(error: HttpError) -> Exception:
    try:
        reason = json.loads(error.content)["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        reason = ""
    if reason in {"invalidPublishAt", "forbiddenPrivacySetting"}:
        return ValueError("YouTube can schedule only private videos that have never been published. Check the video in YouTube Studio.")
    if reason in QUOTA_REASONS:
        return QuotaError(f"Google says a daily limit is reached ({reason})", wait_minutes=180)
    if reason in {"accessNotConfigured", "SERVICE_DISABLED"} or "has not been used in project" in str(error):
        return SetupError("Turn on the YouTube Data and YouTube Analytics APIs in the Google Cloud project")
    if reason == "youtubeSignupRequired":
        return SetupError("The Google account that signed in has no YouTube channel")
    if error.resp.status in (401, 403):
        return SetupError(f"Google refused access. Sign in again with: {SIGN_IN}")
    return RuntimeError(f"Google error {error.resp.status}: {error.reason}")


def guarded(method):
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except HttpError as e:
            raise explain(e) from e
        except RefreshError as e:
            raise SetupError(f"The Google sign-in has expired. Sign in again with: {SIGN_IN}") from e
    return wrapper


class YouTube:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._status_lock = threading.Lock()

    def _service(self, name: str, version: str):
        path = self.settings.google_token_path
        if not path.is_file():
            raise SetupError(f"Google is not connected yet. Run: {SIGN_IN}")
        credentials = Credentials.from_authorized_user_file(path)
        if not credentials.valid:
            credentials.refresh(Request())
        return build(name, version, credentials=credentials, cache_discovery=False)

    @guarded
    def handle(self) -> str:
        """The channel's handle, as it is written on the reels. YouTube only knows it in small letters, so the setting says how it is
        spelled. When the channel has another handle than the setting, the channel is right."""
        wanted = self.settings.channel_handle
        if self.settings.demo:
            return wanted
        channel = self._channel(self._service("youtube", "v3"))
        return self._spelled(channel["snippet"]) if channel else wanted

    def _spelled(self, channel: dict) -> str:
        wanted, real = self.settings.channel_handle, channel.get("customUrl", "")
        return real if real and real.lower() != wanted.lower() else wanted

    @guarded
    def upload(self, db: DB, spec: Reel, visibility: str) -> None:
        def save(**fields) -> None:
            db.update("videos", "part_key", spec.part_key, **fields)

        if self.settings.demo:
            save(status="Demo, not uploaded")
            return
        row = db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
        if row["youtube_id"]:
            return
        youtube = self._service("youtube", "v3")
        known = {r["youtube_id"] for r in db.all("SELECT youtube_id FROM videos WHERE youtube_id != '' AND run_id IS NOT NULL")}
        found = self._find(youtube, spec.title, known) if row["youtube_tried"] else None
        save(youtube_tried=1)
        youtube_id = found or self._insert(youtube, spec, json.loads(row["result"])["video_path"], visibility)
        # The numbers may have been read in the meantime, and then this reel was taken for one that somebody uploaded by hand.
        db.run("DELETE FROM videos WHERE youtube_id = ? AND run_id IS NULL AND part_key != ?", youtube_id, spec.part_key)
        save(youtube_id=youtube_id, status=f"Uploaded ({visibility.title()})")

    @guarded
    def schedule_publish(self, db: DB, youtube_id: str, publish_at: datetime) -> str:
        """Set the release time on YouTube without re-uploading or touching Instagram."""
        if self.settings.demo:
            raise ValueError("Connect YouTube in the live studio to schedule a reel")
        with self._status_lock:
            if self.settings.youtube_auto_schedule and scheduled_count(db, excluding=youtube_id) >= MAX_SCHEDULED:
                raise QuotaError(FULL_QUEUE_MESSAGE, wait_minutes=5)
            youtube = self._service("youtube", "v3").videos()
            items = youtube.list(part="status", id=youtube_id).execute().get("items", [])
            if not items or items[0]["status"]["privacyStatus"] != "private":
                raise ValueError("This video must be private on YouTube before it can be scheduled")
            current = items[0]["status"]
            soon = datetime.now(UTC) + PUBLISH_NOTICE
            if publish_at <= soon:
                raise ValueError(PUBLISH_NOTICE_MESSAGE)
            if current.get("publishAt") and datetime.fromisoformat(current["publishAt"]) <= soon:
                raise ValueError("The existing publish time is too close to change here. Check the video in YouTube Studio.")
            if self.settings.youtube_auto_schedule and db.one(
                "SELECT 1 FROM videos WHERE youtube_id != ? AND status != 'Removed from YouTube' AND julianday(youtube_publish_at) = julianday(?)",
                youtube_id, publish_at.isoformat(),
            ):
                raise ValueError("Another video already has this YouTube publish time")
            status = {key: current[key] for key in PRESERVED_STATUS if key in current}
            status.update(privacyStatus="private", publishAt=publish_at.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"))
            confirmed = youtube.update(part="status", body={"id": youtube_id, "status": status}).execute().get("status", {})
            if confirmed.get("privacyStatus") != "private" or not confirmed.get("publishAt"):
                raise ValueError("YouTube did not confirm the publish time. Check the video in YouTube Studio.")
            saved = confirmed["publishAt"]
            db.update("videos", "youtube_id", youtube_id, status="Uploaded (Private)", youtube_publish_at=saved)
            return saved

    @guarded
    def recover_schedule(self, db: DB, youtube_id: str, requested: datetime) -> bool:
        """After an interrupted update, check if YouTube already scheduled or released the same video."""
        youtube = self._service("youtube", "v3").videos()
        with self._status_lock:
            items = youtube.list(part="status", id=youtube_id).execute().get("items", [])
            if not items:
                raise ValueError("The uploaded video could not be found on YouTube")
            current = items[0]["status"]
            visibility = current["privacyStatus"]
            scheduled = current.get("publishAt")
            if visibility == "public":
                if requested > datetime.now(UTC):
                    raise ValueError("The attempted schedule could not be recovered because the video is already public")
                db.update("videos", "youtube_id", youtube_id, status="Uploaded (Public)", youtube_publish_at="")
                return True
            if visibility == "private" and scheduled:
                db.update("videos", "youtube_id", youtube_id, status="Uploaded (Private)", youtube_publish_at=scheduled)
                return True
            return False

    @guarded
    def refresh_due_publications(self, db: DB) -> None:
        """Check due releases without reading analytics or counting a video as public early."""
        with self._status_lock:
            ids = [row["youtube_id"] for row in db.all(
                "SELECT DISTINCT youtube_id FROM videos WHERE youtube_id != '' AND youtube_publish_at != '' "
                "AND status != 'Removed from YouTube' AND julianday(youtube_publish_at) <= julianday(?)",
                now_iso(),
            )]
            if not ids:
                return
            youtube = self._service("youtube", "v3").videos()
            for start in range(0, len(ids), 50):
                batch = ids[start:start + 50]
                answer = youtube.list(part="status", id=",".join(batch)).execute()
                for item in answer.get("items", []):
                    visibility = item["status"]["privacyStatus"]
                    db.update("videos", "youtube_id", item["id"], status=f"Uploaded ({visibility.title()})",
                              youtube_publish_at=item["status"].get("publishAt", "") if visibility == "private" else "")

    def _insert(self, youtube, spec: Reel, video: str, visibility: str) -> str:
        request = youtube.videos().insert(
            part="snippet,status", notifySubscribers=visibility == "public",
            body={
                "snippet": {
                    "title": spec.title, "description": f"{spec.description}\n\n{spec.hashtags}",
                    "tags": spec.hashtags.replace("#", "").split(), "categoryId": self.settings.youtube_category_id,
                    "defaultLanguage": "hi", "defaultAudioLanguage": "hi",
                },
                # Always sent: YouTube makes a video public when the privacy status is left out.
                "status": {"privacyStatus": visibility, "selfDeclaredMadeForKids": False},
            },
            media_body=MediaFileUpload(video, mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024))
        response = None
        failures = 0
        while response is None:
            try:
                _, response = request.next_chunk(num_retries=5)
            except DROPPED_CONNECTION:
                failures += 1
                if failures > 2:
                    raise
                log.warning("YouTube upload connection dropped. Resuming the same upload.")
                time.sleep(2 * failures)
            else:
                failures = 0
        return response["id"]

    @staticmethod
    def _channel(youtube) -> dict | None:
        found = youtube.channels().list(part="snippet,contentDetails", mine=True).execute().get("items", [])
        return found[0] if found else None

    @staticmethod
    def _uploads(youtube, channel: dict) -> list[dict]:
        """The newest videos on the channel, also the private ones and those that were uploaded by hand."""
        try:
            return [i["snippet"] for i in youtube.playlistItems().list(
                part="snippet", playlistId=channel["contentDetails"]["relatedPlaylists"]["uploads"], maxResults=50).execute().get("items", [])]
        except HttpError as e:
            if e.resp.status == 404:  # a channel without a video has no such list
                return []
            raise

    def _find(self, youtube, title: str, known: set[str]) -> str | None:
        """An upload that was cut off may still have arrived, so look before sending it again."""
        channel = self._channel(youtube)
        found = [v["resourceId"]["videoId"] for v in self._uploads(youtube, channel) if v["title"] == title] if channel else []
        return next((video for video in found if video not in known), None)

    @guarded
    def sync_numbers(self, db: DB) -> None:
        """Copy what YouTube shows into the database: the channel's name, all its videos, who can see them, and their numbers."""
        youtube = self._service("youtube", "v3")
        if not (channel := self._channel(youtube)):
            return
        db.set("channel", {"name": channel["snippet"]["title"], "handle": self._spelled(channel["snippet"])})
        for video in self._uploads(youtube, channel):
            youtube_id, spec = video["resourceId"]["videoId"], {"title": video["title"], "topic": video["title"]}
            uploaded = datetime.fromisoformat(video["publishedAt"]).isoformat(timespec="seconds")
            # One statement, because the app may be saving an upload of its own at this moment.
            db.run("INSERT INTO videos (part_key, spec, status, youtube_id, created_at) SELECT ?, ?, '', ?, ? "
                   "WHERE NOT EXISTS (SELECT 1 FROM videos WHERE youtube_id = ?)",
                   f"YOUTUBE-{youtube_id}", json.dumps(spec, ensure_ascii=False), youtube_id, uploaded, youtube_id)
        ids = [r["youtube_id"] for r in db.all("SELECT youtube_id FROM videos WHERE youtube_id != '' ORDER BY created_at")]
        for start in range(0, len(ids), 50):
            part = ids[start:start + 50]
            with self._status_lock:
                answer = youtube.videos().list(part="snippet,statistics,status", id=",".join(part)).execute()
                here = {item["id"]: item for item in answer.get("items", [])}
                for video in part:
                    if video in here:
                        self._save_numbers(db, here[video])
                    else:
                        db.update("videos", "youtube_id", video, status="Removed from YouTube", youtube_publish_at="")
        try:
            self._sync_watching(db, ids)
        except Exception as e:  # extra insight only: without it the plain numbers still count
            log.warning("YouTube Analytics gave no watch numbers: %s", e)

    @staticmethod
    def _save_numbers(db: DB, item: dict) -> None:
        views, likes, comments = (int(item.get("statistics", {}).get(k, 0)) for k in ("viewCount", "likeCount", "commentCount"))
        pictures = item["snippet"].get("thumbnails", {})
        # Somebody may have changed the title in YouTube Studio.
        spec = {**json.loads(db.one("SELECT spec FROM videos WHERE youtube_id = ?", item["id"])["spec"]), "title": item["snippet"]["title"]}
        status = item["status"]
        visibility = status["privacyStatus"]
        db.update("videos", "youtube_id", item["id"], views=views, likes=likes, comments=comments, checked_at=now_iso(),
                  status=f"Uploaded ({visibility.title()})", spec=json.dumps(spec, ensure_ascii=False),
                  youtube_publish_at=status.get("publishAt", "") if visibility == "private" else "",
                  thumbnail=max(pictures.values(), key=lambda t: t.get("width", 0))["url"] if pictures else "")

    def _sync_watching(self, db: DB, ids: list[str]) -> None:
        """How much people watched, shared and followed."""
        reports = self._service("youtubeAnalytics", "v2").reports()
        for start in range(0, len(ids), 200):
            answer = reports.query(
                ids="channel==MINE", startDate="2020-01-01", endDate=date.today().isoformat(), dimensions="video",
                metrics="views,averageViewPercentage,shares,subscribersGained", filters="video==" + ",".join(ids[start:start + 200]),
                sort="-views", maxResults=200).execute()
            for video, _, watched, shares, followers in answer.get("rows", []):
                db.update("videos", "youtube_id", video, watched=watched, shares=shares, followers=followers)
