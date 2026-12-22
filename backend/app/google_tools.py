"""Drive, Sheets and YouTube. Every write can be repeated safely: a retry finds what was already uploaded."""
import json
import logging
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .config import Settings
from .db import DB, now_iso
from .errors import QuotaError, SetupError
from .schemas import PartSpec, RenderResult

log = logging.getLogger(__name__)
SIGN_IN = "docker compose run --rm --service-ports signin"
NO_TOPICS, NO_NUMBERS = "None yet.", "No numbers yet."
QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}


def scopes(settings: Settings) -> list[str]:
    # drive.file only reaches files this app made. A folder the owner chose needs the full scope.
    drive = "drive.file" if settings.google_drive_folder_id == "root" else "drive"
    return [f"https://www.googleapis.com/auth/{s}" for s in (drive, "spreadsheets", "youtube.upload", "youtube.readonly", "yt-analytics.readonly")]


def column(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def explain(error: HttpError) -> Exception:
    try:
        reason = json.loads(error.content)["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        reason = ""
    if reason in QUOTA_REASONS:
        return QuotaError(f"Google says a daily limit is reached ({reason})", wait_minutes=180)
    if reason in {"accessNotConfigured", "SERVICE_DISABLED"} or "has not been used in project" in str(error):
        return SetupError("Turn on the YouTube Data, YouTube Analytics, Drive and Sheets APIs in the Google Cloud project")
    if reason == "youtubeSignupRequired":
        return SetupError("The Google account that signed in has no YouTube channel")
    if error.resp.status in (401, 403):
        return SetupError(f"Google refused access. Sign in again with: {SIGN_IN}")
    if error.resp.status == 404:
        return SetupError("Google can't find the Sheet or Drive folder. Check GOOGLE_SHEET_ID and GOOGLE_DRIVE_FOLDER_ID in .env")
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


class Google:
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

    # --- sheet ---

    def _sheet(self):
        return self._service("sheets", "v4").spreadsheets().values()

    def _rows(self, sheet) -> tuple[list[str], list[dict]]:
        values = sheet.get(spreadsheetId=self.settings.google_sheet_id, range=self.settings.google_sheet_tab).execute().get("values", [])
        headers = [str(h).strip() for h in values[0]] if values else []
        return headers, [dict(zip(headers, row, strict=False)) for row in values[1:]]

    def _upsert(self, key: str, rows: list[dict], only_new: tuple[str, ...] = ()) -> None:
        """Update the rows whose `key` matches and append the others. Missing columns are added."""
        if not rows:
            return
        sheet = self._sheet()
        target = {"spreadsheetId": self.settings.google_sheet_id}
        tab = self.settings.google_sheet_tab
        headers, existing = self._rows(sheet)
        missing = [h for h in dict.fromkeys(k for row in rows for k in row) if h not in headers]
        if missing:
            start = column(len(headers))
            headers += missing
            sheet.update(**target, range=f"{tab}!{start}1", valueInputOption="RAW", body={"values": [missing]}).execute()
        places = {str(row.get(key, "")): i for i, row in enumerate(existing, 2) if row.get(key)}
        updates, new = [], []
        for row in rows:
            line = places.get(str(row[key]))
            if line is None:
                new.append([row.get(h, "") for h in headers])
                continue
            updates += [{"range": f"{tab}!{column(headers.index(h))}{line}", "values": [[v]]}
                        for h, v in row.items() if h not in only_new]
        # RAW keeps generated text that starts with "=" from turning into a formula.
        if updates:
            sheet.batchUpdate(**target, body={"valueInputOption": "RAW", "data": updates}).execute()
        if new:
            sheet.append(**target, range=f"{tab}!A1", valueInputOption="RAW", insertDataOption="INSERT_ROWS",
                         body={"values": new}).execute()

    @guarded
    def history(self, db: DB) -> tuple[str, str]:
        """Topics already used and the best performing videos, as text for the agents."""
        if self.settings.demo:
            specs = [json.loads(r["spec"]) for r in db.all("SELECT spec FROM videos ORDER BY created_at")]
            rows = [{"Topic": s["topic"], "Title": s["title"]} for s in specs]
        else:
            _, rows = self._rows(self._sheet())
        topics = list({t.lower(): t for r in rows if (t := str(r.get("Topic", "")).strip())}.values())[-100:]

        def views(row: dict) -> int:
            try:
                return int(float(row.get("Views") or 0))
            except ValueError:
                return 0

        top = sorted((r for r in rows if views(r) > 0), key=views, reverse=True)[:3]
        return (
            "\n".join(f"{i}. {t}" for i, t in enumerate(topics, 1)) or NO_TOPICS,
            "\n".join(f"{i}. {r.get('Title') or r.get('Topic')} ({views(r)} views): {r.get('Topic', '')}" for i, r in enumerate(top, 1)) or NO_NUMBERS,
        )

    # --- one finished part ---

    @guarded
    def file_part(self, db: DB, spec: PartSpec) -> None:
        def save(**fields) -> None:
            db.update("videos", "part_key", spec.part_key, **fields)

        row = db.one("SELECT * FROM videos WHERE part_key = ?", spec.part_key)
        if self.settings.demo:
            save(status="Demo, not uploaded")
            return
        video = Path(RenderResult(**json.loads(row["result"])).video_path)

        if not row["drive_id"]:
            drive_id, drive_url = self._to_drive(spec, video)
            save(drive_id=drive_id, drive_url=drive_url)
            row |= {"drive_id": drive_id, "drive_url": drive_url}
            db.event("uploader", f"Part {spec.part_number} saved to Drive")
        if not row["in_sheet"]:
            self._upsert("Part Key", [self._sheet_row(spec, row)], only_new=("Views", "Likes", "Comments"))
            save(in_sheet=1)
        if not row["youtube_id"]:
            known = {r["youtube_id"] for r in db.all("SELECT youtube_id FROM videos WHERE youtube_id != ''")}
            youtube_id = self._to_youtube(spec, video, look_first=bool(row["youtube_tried"]), known=known, before=lambda: save(youtube_tried=1))
            save(youtube_id=youtube_id)
            row["youtube_id"] = youtube_id
            db.event("uploader", f"Part {spec.part_number} is on YouTube as {self.settings.youtube_privacy}")
        status = f"Uploaded ({self.settings.youtube_privacy.title()})"
        self._upsert("Part Key", [{
            "Part Key": spec.part_key, "YouTube Video ID": row["youtube_id"],
            "YouTube URL": f"https://youtube.com/shorts/{row['youtube_id']}", "Status": status,
        }])
        save(status=status)

    def _sheet_row(self, spec: PartSpec, row: dict) -> dict:
        return {
            "Date": now_iso(), "Part Key": spec.part_key, "Series ID": spec.series_id, "Part Number": spec.part_number,
            "Total Parts": spec.total_parts, "Topic": spec.topic, "Title": spec.title, "Hook": spec.hook,
            "Core Message": spec.core_message, "Moral Line": spec.moral_line, "Hook Type": spec.hook_type, "Emotion": spec.emotion,
            "Share With": spec.share_with, "Expectation": spec.expectation, "Payoff": spec.payoff,
            "Script": " ".join(f"{d.speaker}: {d.display}" for d in spec.dialogue),
            "Character Sheet": " | ".join(f"{c.key.upper()}: {c.appearance}" for c in spec.characters),
            "Visual Instructions": " | ".join(f"Shot {i} ({s.camera_mood}): {s.image_prompt}" for i, s in enumerate(spec.shots, 1)),
            "Description": spec.description, "Hashtags": spec.hashtags,
            "Video File ID": row["drive_id"], "Video Link": row["drive_url"], "YouTube Video ID": "", "YouTube URL": "",
            "Views": 0, "Likes": 0, "Comments": 0, "Status": "Rendered",
        }

    def _to_drive(self, spec: PartSpec, video: Path) -> tuple[str, str]:
        files = self._service("drive", "v3").files()
        query = f"appProperties has {{ key='partKey' and value='{spec.part_key}' }} and trashed = false"
        found = files.list(q=query, fields="files(id, webViewLink)").execute()["files"]
        if found:
            return found[0]["id"], found[0]["webViewLink"]
        made = files.create(
            body={"name": spec.filename, "parents": [self.settings.google_drive_folder_id], "appProperties": {"partKey": spec.part_key}},
            media_body=MediaFileUpload(video, mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024),
            fields="id, webViewLink")
        answer = self._send(made)
        return answer["id"], answer["webViewLink"]

    def _to_youtube(self, spec: PartSpec, video: Path, look_first: bool, known: set[str], before) -> str:
        youtube = self._service("youtube", "v3")
        if look_first and (existing := self._find_on_youtube(youtube, spec.title, known)):
            return existing
        before()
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
        return self._send(request)["id"]

    @staticmethod
    def _find_on_youtube(youtube, title: str, known: set[str]) -> str | None:
        """An upload that was cut off may still have arrived, so look before sending it again."""
        channels = youtube.channels().list(part="contentDetails", mine=True).execute().get("items", [])
        if not channels:
            return None
        uploads = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        recent = youtube.playlistItems().list(part="snippet", playlistId=uploads, maxResults=25).execute().get("items", [])
        found = [i["snippet"]["resourceId"]["videoId"] for i in recent if i["snippet"]["title"] == title]
        return next((video for video in found if video not in known), None)

    @staticmethod
    def _send(request) -> dict:
        response = None
        while response is None:
            _, response = request.next_chunk(num_retries=5)
        return response

    # --- numbers ---

    @guarded
    def sync_numbers(self, db: DB) -> list[dict]:
        """Read views, likes and comments from YouTube, store them in the Sheet, return one row per video."""
        _, rows = self._rows(self._sheet())
        videos = {str(r["YouTube Video ID"]).strip(): r for r in rows if str(r.get("YouTube Video ID", "")).strip()}
        if not videos:
            return []
        youtube = self._service("youtube", "v3")
        ids, numbers = list(videos), []
        for start in range(0, len(ids), 50):
            answer = youtube.videos().list(part="statistics", id=",".join(ids[start:start + 50])).execute()
            for item in answer.get("items", []):
                stats = item.get("statistics", {})
                views, likes, comments = (int(stats.get(k, 0)) for k in ("viewCount", "likeCount", "commentCount"))
                numbers.append({"YouTube Video ID": item["id"], "Views": views, "Likes": likes, "Comments": comments, "Last Checked": now_iso()})
                db.update("videos", "youtube_id", item["id"], views=views, likes=likes, comments=comments)
        watching = self._watching(ids)
        numbers = [{**n, **watching.get(n["YouTube Video ID"], {})} for n in numbers]
        self._upsert("YouTube Video ID", numbers)
        return [{**videos[n["YouTube Video ID"]], **n} for n in numbers]

    def _watching(self, ids: list[str]) -> dict[str, dict]:
        """How much people watched, shared and followed. Extra insight only: without it the plain numbers still count."""
        names = {"views": "", "averageViewPercentage": "Watched %", "shares": "Shares", "subscribersGained": "New Followers"}
        found: dict[str, dict] = {}
        try:
            reports = self._service("youtubeAnalytics", "v2").reports()
            for start in range(0, len(ids), 200):
                answer = reports.query(
                    ids="channel==MINE", startDate="2020-01-01", endDate=now_iso()[:10], dimensions="video",
                    metrics=",".join(names), filters="video==" + ",".join(ids[start:start + 200]), sort="-views", maxResults=200).execute()
                for video, *values in answer.get("rows", []):
                    found[video] = {name: value for name, value in zip(names.values(), values, strict=True) if name}
        except Exception as e:
            log.warning("YouTube Analytics gave no watch numbers: %s", e)
        return found
