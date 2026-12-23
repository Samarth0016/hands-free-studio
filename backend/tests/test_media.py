"""Run from backend/: python -m pytest tests/test_media.py. No network, keys or voice models needed; ffmpeg and Chromium are."""
import base64
import io
import json
import re
import shutil
import subprocess
import wave
from pathlib import Path

import httpx
import numpy as np
import parselmouth
import pytest
from app import example, sources, stock
from app.config import Settings
from app.media import align, captions, ffmpeg, files, mix, piper_voice, reel, sound, stage, voice

LINES = [(b.line, b.display) for b in example.SCRIPT.beats]


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", gemini_api_key="key", film_width=108, film_workers=2)


@pytest.fixture
def timeline() -> dict:
    return reel.timeline(LINES, example.WORDS, example.SECONDS, "@SochaKabhi3D")


# --- captions and timeline ---
def test_every_word_is_shown_when_it_is_spoken(timeline):
    words = [w for c in timeline["captions"] for w in c["words"]]
    assert " ".join(w["text"] for w in words) == " ".join(display for _, display in LINES)
    assert all(a["end"] <= b["start"] + 0.01 for a, b in zip(words, words[1:], strict=False))
    assert all(len(c["words"]) <= captions.MOST for c in timeline["captions"])
    assert all(a["end"] <= b["start"] + 0.01 for a, b in zip(timeline["captions"], timeline["captions"][1:], strict=False))


@pytest.mark.parametrize(("line", "display", "spoken"), [
    ("वज़न बाईस दशमलव नौ टन है", "Wazan 22.9 ton hai", (1, 3)),
    ("पानी एक सौ इक्कीस डिग्री पर", "Paani 121°C par", (1, 4)),
    ("करीब तीन लाख किलोमीटर", "Kareeb 3,00,000 kilometre", (1, 2))])
def test_numbers_stand_for_several_words(line, display, spoken):
    assert captions.pair(line.split(), display.split())[1] == spoken


def test_other_words_on_the_screen_are_noticed():
    assert not any(captions.differ(line, display) for line, display in LINES)
    assert all(captions.differ(line, display) for (line, _), (_, display) in zip(LINES, LINES[1:], strict=False))
    assert captions.differ("सस्ता जुगाड़?", "") and captions.differ("ये बहुत गरम होता है", "This gets very hot")


def test_scenes_follow_each_other_on_whole_frames(timeline):
    beats = timeline["beats"]
    assert beats[0]["start"] == 0 and all(a["end"] == b["start"] for a, b in zip(beats, beats[1:], strict=False))
    assert all(abs(b["end"] * 30 - round(b["end"] * 30)) < 0.01 for b in beats)
    pieces = stage.pieces(timeline)
    assert pieces[0].first == 0 and pieces[-1].last == round(timeline["duration"] * 30)
    assert all(a.last == b.first for a, b in zip(pieces, pieces[1:], strict=False)) and max(p.last - p.first for p in pieces) <= 120


def test_a_lost_scene_goes_to_its_neighbour(timeline):
    beats = timeline["beats"]
    shorter, kept = reel.without(timeline, {0, 3})
    assert kept == [1, 2, 4, 5, 6, 7] and shorter["beats"][0] == {"start": 0, "end": beats[1]["end"]}
    assert shorter["beats"][1]["end"] == beats[4]["start"] and shorter["duration"] == timeline["duration"]
    with pytest.raises(ffmpeg.MediaError):
        reel.without(timeline, set(range(8)))


# --- the stage ---
def test_the_guide_is_complete():
    text = stage.guide(list(zip([d for _, d in LINES], example.SCENES, strict=True)), example.BUILT, "- `rail-switch`: points", {"car"})
    assert "{{" not in text and "- `rail-switch`: points" in text and "`P.car(" not in text and "`P.elephant(" in text
    assert "`whoosh thud" in text and example.SCENES[7] in text and example.BUILT["wheelset"] in text


@pytest.mark.parametrize(("code", "word"), [
    ("fetch('http://x')", "fetch"), ("const d = window.top", "window"), ("setTimeout(() => 1, 2)", "setTimeout"), ("b.title('window') // fetch", ""),
    ("const o = { location: 1 }", "")])
def test_scenes_can_not_reach_out(code, word):
    assert stage.forbidden(code) == word


def test_things_are_known_by_their_exact_names():
    things = [stage.Thing("car"), stage.Thing("car-park", code="K.group(P.model(`car`))"), stage.Thing("bus", code="P.model('car-park')")]
    assert [t.id for t in stage.used_in("P.model('car-wash', {}) // car", things)] == []
    assert [t.id for t in stage.used_in("P.model(\"bus\")", things)] == ["bus", "car-park", "car"]


browser_needed = pytest.mark.skipif(not any(map(shutil.which, ("chromium", "google-chrome", "chromium-browser", "chrome"))), reason="needs Chromium")


@browser_needed
def test_a_renderer_that_does_not_work_is_not_used(tmp_path, monkeypatch):
    (tmp_path / "lvp_icd.json").write_text("{}")
    monkeypatch.setattr(stage, "DRIVERS", tmp_path)
    assert stage.renderer.__wrapped__() == (stage.BUILT_IN, {})


@browser_needed
def test_a_look_at_the_scenes(timeline):
    scenes = {0: "const o = b.add(P.elephant())\nb.camera({ on: o })\nb.sound('thud', 1)", 1: "b.add(P.elephant())\nnothing.here()", 2: "b.add(", 3: "fetch('x')",
              4: "b.when('unknownword'); b.add(K.box(1, 1, 1, K.mat('steel')))", 5: "b.add(P.track({ length: 20 }))"}
    checks = stage.check(timeline, scenes, list(scenes), width=108)
    assert not checks[0].error and len(checks[0].stills) == 3 and checks[0].stills[0].image.startswith(b"\xff\xd8") and checks[0].sounds[0]["name"] == "thud"
    assert "nothing is not defined" in checks[1].error and checks[1].line == 2
    assert "SyntaxError" in checks[2].error and "`fetch` is not allowed" in checks[3].error
    assert not checks[4].error and "unknownword" in checks[4].notes[0]
    assert "not a number" in checks[5].error


THINGS = [
    stage.Thing("elephant", example.MODEL_FILE, how={"height": 3}),
    stage.Thing("pump", code="const g = K.group(K.cylinder(0.05, 1, 'iron', [5, 2, 0])); const h = K.bar([5, 2.4, 0], [5, 2, 0.6], 0.02, 'iron'); g.add(h); g.handle = h; return g"),
    stage.Thing("broken", code="const g = K.group()\nreturn nothing"), stage.Thing("unread", code="return K.group("), stage.Thing("rude", code="fetch('x')")]


@browser_needed
def test_scenes_use_models_and_built_things(timeline):
    scenes = {
        0: "const e = b.add(P.model('elephant', { turn: 180 })), { min, max } = new THREE.Box3().setFromObject(e, true)\n"
           "if (Math.abs(max.y - 3) > 0.01 || Math.abs(min.y) > 0.01) throw new Error('size')\nb.play(e)",
        1: "const p = b.add(P.model('pump')); if (!p.handle) throw new Error('no handle')\nb.spin(p.handle); K.xray(p); K.paint(p, 'gold')",
        2: "b.add(P.model('broken'))", 3: "b.add(P.model('unread'))", 4: "b.add(P.model('rude'))", 5: "b.add(P.model('zebra'))"}
    checks = stage.check(timeline, scenes, list(scenes), THINGS, width=108)
    assert not checks[0].error and checks[0].used == {"elephant": {"turn": 180}} and "no clips of its own" in checks[0].notes[0]
    assert not checks[1].error and "in the code of 'broken': ReferenceError" in checks[2].error and checks[2].line == 2
    assert "SyntaxError" in checks[3].error and "`fetch` is not allowed" in checks[4].error and "This reel has: elephant, pump" in checks[5].error


@browser_needed
def test_things_that_are_always_there(timeline):
    things = [stage.Thing("cow", example.MODEL_FILE, how={"length": 4, "turn": 90}, always=True), stage.Thing("ghost", Path("/nowhere.glb"), always=True),
              stage.Thing("herd", code="return K.group(K.put(P.model('cow'), [0, 0, 0]), K.put(P.model('cow'), [0, 0, 9]))"),
              stage.Thing("lid", code="const g = K.group(K.box(1, 1, 1, 'iron')); g.moves = { push: { seconds: 2, at: (p) => { g.children[0].position.y = p } } }; return g", always=True)]
    size = "{ min, max } = new THREE.Box3().setFromObject(o, true), s = max.clone().sub(min)\n"
    scenes = {
        0: f"const o = b.add(P.model('cow')), {size}if (Math.abs(s.z - 4) > 0.01 || Math.abs(min.y) > 0.01) throw new Error(s.toArray())",
        1: f"const o = b.add(P.model('cow', {{ turn: 90 }})), {size}if (Math.abs(s.x - 4) > 0.01) throw new Error(s.toArray())",
        2: f"const o = b.add(P.model('herd')), {size}if (Math.abs(s.z - 13) > 0.01) throw new Error(s.toArray())",
        3: "const l = b.add(P.model('lid')), y = () => l.children[0].children[0].children[0].position.y; b.play(l, { clip: 'push', from: 0.5 })\n"
           "b.tick((t) => { if (t > 2.6 && Math.abs(y() - 1) > 0.01) throw new Error('shut') })",
        4: "b.add(P.model('ghost'))", 5: "b.add(P.model(['c', 'ow'].join('')))"}
    checks = stage.check(timeline, scenes, list(scenes), things, width=108)
    assert not any(checks[i].error for i in range(4)), [c.error for c in checks.values()]
    assert set(checks[2].used) == {"herd", "cow"} and not checks[3].notes
    assert "could not be downloaded" in checks[4].error and "plain text" in checks[5].error


@browser_needed
def test_every_thing_of_the_starter_set_can_be_shown():
    built = [stage.Thing(t.id, code=t.code, always=True) for t in stock.things() if t.code]
    for name, found in stage.portraits(built, size=48).items():
        assert not found.error and found.image and found.triangles < 300_000, f"{name}: {found.error} {found.triangles}"


@browser_needed
def test_portraits():
    found = stage.portraits(THINGS[:3], size=64)
    assert found["elephant"].size == pytest.approx([2.9, 3, 5.82], abs=0.01) and found["elephant"].image.startswith(b"\xff\xd8") and not found["elephant"].clips
    assert found["pump"].parts == ["handle"] and found["pump"].size[1] == pytest.approx(1, abs=0.01) and "nothing is not defined" in found["broken"].error


@browser_needed
def test_a_scene_that_never_ends_is_reported(timeline):
    checks = stage.check(timeline, {0: "while (true) {}", 1: "b.add(P.elephant())"}, [0, 1], width=108, patience=12)
    assert "never ends" in checks[0].error and not checks[1].error


@browser_needed
def test_a_reel_from_voice_to_video(tmp_path, settings):
    spoken = tmp_path / "voice.wav"
    ffmpeg.run(["-i", str(example.VOICE), "-t", "5.6", str(spoken)], 60)
    short = reel.timeline(LINES[:2], example.WORDS[:2], 5.6, "@SochaKabhi3D")
    seen = []
    scenes = {0: "const o = b.add(P.elephant())\nb.camera({ on: o })", 1: "b.add(K.ball(1, K.mat('steel')))"}
    clips = stage.film(short, scenes, [], tmp_path, settings, seen.append)
    assert seen[0] == [0, 0] and sum(seen[-1]) == 168
    video, poster = tmp_path / "reel.mp4", tmp_path / "reel.jpg"
    assert reel.finish(short, clips, [[{"name": "thud", "at": 1, "seconds": 0, "level": 1, "pan": 0}], []], spoken, "curious", tmp_path, video, poster, settings) == pytest.approx(5.6, abs=0.05)
    assert ffmpeg.stream(ffmpeg.probe(video, 30), "video")["nb_frames"] == "168" and poster.stat().st_size > 2000
    again = []
    stage.film(short, scenes, [], tmp_path, settings, again.append)
    assert again == [seen[-1], seen[-1]]  # nothing is filmed twice


# --- sound ---
def test_every_sound_and_mood_can_be_made():
    for name in sound.SOUNDS:
        assert 0.01 < np.abs(sound.make(name, 1.0, 3)).max() <= 1.5, name
    for mood in sound.MOODS:
        assert sound.music(3, mood, 1).shape[0] == 2


def test_the_soundtrack_is_as_loud_as_youtube_plays(tmp_path, settings):
    target = tmp_path / "sound.wav"
    beats = [{"start": 0, "end": 3.43}, {"start": 3.43, "end": 9.9871}]
    mix.soundtrack(example.VOICE, beats, [[], [{"name": "nonsense", "at": 0, "seconds": 0, "level": 1, "pan": 0}]], "tense", target, settings)
    heard = ffmpeg.run(["-i", str(target), "-af", "ebur128", "-f", "null", "-"], 60, loglevel="info")
    assert abs(float(re.findall(r"I:\s+(-[\d.]+) LUFS", heard)[-1]) + 14) < 1


# --- the narrator ---
def wav(seconds=4.0, rate=24000) -> str:
    out = io.BytesIO()
    with wave.open(out, "wb") as target:
        target.setparams((1, 2, rate, 0, "NONE", ""))
        target.writeframes((np.sin(np.arange(int(rate * seconds)) / 20) * 9000).astype(np.int16).tobytes())
    return base64.b64encode(out.getvalue()).decode()


@pytest.fixture
def read(tmp_path, monkeypatch, settings):
    """Reads two lines with a stand-in for Google. good says which readings follow the script."""
    said, waits = [], []

    def run(answers, good=(True,)):
        fits = iter([*good, *[True] * 5])
        monkeypatch.setattr(piper_voice, "ensure", lambda _: None)
        monkeypatch.setattr(piper_voice, "tell", lambda line, _: np.ones(piper_voice.RATE) * 0.5)
        monkeypatch.setattr(align, "align", lambda *_: align.Alignment([[(0.5, 1.0)], [(1.2, 2.0)]], [2.8, 2.9], [1.0, 1.0 if next(fits) else 0.3]))
        client = httpx.Client(transport=httpx.MockTransport(lambda request: said.append(json.loads(request.content)) or answers[min(len(said), len(answers)) - 1]))
        events = []
        found = voice.narrate(["एक?", "दो."], tmp_path / "run", settings, lambda *e: events.append(e), client, waits.append)
        return found, said, waits, events
    return run


def good_answer() -> httpx.Response:
    return httpx.Response(200, json={"output": [{"content": [{"type": "audio", "data": wav()}]}]})


def test_gemini_reads_the_whole_script_at_once(read, settings):
    found, said, _, events = read([good_answer()])
    assert len(said) == 1 and said[0]["input"][0]["content"][0]["text"] == "एक?\nदो." and said[0]["generation_config"]["speech_config"] == [{"voice": "Charon"}]
    assert found.words[0][0] == (0.12, 0.62) and found.duration == pytest.approx(2.0 - 0.38 + 0.7, abs=0.01)  # silence around it is cut
    assert found.speaker.startswith("Charon") and not events
    assert len(read([good_answer()])[1]) == 1  # the second time the file is used


def test_a_reading_that_leaves_the_script_is_not_used(read):
    found, said, _, events = read([good_answer()], good=(False, True))
    assert [s["model"] for s in said] == ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"] and "left the script in line 2" in events[0][2]
    assert "lite" in found.speaker


@pytest.mark.parametrize(("status", "text", "calls", "waits"), [(503, "high demand", 6, [10, 30, 10, 30]), (429, "PerDay", 2, []), (400, "x", 2, [])])
def test_piper_takes_over(read, status, text, calls, waits):
    found, said, waited, events = read([httpx.Response(status, text=text)])
    assert found.speaker == "Piper" and len(said) == calls and waited == waits and [e[1] for e in events] == ["warn", "warn", "working"]


def test_words_are_found_in_another_reading(monkeypatch, settings):
    """The same three sounds, once as the ruler and once slower and later."""
    def reading(length, lead):
        rate, rng = align.RATE, np.random.default_rng(1)
        pieces = [np.zeros(int(lead * rate))]
        for low in (300, 1500, 4000):
            t = np.arange(int(length * rate)) / rate
            pieces += [sum(np.sin(2 * np.pi * (low + 90 * k) * t + k) for k in range(4)) * 0.1 + rng.normal(0, 0.002, len(t)), rng.normal(0, 0.0005, int(0.2 * rate))]
        return np.concatenate(pieces)

    monkeypatch.setattr(piper_voice, "read_with_times", lambda *_: (reading(0.5, 0.1), align.RATE, [[(0.1, 0.6), (0.8, 1.3)], [(1.5, 2.0)]]))
    found = align.align(reading(0.8, 0.5), align.RATE, ["क ख", "ग"], settings)
    assert np.allclose(np.ravel([*found.words[0], *found.words[1]]), [0.5, 1.3, 1.5, 2.3, 2.5, 3.3], atol=0.06)
    assert found.pace[1] == pytest.approx(1.6, abs=0.1)


# --- Piper ---
def test_the_voice_is_downloaded_whole(settings):
    requests = []

    def handle(request):
        requests.append(str(request.url))
        half = request.url.path.endswith(".onnx")
        return httpx.Response(200, content=b"half" if half else b"{}", headers={"content-length": "9"} if half else {})

    with pytest.raises(ffmpeg.MediaError, match="pratham-medium.onnx"):
        piper_voice.ensure(settings, httpx.Client(transport=httpx.MockTransport(handle)))
    assert not (settings.voices_dir / piper_voice.MODEL).exists() and not piper_voice.ready(settings)
    piper_voice.ensure(settings, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"{}"))))
    assert piper_voice.ready(settings) and all(piper_voice.REVISION in url for url in requests)


def spoken(monkeypatch, settings, line):
    """A stand-in for Piper: a buzz whose pitch waves around 130 Hz, with a silence in the middle."""
    def read(*_):
        t = np.arange(int(piper_voice.RATE * 0.8)) / piper_voice.RATE
        phase = 2 * np.pi * np.cumsum(130 * 2 ** (2 * np.sin(2 * np.pi * 1.5 * t) / 12)) / piper_voice.RATE
        buzz = sum(np.sin(n * phase) / n for n in range(1, 20)) * np.minimum(1, np.minimum(t, t[::-1]) / 0.03) * 0.2
        return np.concatenate([buzz, np.zeros(int(piper_voice.RATE * 0.3)), buzz])

    monkeypatch.setattr(piper_voice, "_read", read)
    samples = piper_voice.tell(line, settings)
    heard = parselmouth.Sound(samples, piper_voice.RATE).to_pitch(pitch_floor=65, pitch_ceiling=420).selected_array["frequency"]
    return samples, heard


def test_the_end_of_a_line_gives_it_its_feeling(monkeypatch, settings):
    plain, loud = (spoken(monkeypatch, settings, line) for line in ("ये है.", "कमाल!"))
    assert len(loud[0]) < len(plain[0])  # shorter pauses
    middle = [12 * np.log2(np.median(h[h > 0])) for _, h in (plain, loud)]
    assert middle[1] > middle[0] + 1


@pytest.mark.parametrize("line", ["क्यों?", "कमाल!", "ये है."])
def test_no_feeling_makes_the_voice_crack(monkeypatch, settings, line):
    """Cracks are sudden jumps in the melody, or samples that clip."""
    samples, heard = spoken(monkeypatch, settings, line)
    assert np.abs(samples).max() == pytest.approx(0.95)
    together = (heard[:-1] > 0) & (heard[1:] > 0)
    assert together.sum() > 100 and np.abs(12 * np.log2(heard[1:][together] / heard[:-1][together])).max() < 2


# --- Wikipedia ---
def test_the_best_part_of_an_article_is_found():
    long = "Something else that has nothing to do with it, told at some length. " * 40

    def answer(request):
        query = request.url.params
        assert request.headers["user-agent"] == "shorts-swarm/1.0"
        if query.get("list") == "search":
            return httpx.Response(200, json={"query": {"search": [{"title": "Track ballast"}, {"title": "Empty"}]}})
        text = "" if query["titles"] == "Empty" else (
            f"Ballast is the material which forms the trackbed of a railway line everywhere.\n{long}\n{long}\nSharp stones interlock, so the ballast carries the load of the train."
            "\n== References ==\nSharp stones interlock and carry the load of the train, says a book that is only listed here.")
        return httpx.Response(200, json={"query": {"pages": [{"title": query["titles"], "extract": text}]}})

    client = httpx.Client(transport=httpx.MockTransport(answer), headers={"User-Agent": "shorts-swarm/1.0"})
    found = sources.look_up("railway ballast", "Sharp stones interlock and carry the load", client)
    assert [f["title"] for f in found] == ["Track ballast"] and found[0]["url"].endswith("/Track_ballast")
    assert found[0]["text"].startswith("Ballast is the material") and "Sharp stones interlock, so" in found[0]["text"] and "says a book" not in found[0]["text"]
    assert len(found[0]["text"]) <= sources.LONGEST + 5


@pytest.mark.parametrize("answer", [httpx.Response(403), httpx.Response(200, text="<html>"), httpx.Response(200, json={"error": "x"})])
def test_a_run_goes_on_without_wikipedia(answer):
    assert sources.look_up("x", "y", httpx.Client(transport=httpx.MockTransport(lambda _: answer))) == []


# --- files and ffmpeg ---
def test_a_file_is_only_reused_with_the_same_inputs(tmp_path):
    path = tmp_path / "a.txt"
    with files.replacing(path, files.key_of(1)) as temp:
        temp.write_text("x")
    assert files.is_current(path, files.key_of(1)) and not files.is_current(path, files.key_of(2))
    with pytest.raises(ZeroDivisionError), files.replacing(path, "new"):
        1 / 0  # noqa: B018
    assert path.read_text() == "x" and list(tmp_path.glob(".tmp*")) == []


def test_ffmpeg_errors_show_the_reason():
    with pytest.raises(ffmpeg.MediaError, match="No such file"):
        ffmpeg.run(["-i", "/nope.mp4", "-f", "null", "-"], 10)
    assert subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
