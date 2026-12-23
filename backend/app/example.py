"""The railway reel: a script, scenes and a voice that worked. The writer and the director learn from it, and the demo makes it."""
import json
from pathlib import Path

from .schemas import Script, Thing

HERE = Path(__file__).parent / "stage" / "example"
SCRIPT = Script(**json.loads((HERE / "script.json").read_text(encoding="utf-8")))
SCENES = [(HERE / f"{n}.js").read_text(encoding="utf-8").strip() for n in range(1, len(SCRIPT.beats) + 1)]
BUILT = {name: (HERE / f"{name}.js").read_text(encoding="utf-8").strip() for name in ("wheelset",)}
MODEL, MODEL_FILE = Thing(id="elephant-64bc", name="Elephant", wanted="elephant", uid="64bced0aa85b4723bc398ea579b21350", folder=54, author="hendrikReyneke", licence="by"), HERE / "elephant.glb"
VOICE = HERE / "voice.m4a"
SECONDS = 36.033
WORDS: list[list[list[float]]] = json.loads((HERE / "words.json").read_text())  # for each beat, when each word starts and ends
