"""Films the reel. A headless Chromium draws every scene in 3D, and this module gives it the script and takes the pictures.

The scenes are code written by an agent, so the browser is kept in a box: it has no network, and its page may only talk to the small
server below, which hands out the toolbox and nothing else.
"""
import base64
import contextlib
import functools
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Sequence, Set
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..config import Settings
from . import files
from .ffmpeg import MediaError
from .sound import SOUNDS

HERE = Path(__file__).parent.parent / "stage"
FPS = 30
HOW = ("height", "width", "length", "size", "turn")  # what P.model can be told
KINDS = {".js": "text/javascript", ".html": "text/html; charset=utf-8", ".ttf": "font/ttf"}
RULES = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; font-src 'self'; connect-src 'self' blob:; img-src 'self' data: blob:"
FLAGS = (
    "--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
    "--disable-component-update", "--disable-sync", "--mute-audio", "--hide-scrollbars", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
    "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
    # The page is never on a screen, and must not be slowed down for that.
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
)
# Two ways to draw 3D without a graphics card. Mesa gives the same pictures about five times faster than the renderer inside Chromium.
MESA = (
    "--use-angle=vulkan", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-accelerated-2d-canvas", "--disable-gpu-watchdog",
    # Chromium's list of driver bugs switches this on for Mesa, and with it WebGL 2 is gone.
    "--disable_texture_storage=0",
)
BUILT_IN = ("--use-gl=angle", "--use-angle=swiftshader")
DRIVERS = Path("/usr/share/vulkan/icd.d")
WHO_DRAWS = (
    "data:text/html,<p></p><script>const gl = document.createElement('canvas').getContext('webgl2');"
    "document.querySelector('p').textContent = gl ? gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL) : 'nobody'</script>")
# The scene code gets the toolbox handed in. It never needs any of these.
FORBIDDEN = re.compile(
    r"\b(import|fetch|XMLHttpRequest|WebSocket|eval|Function|document|window|globalThis|self|location|navigator|localStorage|"
    r"setTimeout|setInterval|requestAnimationFrame)\b(?!\s*:)")


@dataclass(frozen=True)
class Thing:
    """What the scenes get by name with P.model: a 3D model in a file, or the code that builds it."""
    id: str
    path: Path | None = None
    code: str = ""
    how: dict = field(default_factory=dict)  # its size and turn, unless a scene says otherwise
    always: bool = False  # it belongs to the starter set


@dataclass
class Portrait:
    """What a thing looks like from the front and from its right side, or why it can't be shown."""
    id: str
    error: str = ""
    image: bytes = b""
    size: list[float] = field(default_factory=list)  # width, height and length
    triangles: int = 0
    clips: list[dict] = field(default_factory=list)  # the movements that come with it
    parts: list[str] = field(default_factory=list)  # the parts that its code gives names to


@dataclass
class Still:
    seconds: float
    image: bytes
    notes: list[str]
    light: float


@dataclass
class Check:
    """What one beat looks like, or why it can't be shown."""
    beat: int
    error: str = ""
    line: int = 0
    notes: list[str] = field(default_factory=list)
    stills: list[Still] = field(default_factory=list)
    sounds: list[dict] = field(default_factory=list)
    used: dict[str, dict] = field(default_factory=dict)  # the things by name, with the size and turn they were given
    ms: int = 0  # to draw one frame at the size of the check


@dataclass(frozen=True)
class Piece:
    beat: int
    first: int  # frames of the whole reel
    last: int


def _named(text: str) -> str:
    """'car({ color }) 4.2 m long' as a line of the list, with the call set apart from what is said about it."""
    depth = 0
    for i, letter in enumerate(text):
        depth += (letter == "(") - (letter == ")")
        if letter == ")" and not depth:
            return f"- `P.{text[:i + 1]}`{text[i + 1:]}"
    return f"- `P.{text}`"


def guide(example: list[tuple[str, str]], built: dict[str, str], starter: str, replaced: Set[str]) -> str:
    """How to write a scene, with an example of spoken lines and their scenes. starter lists the things that are always there, and replaced the
    simple shapes of the toolbox that nobody needs next to them. The other lists come from the toolbox itself, so they are never out of date."""
    things = [_named(t) for t in re.findall(r"/\*\* (.+?) \*/\nexport", (HERE / "props.js").read_text(encoding="utf-8")) if re.match(r"\w+", t)[0] not in replaced]
    looks = re.findall(r"(\w+): \['#", (HERE / "kit.js").read_text(encoding="utf-8").split("const LOOKS = {")[1].split("\n}")[0])
    scenes = "\n\n".join([*(f"Built, `{name}`:\n```js\n{code}\n```" for name, code in built.items()),
                           *(f"Beat {n}: “{line}”\n```js\n{code}\n```" for n, (line, code) in enumerate(example, 1))])
    text = (HERE / "guide.md").read_text(encoding="utf-8")
    for name, value in (("starter", starter), ("things", "\n".join(things)), ("looks", f"`{' '.join(looks)}`"), ("sounds", f"`{' '.join(SOUNDS)}`"), ("example", scenes)):
        text = text.replace("{{" + name + "}}", value)
    return text


def wrap(code: str) -> str:
    # The code starts on line 1, so an error names the line the agent wrote.
    return "export default function (b, K, P, THREE) { " + code + "\n}\n"


def wrap_thing(code: str) -> str:
    return "export default (K, P, THREE) => { " + code + "\n}\n"


def forbidden(code: str) -> str:
    """The first word in the code that has no place in a scene, comments and texts left out."""
    bare = re.sub(r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"", "", code, flags=re.S)
    found = FORBIDDEN.search(bare)
    return found[1] if found else ""


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: "_Server"

    def log_message(self, *_: object) -> None:
        pass

    def _answer(self, status: int, body: bytes = b"", kind: str = "text/plain") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", RULES)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        name = self.path.split("?")[0].lstrip("/")
        beat = re.fullmatch(r"beats/(\d+)\.js", name)
        if name == "reel.json":
            return self._answer(200, self.server.reel, "application/json")
        if beat and int(beat[1]) in self.server.scenes:
            return self._answer(200, wrap(self.server.scenes[int(beat[1])]).encode(), KINDS[".js"])
        if name == "models.json":
            return self._answer(200, json.dumps({t.id: {"made": bool(t.code), "always": t.always, **t.how} for t in self.server.things.values()}).encode(), "application/json")
        if thing := self.server.things.get(Path(name).stem):
            if name == f"made/{thing.id}.js" and thing.code:
                return self._answer(200, wrap_thing(thing.code).encode(), KINDS[".js"])
            if name == f"models/{thing.id}.glb" and thing.path and thing.path.is_file():
                return self._answer(200, thing.path.read_bytes(), "model/gltf-binary")
        path = (HERE / name).resolve()
        if path.is_relative_to(HERE) and path.is_file() and path.suffix in KINDS:
            return self._answer(200, path.read_bytes(), KINDS[path.suffix])
        self._answer(404)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.inbox.put((self.path.lstrip("/"), body))
        self._answer(204)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, reel: dict, scenes: dict[int, str], things: Sequence[Thing]):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.reel, self.scenes, self.things = json.dumps(reel, ensure_ascii=False).encode(), scenes, {t.id: t for t in things}
        self.inbox: queue.Queue[tuple[str, bytes]] = queue.Queue(maxsize=8)  # when it is full the page waits

    def handle_error(self, *_: object) -> None:  # the browser is closed in the middle of a request
        pass


def browser() -> str:
    for name in ("chromium", "google-chrome", "chromium-browser", "chrome"):
        if path := shutil.which(name):
            return path
    raise MediaError("Chromium is not installed")


@functools.cache
def renderer() -> tuple[tuple[str, ...], dict[str, str]]:
    """The flags and the environment of the fastest renderer that works on this computer."""
    for driver in DRIVERS.glob("lvp_icd*.json"):
        # The browsers share the shaders that one of them has compiled, so they start in half the time.
        env = {"VK_DRIVER_FILES": str(driver), "MESA_SHADER_CACHE_DIR": f"{tempfile.gettempdir()}/stage-shaders"}
        with tempfile.TemporaryDirectory(prefix="stage-", ignore_cleanup_errors=True) as home, contextlib.suppress(subprocess.SubprocessError):
            page = subprocess.run([browser(), *FLAGS, *MESA, f"--user-data-dir={home}", "--dump-dom", WHO_DRAWS], capture_output=True, text=True,
                                  timeout=30, env={**os.environ, **env, "HOME": home}).stdout
            if "llvmpipe" in page:
                return MESA, env
    return BUILT_IN, {}


@contextlib.contextmanager
def _page(reel: dict, scenes: dict[int, str], things: Sequence[Thing], query: str, patience: float, alone: bool) -> Iterator[Iterator[tuple[str, bytes]]]:
    """Open the stage and yield what it sends, until it is done. patience is the longest silence in seconds."""
    server = _Server(reel, scenes, things)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    home = tempfile.mkdtemp(prefix="stage-")
    url = f"http://127.0.0.1:{server.server_address[1]}/page.html?{query}"
    flags, env = renderer()
    if not alone:  # several browsers are a third faster when each of them draws on one core
        env = {**env, "LP_NUM_THREADS": "1"}
    process = subprocess.Popen([browser(), *FLAGS, *flags, f"--user-data-dir={home}", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               stdin=subprocess.DEVNULL, start_new_session=True, env={**os.environ, **env, "HOME": home})

    def messages() -> Iterator[tuple[str, bytes]]:
        heard = time.monotonic()
        while True:
            try:
                kind, body = server.inbox.get(timeout=1)
            except queue.Empty:
                if process.poll() is not None:
                    raise MediaError(f"The 3D browser stopped with code {process.returncode}") from None
                if time.monotonic() - heard > patience:
                    raise MediaError(f"The 3D browser said nothing for {patience:.0f} seconds") from None
                continue
            heard = time.monotonic()
            if kind == "done":
                return
            if kind == "broken":
                raise MediaError(f"The 3D scene broke: {json.loads(body)['error'][:300]}")
            yield kind, body

    try:
        yield messages()
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        server.shutdown()
        server.server_close()
        shutil.rmtree(home, ignore_errors=True)


def used_in(code: str, things: Sequence[Thing]) -> list[Thing]:
    """The things whose names stand in the code, and those that they are built with."""
    known, found, todo = {t.id: t for t in things}, {}, [code]
    while todo:
        for name in re.findall(r"""(?<=['"`])[a-z0-9-]+(?=['"`])""", todo.pop()):
            if name in known and name not in found:
                found[name] = known[name]
                todo.append(known[name].code)
    return list(found.values())


def _spread(jobs: list, one: Callable[[list, bool], dict]) -> dict:
    """Share the jobs out to as many browsers as the computer can run."""
    renderer()  # found once, before several browsers start
    lanes, found = [lane for i in range(workers()) if (lane := jobs[i::workers()])], {}
    with ThreadPoolExecutor(max(1, len(lanes))) as pool:
        for some in pool.map(lambda lane: one(lane, len(lanes) == 1), lanes):
            found |= some
    return found


def check(reel: dict, scenes: dict[int, str], beats: list[int], things: Sequence[Thing] = (), width: int = 405, patience: float = 90) -> dict[int, Check]:
    """Build the given beats and take a few stills of each."""
    found: dict[int, Check] = {}
    for beat in beats:
        if word := next(filter(None, map(forbidden, [scenes[beat], *(t.code for t in used_in(scenes[beat], things))])), ""):
            found[beat] = Check(beat, error=f"`{word}` is not allowed in a scene. Use only b, K, P and THREE")
    found |= _spread([b for b in beats if b not in found], lambda some, alone: _check(reel, scenes, some, things, width, patience, alone))
    for beat, seen in found.items():  # a name that another scene has loaded would be missing when this one is filmed on its own
        if hidden := set(seen.used) - {t.id for t in used_in(scenes[beat], things)}:
            found[beat] = Check(beat, error=f"write the name '{min(hidden)}' as a plain text in the code, so that it can be loaded")
    return found


def portraits(things: Sequence[Thing], also: Sequence[Thing] = (), size: int = 300, patience: float = 60) -> dict[str, Portrait]:
    """A picture of each thing, seen from the front and from its right side. They may be built with the things in `also`."""
    def some(ids: list[str], alone: bool) -> dict[str, Portrait]:
        found: dict[str, Portrait] = {}
        while left := [i for i in ids if i not in found]:
            current = left[0]
            try:
                with _page({"beats": [], "captions": []}, {}, [*also, *things], f"mode=portrait&width={size}&models={','.join(left)}", patience, alone) as messages:
                    for kind, body in messages:
                        data = json.loads(body)
                        current = data["id"]
                        if kind == "found":
                            found[current] = Portrait(**data | {"image": base64.b64decode(data.get("image", ""))})
                if left[0] not in found:
                    raise MediaError("The 3D browser showed nothing")
            except MediaError as error:
                if current in found:
                    raise
                found[current] = Portrait(current, error=str(error))
        return found

    return _spread([t.id for t in things], some)


def _check(reel: dict, scenes: dict[int, str], beats: list[int], things: Sequence[Thing], width: int, patience: float, alone: bool) -> dict[int, Check]:
    """One browser. A beat that hangs it is reported, and a new browser goes on with the others."""
    found: dict[int, Check] = {}
    while left := [b for b in beats if b not in found]:
        current = left[0]
        try:
            with _page(reel, scenes, things, f"mode=check&width={width}&beats={','.join(map(str, left))}", patience, alone) as messages:
                for kind, body in messages:
                    data = json.loads(body)
                    current = data["beat"]
                    if kind != "found":
                        continue
                    found[current] = Check(
                        current, data.get("error", ""), data.get("line", 0), data["notes"],
                        [Still(s["t"], base64.b64decode(s["image"]), s["notes"], s["light"]) for s in data["stills"]], data["sounds"],
                        data["used"], data.get("ms", 0))
            if left[0] not in found:
                raise MediaError("The 3D browser showed nothing")
        except MediaError as error:
            if current in found:
                raise
            found[current] = Check(current, error=f"{error}. The scene is probably far too heavy, or it never ends")
    return found


def workers() -> int:
    """How many browsers this computer can run next to each other. Each one needs a little less than a gigabyte."""
    free = 4.0
    with contextlib.suppress(OSError, IndexError, ValueError):
        free = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) / 1e6
    return max(1, min(os.cpu_count() or 1, int(free / 0.9), 8))


def _film(reel: dict, scenes: dict[int, str], things: Sequence[Thing], piece: Piece, target: Path, settings: Settings, alone: bool, seen: Callable[[], None]) -> None:
    """Every frame of one piece of a beat, as a silent video."""
    args = [
        "ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-vf", "scale=1080:1920:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
        "-threads", "2", "-g", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-video_track_timescale", "15360", str(target),
    ]
    encoder = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    frames, wanted = 0, piece.last - piece.first
    try:
        with _page(reel, scenes, things, f"mode=film&width={settings.film_width}&beats={piece.beat}&from={piece.first}&to={piece.last}", 180, alone) as messages:
            for kind, body in messages:
                if kind == "frame":
                    encoder.stdin.write(body)
                    frames += 1
                    seen()
        _, errors = encoder.communicate(timeout=settings.ffmpeg_timeout_seconds)
    except BrokenPipeError as error:
        raise MediaError(f"ffmpeg stopped: {encoder.stderr.read().decode()[-300:]}") from error
    finally:
        if encoder.poll() is None:
            encoder.kill()
            encoder.wait()
    if encoder.returncode or frames != wanted:
        raise MediaError(f"Filming scene {piece.beat + 1} gave {frames} of {wanted} frames. {errors.decode()[-300:]}")


def pieces(reel: dict) -> list[Piece]:
    """Long scenes are filmed in several pieces, so that every core stays busy until the end."""
    found = []
    for beat, times in enumerate(reel["beats"]):
        first, last = (round(times[k] * FPS) for k in ("start", "end"))
        count = max(1, round((last - first) / 80))
        edges = [first + (last - first) * i // count for i in range(count + 1)]
        found += [Piece(beat, a, b) for a, b in zip(edges, edges[1:], strict=False)]
    return found


def film(reel: dict, scenes: dict[int, str], things: Sequence[Thing], folder: Path, settings: Settings, progress: Callable[[list[int]], None]) -> list[Path]:
    """Film the whole reel. Gives silent videos that only have to be joined. Pieces of an earlier try are used again.
    progress hears every few seconds how many frames of each scene there are."""
    todo, clips, keys = pieces(reel), [], []
    for piece in todo:
        clips.append(folder / f"film_{piece.beat}_{piece.first}.mp4")
        keys.append(files.key_of(reel, scenes[piece.beat], used_in(scenes[piece.beat], things), piece.first, piece.last, settings.film_width))
    left = [i for i in range(len(todo)) if not files.is_current(clips[i], keys[i])]
    filmed, told, lock = [0] * len(reel["beats"]), 0.0, threading.Lock()
    for i in set(range(len(todo))) - set(left):
        filmed[todo[i].beat] += todo[i].last - todo[i].first
    progress(list(filmed))

    def one(i: int) -> None:
        def seen() -> None:
            nonlocal told
            with lock:
                filmed[todo[i].beat] += 1
                if time.monotonic() - told > 2:
                    told = time.monotonic()
                    progress(list(filmed))

        with files.replacing(clips[i], keys[i]) as temp:
            _film(reel, scenes, things, todo[i], temp, settings, crew == 1, seen)

    renderer()  # found once, before several browsers start
    crew = settings.film_workers or workers()
    with ThreadPoolExecutor(crew) as pool:
        jobs = [pool.submit(one, i) for i in left]
        try:
            for job in as_completed(jobs):
                job.result()
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    progress(list(filmed))
    return clips
