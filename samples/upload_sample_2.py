"""The railway stones reel with @SochaKabhi3D on it: files it in the app's own database and uploads it, with the same code the daily videos use."""
import json
import shutil
import subprocess
from pathlib import Path

from app.config import get_settings
from app.db import DB, now_iso
from app.schemas import PartSpec, RenderResult
from app.youtube import YouTube

settings = get_settings()
assert not settings.demo, "the app is in demo mode, nothing would be uploaded"
db = DB(settings.root / "studio.db")
series = "SER-2026-12-23_patri-ke-neeche-patthar-sochakabhi"
spec = PartSpec(
    part_key=f"{series}_P1", series_id=series, series_title="Patri Ke Neeche Patthar", part_number=1, total_parts=1, part_label="REEL",
    title="Patri ke neeche ye nukeele patthar kyun hote hain?",
    hook="Kabhi socha hai, rail ki patri ke neeche ye nukeele patthar kyun bichhe hote hain?",
    topic="Why there are sharp loose stones under railway tracks", core_message="Sharp stones lock together, spread the weight of the train and let rain drain away",
    hook_type="question", emotion="curious wonder", share_with="The friend who always wants the window seat",
    expectation="The stones are just a cheap filler", payoff="Thousands of tons rest on loose stones because they lock, spread the load and drain",
    moral_line="", characters=[], dialogue=[], shots=[],
    description="Train ke ek pahiye par kareeb 11 ton wazan hota hai, aur use sambhaalte hain ye khule patthar.\n\nUs dost ko bhejo jise har safar mein khidki wali seat chahiye.",
    hashtags="#Shorts #HindiFacts #IndianRailways #Science #3DAnimation", filename="2026-12-23_patri-ke-neeche-patthar-sochakabhi.mp4",
)
folder = settings.root / "series" / series
folder.mkdir(parents=True, exist_ok=True)
video, poster = folder / spec.filename, folder / spec.filename.replace(".mp4", ".jpg")
if not video.exists():
    shutil.copyfile(Path(__file__).with_name("sample-reel-railway-stones-sochakabhi.mp4"), video)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "7.6", "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-2", str(poster)], check=True)
result = RenderResult(video_path=str(video), poster_path=str(poster), duration=36.6, visual_source="3d")
db.run("INSERT OR IGNORE INTO videos (part_key, run_id, spec, result, status, created_at) VALUES (?, 0, ?, ?, 'Rendered', ?)",
       spec.part_key, spec.model_dump_json(), result.model_dump_json(), now_iso())
YouTube(settings).upload(db, spec)
row = db.one("SELECT youtube_id, status FROM videos WHERE part_key = ?", spec.part_key)
channel = YouTube(settings)._service("youtube", "v3").channels().list(part="snippet", mine=True).execute()["items"][0]["snippet"]
print(json.dumps({"channel": channel["title"], "handle": channel.get("customUrl", "")}, ensure_ascii=False))
print(json.dumps({"link": f"https://youtube.com/shorts/{row['youtube_id']}", "status": row["status"]}))
