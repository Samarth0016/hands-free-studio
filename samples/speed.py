"""Which number of browsers and drawing threads films fastest on this computer? Run inside the backend container; it writes nothing and uses no keys.
docker compose exec -T backend python - < samples/speed.py"""
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/srv")
from app import example  # noqa: E402
from app.media import reel, stage  # noqa: E402

WINDOW = float(os.environ.get("WINDOW", 12))
timeline = reel.timeline([(b.line, b.display) for b in example.SCRIPT.beats], example.WORDS, example.SECONDS, "@SochaKabhi3D")
scenes = dict(enumerate(example.SCENES))
flags, env = stage.renderer()
print(os.cpu_count(), "cores, the app would use", stage.workers(), "browsers,", "Mesa" if flags == stage.MESA else "built-in renderer", flush=True)


def measure(browsers: int, threads: int | None) -> None:
    if threads:
        os.environ["LP_NUM_THREADS"] = str(threads)
    else:
        os.environ.pop("LP_NUM_THREADS", None)
    begin, stop, started, times = time.time(), threading.Event(), [], [[] for _ in range(browsers)]

    def lane(i: int) -> None:
        beat = [1, 3, 4, 7, 0, 2, 5, 6][i]
        first = round(timeline["beats"][beat]["start"] * 30)
        with stage._page(timeline, scenes, f"mode=film&width=1080&beats={beat}&from={first}&to={first + 80}", 120) as messages:
            for kind, _ in messages:
                if kind == "frame":
                    if not times[i]:
                        started.append(1)
                    times[i].append(time.time())
                if stop.is_set():
                    return

    with ThreadPoolExecutor(browsers) as pool:
        jobs = [pool.submit(lane, i) for i in range(browsers)]
        while len(started) < browsers and time.time() - begin < 90:
            time.sleep(0.2)
        since = time.time()
        time.sleep(WINDOW)
        stop.set()
        for job in jobs:
            job.result()
    inside = sum(1 for lane_times in times for t in lane_times if since < t <= since + WINDOW)
    print(f"{browsers} browsers, {threads or 'all'} threads each: {inside / WINDOW:.2f} pictures a second, start {since - begin:.0f} s", flush=True)


for pair in (sys.argv[1:] or os.environ.get("PAIRS", "7:0 7:2 7:1 5:3 4:4 8:1").split()):
    browsers, threads = map(int, pair.split(":"))
    measure(browsers, threads or None)
