"""Run from backend/: python -m pytest tests/test_media.py. No network, keys or voice models needed; ffmpeg is."""
import base64
import io
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from PIL import Image

from app.config import Settings
from app.errors import QuotaError, SetupError
from app.media import captions, edit, ffmpeg, fonts, i2v, images, render, voices
from app.schemas import PartSpec


def make_part(**changes) -> PartSpec:
    data = {
        "part_key": "s1-p2", "series_id": "s1", "series_title": "Barish: {Chitthi}", "part_number": 2, "total_parts": 2,
        "part_label": "PART 2/2 FINALE", "title": "t", "hook": "h", "topic": "t", "core_message": "c",
        "moral_line": "Pyaar laut aata hai.", "description": "", "hashtags": "", "filename": "s1-p2.mp4",
        "characters": [{"key": "aarav", "appearance": "boy, red jacket"}, {"key": "meera", "appearance": "woman, teal shawl"}],
        "dialogue": [
            {"speaker": "AARAV", "voice_role": "hero", "emotion": "scared", "line": "माँ, यह कौन है?", "display": "Maa, yeh kaun hai?"},
            {"speaker": "NARRATOR", "voice_role": "narrator", "emotion": "twist", "line": "पापा।", "display": r"Papa {\b0}\N hain."},
        ],
        "shots": [
            {"turn_index": 0, "ref_chars": ["AARAV", "meera", "ghost"], "image_prompt": "Door", "motion_prompt": "rain", "camera_mood": "pan_reveal"},
            {"turn_index": 1, "ref_chars": [], "image_prompt": "Street", "motion_prompt": "fog", "camera_mood": "shake_impact"},
        ],
    }
    return PartSpec(**{**data, **changes})


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(demo=False, data_dir=tmp_path / "data", cloudflare_account_id="acc", cloudflare_api_token="tok",
                    i2v_clip_timeout_seconds=1, i2v_total_budget_seconds=60)


@pytest.fixture(autouse=True)
def no_quota_block(monkeypatch):
    monkeypatch.setattr(i2v, "_quota_blocked_until", 0.0)


# --- whole render ---
def test_demo_render_then_reuse(tmp_path):
    part, events = make_part(), []
    demo = Settings(demo=True)
    result = render.render_part(part, tmp_path, demo, lambda *event: events.append(event))

    info = ffmpeg.probe(Path(result.video_path), 30)
    video, audio = ffmpeg.stream(info, "video"), ffmpeg.stream(info, "audio")
    assert (video["width"], video["height"], video["codec_name"], video["pix_fmt"]) == (1080, 1920, "h264", "yuv420p")
    assert audio["codec_name"] == "aac"
    assert int(video["nb_frames"]) == round(result.duration * 30)
    assert Image.open(result.poster_path).size == (1080, 1920)
    assert result.visual_source == "demo" and result.animated_shots == 0
    assert [e[0] for e in events if e[1] == "done"] == ["voice", "artist", "animator", "editor"]

    kept = {p: p.stat().st_mtime_ns for p in (tmp_path / "p2").glob("*.*") if p.suffix in (".wav", ".jpg", ".mp4")}
    (tmp_path / "p2" / ".tmp-dead.mp4").write_bytes(b"x")
    render.render_part(part, tmp_path, demo, lambda *_: None)
    assert {p: p.stat().st_mtime_ns for p in kept} == kept
    assert not list((tmp_path / "p2").glob(".*"))


def test_line_and_shot_counts_must_match(tmp_path):
    with pytest.raises(ffmpeg.MediaError, match="2 lines but 1 shots"):
        render.render_part(make_part(shots=make_part().shots[:1]), tmp_path, Settings(demo=True), lambda *_: None)


# --- editor ---
def test_short_clip_still_fills_its_line(tmp_path, settings):
    clip, still = tmp_path / "clip.mp4", tmp_path / "still.jpg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=128x224:r=24:d=0.9", str(clip)], check=True)
    Image.new("RGB", (76, 134), "navy").save(still)
    edit._shade(tmp_path / "shade.png")
    edit._dust(tmp_path / "dust.png")
    clock = captions.ShotClock(0.1, 1.5, 1.6, 1.6, 0, 1.6)
    target = tmp_path / "seg.mp4"
    edit._render_segment(make_part(), 0, edit.Cut(0, 48), still, clip, tmp_path, target, clock, settings)
    assert ffmpeg.stream(ffmpeg.probe(target, 30), "video")["nb_frames"] == "48"


def test_cuts_cover_the_whole_track_without_gaps():
    audio = voices.AudioTrack(Path("a.wav"), [voices.Timing(0.15, 2.0), voices.Timing(2.2, 4.0), voices.Timing(4.45, 6.0)], 8.9)
    cuts = edit.plan_cuts(audio)
    assert [c.first for c in cuts] == [0, 64, 131]
    assert all(a.first + a.frames == b.first for a, b in zip(cuts, cuts[1:]))
    assert cuts[-1].first + cuts[-1].frames == 267


def test_ffmpeg_errors_show_the_reason():
    with pytest.raises(ffmpeg.MediaError, match="No such file"):
        ffmpeg.run(["-i", "/nope.mp4", "-f", "null", "-"], 10)


# --- captions ---
def test_captions_fit_two_safe_rows():
    words = "Us raat baarish ruki nahi, aur darwaze par teesri chitthi padi thi jo Papa ne likhi thi! Sach?".split()
    cards = captions.chunk_words(words)
    assert [w for card in cards for row in card for w in row] == words
    for card in cards:
        assert len(card) <= 2
        assert all(fonts.width(" ".join(row), captions.CAPTION_PX) <= captions.SAFE_WIDTH for row in card)


def test_word_times_fill_the_line_in_order():
    times = captions.word_times("Maa, yeh kaun hai?".split(), 1.0, 3.0)
    assert times[0][0] == 1.0 and times[-1][1] == pytest.approx(3.0)
    assert all(a[1] == pytest.approx(b[0]) and a[1] > a[0] for a, b in zip(times, times[1:]))


def test_text_is_escaped_for_ass():
    assert captions.escape("a\\N {\\b0}\nb") == "a\\\u2060N \\{\\\u2060b0\\} b"
    assert captions.color("#FFDD2D") == "&H2DDDFF&"
    assert captions.timestamp(3661.239) == "1:01:01.24"


# --- Cloudflare ---
def picture(status: int = 200) -> httpx.Response:
    out = io.BytesIO()
    Image.new("RGB", (768, 1344), "teal").save(out, "JPEG")
    return httpx.Response(status, json={"success": True, "result": {"image": base64.b64encode(out.getvalue()).decode()}})


def failure(status: int, code: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"success": False, "errors": [{"code": code, "message": message}]})


def cloudflare(settings, answer) -> tuple[images.CloudflareImages, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return answer(request, len(requests))

    return images.CloudflareImages(settings, httpx.Client(transport=httpx.MockTransport(handle)), sleep=lambda _: None), requests


def draw(api, settings, tmp_path, part=None):
    part = part or make_part()
    return images.draw_shots(part, tmp_path, tmp_path / f"p{part.part_number}", settings, lambda *_: None, api)


def test_shots_use_shared_anchors_and_are_reused(settings, tmp_path):
    api, requests = cloudflare(settings, lambda *_: picture())
    paths = draw(api, settings, tmp_path)
    assert all(Image.open(p).size == (768, 1344) for p in paths)
    assert sorted(p.name for p in (tmp_path / "anchors").glob("*.jpg")) == ["aarav.jpg", "meera.jpg"]
    assert [("9b" in r.url.path) for r in requests] == [True, True, False, False]
    body = next(r.content for r in requests if b"input_image_0" in r.content)
    assert requests[0].headers["authorization"] == "Bearer tok"
    assert requests[0].headers["content-type"].startswith("multipart/form-data")
    assert b'name="width"\r\n\r\n768' in body and b"input_image_1" in body and b"input_image_2" not in body
    assert b"Reference image 1 is Aarav: boy, red jacket" in body

    draw(api, settings, tmp_path)
    assert len(requests) == 4
    draw(api, settings, tmp_path, make_part(part_number=1))
    assert len(requests) == 6  # the other part draws its shots with the same anchors


def test_references_are_small_enough(tmp_path):
    Image.new("RGB", (768, 1024)).save(tmp_path / "a.jpg")
    assert max(Image.open(io.BytesIO(images._reference(tmp_path / "a.jpg"))).size) < 512


def test_anchor_falls_back_to_the_small_model(settings, tmp_path):
    api, requests = cloudflare(settings, lambda r, _: failure(400, 5007, "No such model") if "9b" in r.url.path else picture())
    draw(api, settings, tmp_path)
    assert (tmp_path / "anchors" / "meera.jpg").exists()


def test_busy_answers_are_retried(settings):
    replies = {1: failure(429, 3040, "Capacity temporarily exceeded"), 2: httpx.Response(502, text="bad gateway")}
    api, requests = cloudflare(settings, lambda _, n: replies.get(n) or picture())
    assert api.generate("m", "p", (768, 1344), 1).size == (768, 1344)
    assert len(requests) == 3


@pytest.mark.parametrize("reply", [
    failure(429, 4006, "you have used up your daily free allocation of 10,000 neurons"),
    failure(400, 0, "Daily free allocation reached"),
])
def test_used_up_allowance_waits_for_the_reset(settings, reply):
    api, requests = cloudflare(settings, lambda *_: reply)
    with pytest.raises(QuotaError) as caught:
        api.generate("m", "p", (768, 1344), 1)
    assert len(requests) == 1 and 1 <= caught.value.wait_minutes <= 24 * 60


def test_minutes_to_reset():
    assert images.minutes_to_reset(datetime(2026, 1, 1, 23, 0, tzinfo=UTC)) == 65
    assert images.minutes_to_reset(datetime(2026, 1, 1, 0, 5, tzinfo=UTC)) == 24 * 60


def test_bad_or_missing_key_is_a_setup_error(settings, tmp_path):
    api, requests = cloudflare(settings, lambda *_: failure(401, 10000, "Authentication error"))
    with pytest.raises(SetupError):
        draw(api, settings, tmp_path)
    assert len(requests) == 1
    with pytest.raises(SetupError):
        images.CloudflareImages(Settings(cloudflare_api_token=""))


def test_failed_shot_raises_and_leaves_no_picture(settings, tmp_path):
    api, _ = cloudflare(settings, lambda r, _: picture() if b"Street" not in r.content else failure(400, 5006, "bad input"))
    with pytest.raises(ffmpeg.MediaError, match="bad input"):
        draw(api, settings, tmp_path)
    assert (tmp_path / "p2" / "shot_0.jpg").exists() and not (tmp_path / "p2" / "shot_1.jpg").exists()


# --- free animation ---
NAMES = ["prompt", "negative_prompt", "image_path", "video_path", "height", "width", "mode", "steps", "num_frames", "frames_to_use",
         "seed", "randomize_seed", "guidance_scale", "improve_texture"]
ENDPOINT = {"parameters": [{"parameter_name": n, "label": n} for n in NAMES]}


class Space:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def view_api(self, **_):
        return {"named_endpoints": {"/text_to_video": ENDPOINT, "/image_to_video": ENDPOINT}, "unnamed_endpoints": {}}

    def submit(self, *values, **select):
        self.calls.append((dict(zip(NAMES, values, strict=True)), select))
        return SimpleNamespace(result=lambda timeout=None: self.answer(), cancel=lambda: None)


def animate(space, settings, tmp_path):
    stills = [tmp_path / f"shot_{i}.jpg" for i in range(2)]
    for still in stills:
        Image.new("RGB", (72, 128)).save(still)
    events = []
    clips = i2v.animate_shots(make_part(), stills, [3.0, 4.0], tmp_path, settings, lambda *e: events.append(e), lambda _: space)
    return clips, events


def test_clips_are_made_and_reused(settings, tmp_path):
    made = tmp_path / "made.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=1", str(made)], check=True)
    space = Space(lambda: ({"video": str(made), "subtitles": None}, 7))
    clips, _ = animate(space, settings, tmp_path)
    assert [c.name for c in clips] == ["clip_0.mp4", "clip_1.mp4"]
    values, select = space.calls[0]
    assert select == {"api_name": "/image_to_video"}
    assert values["mode"] == "image-to-video" and values["num_frames"] == 89 and values["video_path"] is None
    assert (values["width"], values["height"], values["frames_to_use"], values["randomize_seed"]) == (512, 896, 9, False)
    animate(space, settings, tmp_path)
    assert len(space.calls) == 2


def test_quota_error_stops_asking(settings, tmp_path):
    def refuse():
        raise RuntimeError("You have exceeded your GPU quota (60s requested vs. 0s left).")

    space = Space(refuse)
    clips, events = animate(space, settings, tmp_path)
    assert clips == [None, None] and len(space.calls) == 1
    assert events[-2][1] == "warn" and events[-1][1] == "done"
    animate(space, settings, tmp_path)
    assert len(space.calls) == 1


def test_hung_space_is_abandoned_on_time(settings, tmp_path):
    space = Space(lambda: time.sleep(30))
    started = time.monotonic()
    assert animate(space, settings, tmp_path)[0] == [None, None]
    assert time.monotonic() - started < 5


def test_connection_trouble_and_opt_out_are_harmless(settings, tmp_path):
    def broken(_):
        raise ValueError("Could not find Space")

    still = tmp_path / "s.jpg"
    Image.new("RGB", (72, 128)).save(still)
    arguments = (make_part(), [still, still], [3.0, 3.0], tmp_path)
    assert i2v.animate_shots(*arguments, settings, lambda *_: None, broken) == [None, None]
    off = settings.model_copy(update={"enable_free_i2v": False})
    assert i2v.animate_shots(*arguments, off, lambda *_: None, lambda _: pytest.fail("connected")) == [None, None]


# --- voices ---
def test_voices_are_downloaded_whole(settings):
    requests = []

    def handle(request):
        requests.append(str(request.url))
        if "rohan-medium.onnx" in str(request.url) and not str(request.url).endswith(".json"):
            return httpx.Response(200, content=b"half", headers={"content-length": "9"})
        return httpx.Response(200, content=b"{}")

    with pytest.raises(ffmpeg.MediaError, match="rohan"):
        voices.ensure_voices(settings, httpx.Client(transport=httpx.MockTransport(handle)))
    assert not (settings.voices_dir / "hi_IN-rohan-medium.onnx").exists()
    voices.ensure_voices(settings, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"{}"))))
    assert len(list(settings.voices_dir.glob("*.onnx"))) == 3 and len(list(settings.voices_dir.glob("*.json"))) == 3
    assert "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx" in requests


def test_roles_and_emotions_change_the_voice(settings, tmp_path, monkeypatch):
    configs = []

    def synthesize_wav(text, out, config):
        configs.append(config)
        out.setparams((1, 2, 22050, 0, "NONE", ""))
        tone = np.sin(2 * np.pi * 220 * np.arange(22050) / 22050)
        out.writeframes((tone * 20000).astype(np.int16).tobytes())

    monkeypatch.setattr(voices, "_voice", lambda path: SimpleNamespace(config=SimpleNamespace(length_scale=1.2), synthesize_wav=synthesize_wav))
    line = make_part().dialogue[0]
    peaks = []
    for role, emotion in (("narrator", "neutral"), ("villain", "angry"), ("elder", "sad")):
        target = tmp_path / f"{role}.wav"
        voices._speak(line.model_copy(update={"voice_role": role, "emotion": emotion}), target, settings)
        samples = voices.read_wav(target)[:, 0]
        assert len(samples) == pytest.approx(voices.RATE, rel=0.05)  # pitch changes, length does not
        peaks.append(np.abs(np.fft.rfft(samples)).argmax() * voices.RATE / len(samples))
    assert configs[0].length_scale == 1.2 and configs[2].length_scale > 1.3
    assert peaks[0] == pytest.approx(220, abs=3) and peaks[1] < 200 and peaks[2] < 200


def test_music_lifts_only_in_the_last_part():
    lines = [voices.Timing(0, 2), voices.Timing(2.2, 4)]
    assert voices.lift_time(make_part(part_number=1), lines) is None
    assert voices.lift_time(make_part(), lines) == 2.2
    dark, bright = (np.abs(np.fft.rfft(voices._pad(voices.RATE * 8, lift)[-voices.RATE * 4:, 0])) for lift in (None, 0.0))
    minor, major = round(174.61 * 4), round(185.0 * 4)
    assert dark[minor - 2: minor + 3].max() > 10 * dark[major - 2: major + 3].max()
    assert bright[major - 2: major + 3].max() > 10 * bright[minor - 2: minor + 3].max()
