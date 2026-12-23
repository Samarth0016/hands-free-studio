"""Finds real 3D models in the free library Objaverse, fetches them and makes them fit for the stage.

stage/models.tsv.xz lists the 80,000 models that may be used and says what they show. tools/build_models.py makes that list.
"""
import functools
import io
import json
import lzma
import math
import re
import sqlite3
import struct
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import httpx
from PIL import Image, ImageStat

from . import files

LIST = Path(__file__).parent.parent / "stage" / "models.tsv.xz"
FILE = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/glbs/000-{folder:03}/{uid}.glb"
PAGE = "https://sketchfab.com/3d-models/{uid}"
LICENCES = {"by": "CC BY 4.0", "cc0": "CC0"}
LARGEST = 16_000_000  # bytes of a file
PIECES = 400  # parts of one model, each of them is drawn on its own
COLOUR, OTHER = 2048, 1024  # the longest side of a texture
STAGE_KNOWS = {"KHR_texture_transform", "KHR_mesh_quantization", "KHR_materials_emissive_strength"}
FILLER = set("a an the of and in with low poly lowpoly model free v1 v2 v3 3d animated animation rigged ready game textured royalty hd simple realistic stylized new high pbr".split())


class Unusable(ValueError):
    """The stage can't draw this model."""


@dataclass(frozen=True)
class Found:
    """A line of the list. The own things of the studio come in the same shape."""
    uid: str
    folder: int
    name: str
    about: str
    tags: str
    kinds: str
    author: str
    licence: str
    clips: int
    quality: float
    own: str = ""  # its id in the studio's collection


def slug(text: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", text.lower())[:4])[:28].strip("-")


# --- finding ---

@functools.lru_cache(maxsize=1)
def _list() -> list[Found]:
    with lzma.open(LIST, "rt", encoding="utf-8") as file:
        rows = (line.rstrip("\n").split("\t") for line in file)
        return [Found(uid, int(folder), name, about, tags, kinds, author, licence, int(clips), float(quality))
                for uid, folder, name, about, tags, kinds, author, licence, _, _, clips, quality in rows]


def _stems(text: str) -> list[str]:
    return [re.sub(r"(?<=...)(?:es|s)$", "", w) for w in re.findall(r"[a-z]+|\d+", text.lower())]


def _side_by_side(words: list[str], text: list[str]) -> bool:
    return any(text[i:i + len(words)] == words for i in range(len(text) - len(words) + 1)) or "".join(words) in text


def _fit(words: list[str], found: Found) -> float:
    """How surely it is the thing itself, and not something that only comes with it or is called after it."""
    name = [w for w in _stems(found.name) if w not in FILLER and not w.isdigit()]
    subject = _stems(re.split(r",|\.| with | featuring | on | in | and a | resembling | displaying ", found.about)[0])
    points = 0.0
    if _side_by_side(words, subject):
        points += 2.5 + (subject[-len(words):] == words)
    elif _side_by_side(words, _stems(found.about)):
        points += 0.6
    points += 1.5 * any(_side_by_side(words, _stems(kind)) for kind in found.kinds.split(","))
    if _side_by_side(words, name):
        others = 0 if points else min(2, max(0, len(name) - len(words)))  # “Baseball bat covered in blood” is not blood
        points += 2 + 2 * len(words) / len(name) + (name[-len(words):] == words or name[-1:] == ["".join(words)]) - 1.5 * others
    return points


class Index:
    """Looks for words in the list and in the studio's own collection."""

    def __init__(self, own: Iterable[Found] = ()):
        self.rows = [*own, *_list()]
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute("CREATE VIRTUAL TABLE models USING fts5(name, about, tags, kinds, content='', tokenize='porter unicode61')")
        self.db.executemany("INSERT INTO models (rowid, name, about, tags, kinds) VALUES (?, ?, ?, ?, ?)",
                            ((i, r.name, r.about, r.tags, r.kinds) for i, r in enumerate(self.rows)))

    def find(self, wanted: str, count: int) -> list[Found]:
        """The best models of a thing. A slash separates two words for it: auto rickshaw / tuk tuk."""
        options = [words for option in wanted.split("/") if (words := re.findall(r"[a-z0-9]+", option.lower()))]
        best: dict[int, float] = {}
        self._search(options, 0, best)
        for bonus in (-9, -18, -27):  # a tree is better than nothing for a banyan tree
            if len(best) < count:
                options = [words[1:] for words in options if len(words) > 1]
                self._search(options, bonus, best)
        found: dict[str | int, Found] = {}
        for row in sorted(best, key=best.get, reverse=True):  # a thing of the studio has a line for each of its names, and the best one counts
            found.setdefault(self.rows[row].own or row, self.rows[row])
        return list(found.values())[:count]

    def _search(self, options: list[list[str]], bonus: float, best: dict[int, float]) -> None:
        for words in options:
            hits = self.db.execute("SELECT rowid FROM models WHERE models MATCH ? ORDER BY bm25(models, 8, 4, 2, 6) LIMIT 200", (" ".join(f'"{w}"' for w in words),))
            for (row,) in hits:
                if (fit := _fit(_stems(" ".join(words)), self.rows[row])) > 2:
                    best[row] = max(best.get(row, -99), bonus + fit + 0.7 * self.rows[row].quality)


# --- fetching ---

def fetch(uid: str, folder: int, target: Path, http: httpx.Client, until: float = math.inf) -> None:
    """Download a model and keep it as `target`, ready for the stage. `until` is the moment on the clock when it is too late."""
    with http.stream("GET", FILE.format(folder=folder, uid=uid)) as answer:
        answer.raise_for_status()
        data = bytearray()
        for block in answer.iter_bytes():
            data += block
            if len(data) > LARGEST or time.monotonic() > until:
                raise Unusable("the file is too large" if len(data) > LARGEST else "the download took too long")
    with files.replacing(target) as temp:
        temp.write_bytes(slim(bytes(data)))


def slim(data: bytes) -> bytes:
    """The same model with textures of a sensible size, and without anything that the stage can't draw or that would light it differently."""
    try:
        magic, version, _ = struct.unpack_from("<4sII", data)
        length, _ = struct.unpack_from("<II", data, 12)
        doc = json.loads(data[20:20 + length])
        blob = memoryview(data)[20 + length + 8:]
    except (struct.error, ValueError) as error:
        raise Unusable("the file is damaged") from error
    if magic != b"glTF" or version != 2 or any("uri" in b for b in doc.get("buffers", [])):
        raise Unusable("it is not a glTF 2 file in one piece")
    materials, views = doc.get("materials", []), doc.get("bufferViews", [])
    images = _Images(doc, blob)
    for material in materials:
        _simplify(material, images)
    meshes = doc.get("meshes", [])
    if not 0 < sum(len(meshes[n["mesh"]]["primitives"]) for n in doc.get("nodes", []) if "mesh" in n) <= PIECES:
        raise Unusable("it has too many parts")
    doc.pop("cameras", None)
    for thing in (doc, *doc.get("nodes", [])):
        thing.pop("camera", None)
        thing["extensions"] = {k: v for k, v in thing.get("extensions", {}).items() if k in STAGE_KNOWS}
    if needed := set(doc.pop("extensionsRequired", [])) - STAGE_KNOWS - {"KHR_materials_pbrSpecularGlossiness", "KHR_materials_unlit", "KHR_materials_transmission", "KHR_lights_punctual"}:
        raise Unusable(f"it needs {', '.join(sorted(needed))}")
    doc["extensionsUsed"] = [e for e in doc.get("extensionsUsed", []) if e in STAGE_KNOWS]
    doc["animations"] = doc.get("animations", [])[:8]
    for name in ("extensions", "extensionsUsed", "animations"):
        if not doc[name]:
            del doc[name]

    pictures, packed = images.packed(), bytearray()
    for i, view in enumerate(views):
        start = view.get("byteOffset", 0)
        part = pictures[i] if i in pictures else blob[start:start + view["byteLength"]]
        view |= {"buffer": 0, "byteOffset": len(packed), "byteLength": len(part)}
        packed += part
        packed += bytes(-len(packed) % 8)
    doc["buffers"] = [{"byteLength": len(packed)}]
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 8 + 4)  # so that the data starts at a multiple of 8
    return b"".join((struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(packed)), struct.pack("<I4s", len(text), b"JSON"), text,
                     struct.pack("<I4s", len(packed), b"BIN\0"), packed))


class _Images:
    """The textures of a model: opens them once, and packs the ones that are still used in the size they need."""

    def __init__(self, doc: dict, blob: memoryview):
        self.doc, self.blob, self.open, self.used = doc, blob, {}, {}

    def of(self, texture: dict | None) -> Image.Image | None:
        """The picture behind a texture of a material."""
        if (number := self._number(texture)) is None:
            return None
        if number not in self.open:
            view = self.doc["bufferViews"][self.doc["images"][number]["bufferView"]]
            start = view.get("byteOffset", 0)
            try:
                picture = Image.open(io.BytesIO(self.blob[start:start + view["byteLength"]]))
                picture.draft("RGB", (COLOUR, COLOUR))  # a huge JPEG is read in a smaller size at once
                self.open[number] = picture.convert("RGBA" if "A" in picture.getbands() or "transparency" in picture.info else "RGB")
            except (OSError, ValueError, Image.DecompressionBombError) as error:
                raise Unusable("one of its pictures is damaged") from error
        return self.open[number]

    def _number(self, texture: dict | None) -> int | None:
        if not texture:
            return None
        source = self.doc["textures"][texture["index"]]
        number = source.get("source", source.get("extensions", {}).get("EXT_texture_webp", {}).get("source"))
        source.pop("extensions", None)
        if number is None or "bufferView" not in self.doc["images"][number]:
            raise Unusable("one of its pictures is missing")
        source["source"] = number
        return number

    def use(self, texture: dict | None, limit: int, alpha: bool = False) -> None:
        if (number := self._number(texture)) is not None:
            before = self.used.get(number, (0, False))
            self.used[number] = (max(limit, before[0]), alpha or before[1])

    def packed(self) -> dict[int, bytes]:
        """For each buffer view that holds a picture, its new content. Pictures that nothing uses any more become empty."""
        out = {}
        for number, image in enumerate(self.doc.get("images", [])):
            if "bufferView" not in image:
                continue
            if number not in self.used:
                out[image["bufferView"]] = bytes(4)
                continue
            limit, alpha = self.used[number]
            picture = next(p for t in self.doc["textures"] if t.get("source") == number and (p := self.open.get(number) or self.of({"index": self.doc["textures"].index(t)})))
            if max(picture.size) > limit:
                picture = picture.copy()
                picture.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            file = io.BytesIO()
            picture.convert("RGBA" if alpha and "A" in picture.getbands() else "RGB").save(file, "WEBP" if alpha else "JPEG", quality=88, **({"method": 2} if alpha else {}))
            image["mimeType"] = "image/webp" if alpha else "image/jpeg"
            out[image["bufferView"]] = file.getvalue()
        return out


def _simplify(material: dict, images: _Images) -> None:
    """Turn a material into one that the stage draws well: colour, bumps, and metal or not."""
    more = material.pop("extensions", {})
    look = material.setdefault("pbrMetallicRoughness", {})
    if old := more.get("KHR_materials_pbrSpecularGlossiness"):  # an older way to describe the same
        shine = max(old.get("specularFactor", [1, 1, 1])) if "specularGlossinessTexture" not in old else 0.1
        look = material["pbrMetallicRoughness"] = {"baseColorFactor": old.get("diffuseFactor", [1, 1, 1, 1]), "metallicFactor": 0.8 if 0.5 < shine < 1 else 0,
                                                   "roughnessFactor": min(0.9, max(0.35, 1 - old.get("glossinessFactor", 1) * (0.5 if "specularGlossinessTexture" in old else 1)))}
        if "diffuseTexture" in old:
            look["baseColorTexture"] = old["diffuseTexture"]
    if "KHR_materials_unlit" in more:  # light that is painted on would not fit the light of the scene
        look |= {"metallicFactor": 0, "roughnessFactor": 1}
        look.pop("metallicRoughnessTexture", None)
    if strength := more.get("KHR_materials_emissive_strength"):
        material["extensions"] = {"KHR_materials_emissive_strength": {"emissiveStrength": min(4, strength.get("emissiveStrength", 1))}}
    material.pop("occlusionTexture", None)

    if surface := images.of(look.get("metallicRoughnessTexture")):
        _, rough, metal = surface.convert("RGB").resize((64, 64)).split()
        rough, metal = ImageStat.Stat(rough), ImageStat.Stat(metal)
        if rough.stddev[0] < 26 and metal.stddev[0] < 26:  # the same everywhere, so two numbers say it all
            del look["metallicRoughnessTexture"]
            look["roughnessFactor"] = look.get("roughnessFactor", 1) * rough.mean[0] / 255
            look["metallicFactor"] = look.get("metallicFactor", 1) * metal.mean[0] / 255

    colour, factor = images.of(look.get("baseColorTexture")), look.get("baseColorFactor", [1, 1, 1, 1])
    if more.get("KHR_materials_transmission", {}).get("transmissionFactor", 0) > 0.3 and factor[3] > 0.5:  # clear glass
        look["baseColorFactor"], material["alphaMode"] = [*factor[:3], 0.3], "BLEND"
    elif material.get("alphaMode", "OPAQUE") != "OPAQUE":
        clear = soft = 0.0
        if colour and "A" in colour.getbands():
            counts = colour.getchannel("A").resize((256, 256), Image.Resampling.NEAREST).histogram()
            clear, soft = sum(counts[:250]) / 65536, sum(counts[40:215]) / 65536
        if factor[3] > 0.98 and clear < 0.003:
            material["alphaMode"] = "OPAQUE"
        elif factor[3] > 0.98 and material["alphaMode"] == "BLEND" and soft < 0.25 * clear:  # leaves, hair, fences: in or out, nothing between
            material |= {"alphaMode": "MASK", "alphaCutoff": 0.45}
    if material.get("alphaMode", "OPAQUE") == "OPAQUE":
        look["baseColorFactor"] = [*look.get("baseColorFactor", factor)[:3], 1]
        material.pop("alphaMode", None)

    images.use(look.get("baseColorTexture"), COLOUR, alpha="alphaMode" in material)
    for texture in (look.get("metallicRoughnessTexture"), material.get("normalTexture"), material.get("emissiveTexture")):
        images.use(texture, OTHER)
