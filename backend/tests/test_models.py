"""The free library of 3D models and the studio's own collection. No network and no browser needed."""
import io
import json
import re
import struct

import httpx
import pytest
from app import collection, example, stock
from app.config import Settings
from app.db import DB
from app.media import models, stage
from app.schemas import Thing
from PIL import Image


def picture(size, color, kind="PNG", mode="RGBA") -> bytes:
    file = io.BytesIO()
    Image.new(mode, size, color).save(file, kind)
    return file.getvalue()


def glb(materials: list[dict], images: list[bytes], **more) -> bytes:
    """A triangle for each material."""
    corners = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    parts, views, at = [corners, *images], [], 0
    for part in parts:
        views.append({"buffer": 0, "byteOffset": at, "byteLength": len(part)})
        at += len(part) + -len(part) % 4
    doc = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "bufferViews": views, "buffers": [{"byteLength": at}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": i} for i in range(len(materials))]}], "materials": materials,
        "images": [{"bufferView": i + 1, "mimeType": "image/png"} for i in range(len(images))], "textures": [{"source": i} for i in range(len(images))]} | more
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    blob = b"".join(p + bytes(-len(p) % 4) for p in parts)
    return struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + blob


def opened(data: bytes) -> tuple[dict, list[bytes]]:
    length = struct.unpack_from("<I", data, 12)[0]
    doc, blob = json.loads(data[20:20 + length]), data[28 + length:]
    assert struct.unpack_from("<I", data, 8)[0] == len(data) and (28 + length) % 8 == 0
    return doc, [blob[v["byteOffset"]:v["byteOffset"] + v["byteLength"]] for v in doc["bufferViews"]]


def image(views: list[bytes], number: int) -> Image.Image:
    return Image.open(io.BytesIO(views[number + 1]))


def test_a_model_is_made_fit_for_the_stage():
    leaf = Image.new("RGBA", (64, 64), (0, 200, 0, 255))
    leaf.paste((0, 0, 0, 0), (0, 0, 32, 64))
    file = io.BytesIO()
    leaf.save(file, "PNG")
    images = [picture((3000, 1500), (200, 10, 10, 255)), picture((8, 8), (0, 255, 0, 255)), file.getvalue(), picture((2000, 2000), (128, 128, 255), "JPEG", "RGB")]
    slim, views = opened(models.slim(glb([
        # said to be see-through, but it isn't, and rough all over, which two numbers can say
        {"alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}, "roughnessFactor": 0.5}, "occlusionTexture": {"index": 1}},
        {"alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorTexture": {"index": 2}}, "normalTexture": {"index": 3}, "extensions": {"KHR_materials_unlit": {}}},
        {"extensions": {"KHR_materials_pbrSpecularGlossiness": {"diffuseFactor": [1, 0, 0, 1], "specularFactor": [0, 0, 0], "glossinessFactor": 0.4}}},
        {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}},
    ], images, cameras=[{"type": "perspective"}], extensionsUsed=["KHR_materials_unlit"], extensions={"KHR_lights_punctual": {"lights": []}})))
    solid, leafy, old, glass = slim["materials"]
    assert "alphaMode" not in solid and solid["pbrMetallicRoughness"] == {"baseColorTexture": {"index": 0}, "roughnessFactor": 0.5, "metallicFactor": 0, "baseColorFactor": [1, 1, 1, 1]}
    assert leafy["alphaMode"] == "MASK" and leafy["pbrMetallicRoughness"]["metallicFactor"] == 0 and "extensions" not in leafy
    assert old["pbrMetallicRoughness"] == {"baseColorFactor": [1, 0, 0, 1], "metallicFactor": 0, "roughnessFactor": 0.6}
    assert glass["alphaMode"] == "BLEND" and glass["pbrMetallicRoughness"]["baseColorFactor"][3] == 0.3
    assert image(views, 0).size == (2048, 1024) and image(views, 0).format == "JPEG" and image(views, 2).mode == "RGBA" and image(views, 3).size == (1024, 1024)
    assert len(views[2]) == 4 and "cameras" not in slim and "extensions" not in slim and struct.unpack("<9f", views[0])[3] == 1


@pytest.mark.parametrize(("data", "reason"), [
    (b"not a model at all, but long enough", "damaged"), (b"x", "damaged"), (glb([], []), "too many parts"),
    (glb([{}], [], extensionsRequired=["KHR_draco_mesh_compression"]), "KHR_draco_mesh_compression"),
    (glb([{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}], [b"no picture"]), "damaged")])
def test_models_that_the_stage_can_not_draw(data, reason):
    with pytest.raises(models.Unusable, match=reason):
        models.slim(data)


@pytest.fixture(scope="module")
def index() -> models.Index:
    return models.Index([models.Found("", 0, "hand pump", "hand pump", "", "", "", "", 0, 3.5, "hand-pump-1a2b")])


@pytest.mark.parametrize(("wanted", "shown"), [
    ("elephant", "elephant"), ("human heart", "heart"), ("auto rickshaw / tuk tuk", "rickshaw|tuk"), ("taj mahal", "taj mahal"), ("steam locomotive", "locomotive"),
    ("mosquitoes", "mosquito"), ("suspension bridge", "bridge"), ("red blood cell", "cell")])
def test_common_things_are_found(index, wanted, shown):
    found = index.find(wanted, 3)
    assert len(found) >= 2 and all(re.search(shown, f"{f.name} {f.about}".lower()) for f in found) and {f.licence for f in found} <= set(models.LICENCES)


def test_own_things_are_found_first(index):
    assert index.find("hand pump", 3)[0].own == "hand-pump-1a2b" and index.find("!?", 3) == [] and index.find("qwertyuiop", 3) == []


def test_the_starter_set_is_in_order():
    things = stock.things()
    assert len({t.id for t in things}) == len(things) > 360 and all(re.fullmatch(r"[a-z0-9-]+", t.id) for t in things)
    for thing in things:
        if thing.uid:
            assert thing.licence in models.LICENCES and thing.author and len(thing.size) == 3 and set(thing.how) <= set(stage.HOW) and len(thing.how) >= 1, thing.id
        else:
            assert thing.about and not stage.forbidden(thing.code), thing.id
    assert all(set(re.findall(r"`([^`]+)`", stock.guide())) >= {t.id for t in things} for _ in [0]) and "`car`" not in stock.guide({"bus"})
    assert "rail switch (where one track splits into two)" in stock.names()


@pytest.mark.parametrize(("wanted", "shown"), [("car", "car"), ("Rail Switch", "rail-switch"), ("railway points / track switch", "rail-switch"), ("lungs", "lungs"), ("cockroach", "cockroach")])
def test_the_starter_set_is_found_first(wanted, shown):
    found = models.Index(stock.found()).find(wanted, 5)
    assert found[0].own == shown and len({f.own or f.uid for f in found}) == len(found)


def test_a_model_is_downloaded(tmp_path):
    def server(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/glbs/000-054/abc.glb")
        return httpx.Response(200, content=glb([{}], []))

    with httpx.Client(transport=httpx.MockTransport(server)) as http:
        models.fetch("abc", 54, tmp_path / "abc.glb", http)
        assert opened((tmp_path / "abc.glb").read_bytes())[0]["materials"]
        with pytest.raises(models.Unusable, match="too long"):
            models.fetch("abc", 54, tmp_path / "late.glb", http, until=0)
    assert not (tmp_path / "late.glb").exists()


# --- the collection ---

@pytest.fixture
def studio(tmp_path, monkeypatch):
    """A database, settings, and a library where some of the files are bad. `asked` says which were downloaded."""
    asked, bad = [], set()

    def fetch(uid, folder, target, http, until):
        asked.append(uid)
        if "offline" in bad:
            raise httpx.ConnectError("no internet")
        if len(asked) in bad:
            raise models.Unusable("bad")
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(b"x")

    def portraits(things, _):
        red = picture((600, 300), "red", "JPEG", "RGB")
        return {t.id: stage.Portrait(t.id, image=red, size=[1, 2, 3], clips=[{"name": "walk", "seconds": 1.2}]) for t in things}

    monkeypatch.setattr(collection.models, "fetch", fetch)
    monkeypatch.setattr(collection.stage, "portraits", portraits)
    return DB(tmp_path / "t.db"), Settings(_env_file=None, data_dir=tmp_path), asked, bad


def test_the_reel_gets_models_to_choose_from(studio):
    db, settings, asked, bad = studio
    bad.update({1, 5})  # the next best take their place
    found = collection.offer(db, settings, ["suspension bridge", "banyan tree root / tree stump"])
    assert [t.wanted for t in found] == ["suspension bridge"] * 3 + ["banyan tree root / tree stump"] * 3 and len(asked) == 8 and len({t.id for t in found}) == 6
    assert found[3].id == f"banyan-tree-root-{found[3].uid[:4]}" and collection.complete(found, settings)
    text = collection.listed(found)
    assert text.startswith("suspension bridge\n- `suspension-bridge-") and "height and length 1 x 2 x 3. moves: 'walk' 1.2 s" in text
    sheet, = collection.sheets(found, settings)
    assert Image.open(io.BytesIO(sheet)).size == (1560, 692)


def test_the_starter_set_comes_first_and_stays(studio):
    db, settings, _, _ = studio
    found = collection.offer(db, settings, ["elephant", "rail switch"])
    first, new, points, *_ = found
    assert first.id == "elephant" and first.how == {"height": 3} and new.uid != first.uid and not new.always and points.id == "rail-switch"
    assert "- `elephant` from the starter set, already in its real size and facing +z. width, height and length 1 x 2 x 3 m" in collection.listed(found)
    assert collection.remember(db, settings, [first, points]) == [] and not collection.owned(db)
    assert collection.complete([first, points], settings) and not collection.complete([new], settings)  # only looked at
    assert "“elephant” by dinomaster" in collection.credits([first, points]) and "rail" not in collection.credits([first, points])
    assert {"elephant", "rail-switch"} <= collection.on_disk(settings) and "car" not in collection.on_disk(settings)


def test_without_internet_the_reason_is_told(studio):
    db, settings, _, bad = studio
    bad.add("offline")
    with pytest.raises(httpx.ConnectError):
        collection.offer(db, settings, ["elephant", "rail switch"])
    offered = collection.offer(db, settings, ["elephant", "rail switch"], offline=True)
    assert offered[0].id == "rail-switch" and all(t.code for t in offered)  # the elephant would have to be fetched
    collection.bring(collection.stock.things()[:3], settings)  # says nothing, the stage does


def test_the_whole_starter_set_is_fetched(studio):
    _, settings, asked, bad = studio
    collection.folder(settings).mkdir()
    (collection.folder(settings) / ".tmp-1234.glb").write_bytes(b"cut off")
    bad.add(5)
    assert collection.stock_up(settings) == 1 and collection.stock_up(settings) == 0
    assert len(asked) == sum(bool(t.uid) for t in stock.things()) + 1 and not list(collection.folder(settings).glob(".tmp-*"))


def test_the_collection_grows(studio):
    db, settings, asked, _ = studio
    found = collection.offer(db, settings, ["suspension bridge", "chandelier"])
    pump = collection.built("sand-machine", "return pump", settings)
    used = found[0].model_copy(update={"how": {"height": 3.2, "turn": 90}})
    assert collection.remember(db, settings, [used, pump]) == [found[0].name, "sand machine"]
    assert {p.name for p in collection.folder(settings).iterdir()} == {f"{used.uid}.glb", f"{used.id}.jpg", f"{pump.id}.jpg"}
    asked.clear()
    again = collection.offer(db, settings, ["sand machine", "suspension bridge"])
    assert again[0].id == pump.id and again[0].wanted == "sand machine" and used.uid not in asked
    old = next(t for t in again if t.id == used.id)
    assert old.uses == 1 and 'used before as {"height": 3.2, "turn": 90}' in collection.listed(again) and "built by you for an earlier reel" in collection.listed(again)
    assert collection.remember(db, settings, [old]) == [] and next(t for t in collection.owned(db) if t.id == used.id).uses == 2


def test_the_main_things_are_looked_for_first():
    beats = [["Steam Engine", "coal"], [], ["steam engine", "Rail  track!"], ["driver"]]
    script = example.SCRIPT.model_copy(update={"beats": [example.SCRIPT.beats[i].model_copy(update={"things": t}) for i, t in enumerate(beats)]})
    assert collection.wanted(script) == ["steam engine", "driver", "coal", "rail track"]


def test_credits():
    assert collection.credits([Thing(id="a", name="a", code="x")]) == ""
    assert "“Elephant” by hendrikReyneke, CC BY 4.0, https://sketchfab.com/3d-models/64bc" in collection.credits([example.MODEL])
