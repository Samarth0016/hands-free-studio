"""Uploading to YouTube and reading the numbers back. An upload can be repeated safely: a retry looks for the video first."""
import json
import logging
from datetime import date

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .config import Settings
from .db import DB, now_iso
from .errors import QuotaError, SetupError
from .schemas import Reel

log = logging.getLogger(__name__)
SIGN_IN = "docker compose run --rm --service-ports signin"
QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}
SCOPES = [f"https://www.googleapis.com/auth/{s}" for s in ("youtube.upload", "youtube.readonly", "yt-analytics.readonly")]


def explain(error: HttpError) -> Exception:
    try:
        reason = json.loads(error.content)["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        reason = ""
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
        found = self._service("youtube", "v3").channels().list(part="snippet", mine=True).execute().get("items", [])
        real = found[0]["snippet"].get("customUrl", "") if found else ""
        return real if real and real.lower() != wanted.lower() else wanted

    @guarded
    def upload(self, db: DB, spec: Reel) -> None:
        def save(**fields) -> None:
            db.update("videos", "part_key", spec.part_key, **fields)

        if self.settings.demo:
            save(status="Demo, not uploaded")
            return
        row = db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
        if row["youtube_id"]:
            return
        youtube = self._service("youtube", "v3")
        known = {r["youtube_id"] for r in db.all("SELECT youtube_id FROM videos WHERE youtube_id != ''")}
        found = self._find(youtube, spec.title, known) if row["youtube_tried"] else None
        save(youtube_tried=1)
        privacy = self.settings.youtube_privacy
        youtube_id = found or self._insert(youtube, spec, json.loads(row["result"])["video_path"])
        save(youtube_id=youtube_id, status=f"Uploaded ({privacy.title()})")

    def _insert(self, youtube, spec: Reel, video: str) -> str:
        request = youtube.videos().insert(
            part="snippet,status", notifySubscribers=False,
            body={
                "snippet": {
                    "title": spec.title, "description": f"{spec.description}\n\n{spec.hashtags}",
                    "tags": spec.hashtags.replace("#", "").split(), "categoryId": self.settings.youtube_category_id,
                    "defaultLanguage": "hi", "defaultAudioLanguage": "hi",
                },
                # Always sent: YouTube makes a video public when the privacy status is left out.
                "status": {"privacyStatus": self.settings.youtube_privacy, "selfDeclaredMadeForKids": False},
            },
            media_body=MediaFileUpload(video, mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024))
        response = None
        while response is None:
            _, response = request.next_chunk(num_retries=5)
        return response["id"]

    @staticmethod
    def _find(youtube, title: str, known: set[str]) -> str | None:
        """An upload that was cut off may still have arrived, so look before sending it again."""
        channels = youtube.channels().list(part="contentDetails", mine=True).execute().get("items", [])
        if not channels:
            return None
        uploads = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        recent = youtube.playlistItems().list(part="snippet", playlistId=uploads, maxResults=25).execute().get("items", [])
        found = [i["snippet"]["resourceId"]["videoId"] for i in recent if i["snippet"]["title"] == title]
        return next((video for video in found if video not in known), None)

    @guarded
    def sync_numbers(self, db: DB) -> None:
        """Copy the current numbers of every uploaded video into the database, and whether it is public by now."""
        ids = [r["youtube_id"] for r in db.all("SELECT youtube_id FROM videos WHERE youtube_id != ''")]
        if not ids:
            return
        youtube = self._service("youtube", "v3")
        for start in range(0, len(ids), 50):
            answer = youtube.videos().list(part="statistics,status", id=",".join(ids[start:start + 50])).execute()
            for item in answer.get("items", []):
                views, likes, comments = (int(item.get("statistics", {}).get(k, 0)) for k in ("viewCount", "likeCount", "commentCount"))
                db.update("videos", "youtube_id", item["id"], views=views, likes=likes, comments=comments, checked_at=now_iso(),
                          status=f"Uploaded ({item['status']['privacyStatus'].title()})")
        try:
            self._sync_watching(db, ids)
        except Exception as e:  # extra insight only: without it the plain numbers still count
            log.warning("YouTube Analytics gave no watch numbers: %s", e)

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
