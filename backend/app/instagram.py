"""Uploading Reels to Instagram via the Graph API resumable upload flow.

An upload can be repeated safely: a retry checks any previously uploaded container before creating a new one.
"""
import json
import logging
import os
import time
from pathlib import Path

import httpx

from .config import Settings
from .db import DB
from .errors import QuotaError, SetupError
from .schemas import Reel

log = logging.getLogger(__name__)

CAPTION_LIMIT = 2200
POLL_INTERVAL = 5.0
POLL_TIMEOUT = 300.0
AUTH_ERROR_CODES = {10, 190, 200}
QUOTA_ERROR_CODES = {4, 17, 32, 613}
QUOTA_SUBCODES = {2207051}


def explain(response: httpx.Response) -> Exception:
    """Translate a Meta Graph / rupload error response into SetupError, QuotaError, or RuntimeError."""
    message, code, subcode = f"HTTP {response.status_code}", None, None
    try:
        err = response.json().get("error", {})
        if isinstance(err, dict):
            message = err.get("error_user_msg") or err.get("message") or message
            code = err.get("code")
            subcode = err.get("error_subcode")
    except ValueError:
        if response.text.strip():
            message = response.text.strip()[:300]

    if response.status_code == 401 or code in AUTH_ERROR_CODES:
        return SetupError(f"Instagram refused access ({message}). Check INSTAGRAM_ACCESS_TOKEN and permissions in .env")
    if response.status_code == 429 or code in QUOTA_ERROR_CODES or subcode in QUOTA_SUBCODES:
        return QuotaError(f"Instagram rate or publishing limit reached: {message}", wait_minutes=60)
    return RuntimeError(f"Instagram error {response.status_code}: {message}")


def build_caption(spec: Reel) -> str:
    """Format a Reel caption for Instagram within Meta's 2,200-character limit."""
    raw_tags = spec.hashtags.split()
    ig_tags = list(dict.fromkeys("#Reels" if t.lower() == "#shorts" else t for t in raw_tags if t))
    tags_text = " ".join(ig_tags)

    parts = [p for p in (spec.title.strip(), spec.description.strip(), tags_text) if p]
    full = "\n\n".join(parts)
    if len(full) <= CAPTION_LIMIT:
        return full

    head = spec.title.strip()
    tail = tags_text
    fixed_len = len(head) + (2 if head and tail else 0) + len(tail)
    available = CAPTION_LIMIT - fixed_len - (4 if spec.description.strip() else 0)
    if available > 20 and spec.description.strip():
        desc = spec.description.strip()[: available - 1].rstrip() + "…"
        return "\n\n".join(p for p in (head, desc, tail) if p)
    return "\n\n".join(p for p in (head, tail) if p)[:CAPTION_LIMIT]


class Instagram:
    """Uploads rendered Reels directly from local MP4 files to an Instagram Business/Creator account."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return bool(self.settings.instagram_access_token and self.settings.instagram_account_id)

    @property
    def graph_base(self) -> str:
        host = self.settings.instagram_graph_host.strip() or (
            "graph.instagram.com" if self.settings.instagram_access_token.startswith("IG") else "graph.facebook.com"
        )
        return f"https://{host}/{self.settings.instagram_api_version}"

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=httpx.Timeout(300.0, connect=30.0))

    def upload(self, db: DB, spec: Reel) -> None:
        if self.settings.demo or not self.enabled:
            return
        row = db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
        if not row or row["instagram_id"]:
            return
        video_path = Path(json.loads(row["result"])["video_path"])
        caption = build_caption(spec)

        with self._client() as client:
            container_id = row.get("instagram_container_id") or ""
            if container_id:
                status = self._check_existing(client, db, spec.part_key, container_id, caption)
                if status == "PUBLISHED":
                    return
                if status in ("ERROR", "EXPIRED", "MISSING"):
                    container_id = ""
                    db.update("videos", "part_key", spec.part_key, instagram_container_id="")

            if not container_id:
                container_id, upload_uri = self._create_container(client, caption)
                self._upload_binary(client, upload_uri, video_path)
                db.update("videos", "part_key", spec.part_key, instagram_container_id=container_id)
                status = self._wait_until_ready(client, container_id)
            elif status == "IN_PROGRESS":
                status = self._wait_until_ready(client, container_id)

            if status == "PUBLISHED":
                media_id, url = self._find_published(client, caption)
                if media_id:
                    db.update("videos", "part_key", spec.part_key, instagram_id=media_id, instagram_url=url)
                    return

            media_id = self._publish(client, container_id)
            permalink = self._permalink(client, media_id)
            db.update("videos", "part_key", spec.part_key, instagram_id=media_id, instagram_url=permalink)

    def _check_existing(self, client: httpx.Client, db: DB, part_key: str, container_id: str, caption: str) -> str:
        resp = client.get(
            f"{self.graph_base}/{container_id}",
            params={"fields": "status_code,status", "access_token": self.settings.instagram_access_token},
        )
        if resp.status_code in (400, 404):
            return "MISSING"
        if resp.status_code >= 400:
            raise explain(resp)
        status = resp.json().get("status_code", "")
        if status == "PUBLISHED":
            media_id, url = self._find_published(client, caption)
            if media_id:
                db.update("videos", "part_key", part_key, instagram_id=media_id, instagram_url=url)
                return "PUBLISHED"
            return "MISSING"
        return status or "IN_PROGRESS"

    def _create_container(self, client: httpx.Client, caption: str) -> tuple[str, str]:
        account_id = self.settings.instagram_account_id
        resp = client.post(
            f"{self.graph_base}/{account_id}/media",
            data={
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": caption,
                "share_to_feed": "true" if self.settings.instagram_share_to_feed else "false",
                "access_token": self.settings.instagram_access_token,
            },
        )
        if resp.status_code >= 400:
            raise explain(resp)
        payload = resp.json()
        container_id = payload["id"]
        upload_uri = payload.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.settings.instagram_api_version}/{container_id}"
        return container_id, upload_uri

    def _upload_binary(self, client: httpx.Client, upload_uri: str, video_path: Path) -> None:
        size = os.path.getsize(video_path)

        def chunks():
            with video_path.open("rb") as f:
                while chunk := f.read(262144):
                    yield chunk

        resp = client.post(
            upload_uri,
            headers={
                "Authorization": f"OAuth {self.settings.instagram_access_token}",
                "offset": "0",
                "file_size": str(size),
                "Content-Length": str(size),
                "Content-Type": "application/octet-stream",
            },
            content=chunks(),
        )
        if resp.status_code >= 400:
            raise explain(resp)

    def _wait_until_ready(self, client: httpx.Client, container_id: str) -> str:
        deadline = time.monotonic() + POLL_TIMEOUT
        while True:
            resp = client.get(
                f"{self.graph_base}/{container_id}",
                params={"fields": "status_code,status", "access_token": self.settings.instagram_access_token},
            )
            if resp.status_code >= 400:
                raise explain(resp)
            data = resp.json()
            code = data.get("status_code", "")
            if code in ("FINISHED", "PUBLISHED"):
                return code
            if code in ("ERROR", "EXPIRED"):
                detail = data.get("status") or code
                raise RuntimeError(f"Instagram failed to process the reel ({detail})")
            if time.monotonic() >= deadline:
                raise RuntimeError("Instagram took too long to process the reel")
            time.sleep(POLL_INTERVAL)

    def _publish(self, client: httpx.Client, container_id: str) -> str:
        resp = client.post(
            f"{self.graph_base}/{self.settings.instagram_account_id}/media_publish",
            data={"creation_id": container_id, "access_token": self.settings.instagram_access_token},
        )
        if resp.status_code >= 400:
            raise explain(resp)
        return resp.json()["id"]

    def _permalink(self, client: httpx.Client, media_id: str) -> str:
        try:
            resp = client.get(
                f"{self.graph_base}/{media_id}",
                params={"fields": "permalink", "access_token": self.settings.instagram_access_token},
            )
            if resp.status_code < 400:
                return resp.json().get("permalink", "")
        except Exception as e:
            log.warning("Could not fetch Instagram permalink for %s: %s", media_id, e)
        return ""

    def _find_published(self, client: httpx.Client, caption: str) -> tuple[str, str]:
        try:
            resp = client.get(
                f"{self.graph_base}/{self.settings.instagram_account_id}/media",
                params={"fields": "id,caption,permalink,media_type", "limit": "10", "access_token": self.settings.instagram_access_token},
            )
            if resp.status_code < 400:
                for item in resp.json().get("data", []):
                    if item.get("caption") == caption:
                        return item["id"], item.get("permalink", "")
        except Exception as e:
            log.warning("Could not look up published Instagram reel: %s", e)
        return "", ""
