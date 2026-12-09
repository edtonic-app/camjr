"""Topic cartoons (0.32.4): saved one at a time, shown on the topic card, carried inside the content pack."""
from pathlib import Path

from app.core import cartoons

JPEG = b"\xff\xd8\xff\xe0fake-jpeg\xff\xd9"


def test_a_picture_and_words_are_kept_and_found(env):
    _db, paths, _s = env
    assert cartoons.get(paths, "ZZ.01") is None
    cartoons.save_image(paths, "ZZ.01", JPEG)
    cartoons.save_text(paths, "ZZ.01", "  A   short\nstory.  ", "Two people argue")
    got = cartoons.get(paths, "ZZ.01")
    assert got["about"] == "A short story." and got["alt"] == "Two people argue"
    assert got["image"].startswith("data:image/jpeg;base64,")
    assert "ZZ.01" in cartoons.codes(paths)


def test_words_alone_need_no_picture(env):
    _db, paths, _s = env
    cartoons.save_text(paths, "ZZ.02", "Only words.")
    got = cartoons.get(paths, "ZZ.02")
    assert got["about"] == "Only words." and got["image"] == ""
    assert "ZZ.02" not in cartoons.codes(paths)


def test_remove_takes_it_away(env):
    _db, paths, _s = env
    cartoons.save_image(paths, "ZZ.03", JPEG)
    cartoons.remove(paths, "ZZ.03")
    assert cartoons.get(paths, "ZZ.03") is None
    assert not list(cartoons.folder(paths).glob("ZZ.03*"))


def test_the_built_in_one_can_be_hidden(env):
    _db, paths, _s = env
    assert cartoons.get(paths, "9PE.01")
    cartoons.remove(paths, "9PE.01")
    assert not (cartoons.get(paths, "9PE.01") or {}).get("image")


def test_the_prompt_names_the_topic_and_the_style(env):
    p = cartoons.prompt("Current in parallel circuits", "official words", "Electricity", "Physics")
    assert "Current in parallel circuits" in p and "newspaper editorial cartoon" in p


def test_pack_round_trip(env, tmp_path):
    _db, paths, _s = env
    cartoons.save_image(paths, "ZZ.04", JPEG)
    cartoons.save_text(paths, "ZZ.04", "Hello there.", "alt words")
    items = cartoons.export(paths)
    pack = tmp_path / "pack"
    pack.mkdir()
    import json
    for i in items:
        if i["local"]:
            (pack / i["file"]).write_bytes(Path(i["local"]).read_bytes())
    (pack / cartoons.INDEX).write_text(json.dumps(cartoons.pack_index(items)))

    from app.config import Paths
    other = Paths(tmp_path / "learner")
    other.ensure()
    assert cartoons.install(other, pack, replace=True) >= 1
    got = cartoons.get(other, "ZZ.04")
    assert got["about"] == "Hello there." and got["image"].startswith("data:image/jpeg")


def test_studio_panel_and_learner_card_use_the_same_entry(env):
    from types import SimpleNamespace
    from app.core import curriculum
    from app.ui import studio_api
    db, paths, settings = env
    ctx = SimpleNamespace(db=db, paths=paths, settings=settings)
    lo = curriculum.objectives(db)[0]
    code = lo["lo_code"]
    panel = studio_api.cartoon(ctx, code)
    assert panel["code"] == code and panel["image"] == "" and "newspaper editorial cartoon" in panel["prompt"]
    cartoons.save_image(paths, code, JPEG)
    cartoons.save_text(paths, code, "Plain words.")
    panel = studio_api.cartoon(ctx, code)
    assert panel["about"] == "Plain words." and panel["image"]
    assert cartoons.get(paths, code)["image"] == panel["image"]
    assert studio_api.cartoon(ctx, "NOPE.99") == {"gone": True}


def test_a_big_picture_is_scaled_and_kept_as_jpeg(env):
    import pytest
    pytest.importorskip("PySide6")
    from types import SimpleNamespace
    from PySide6.QtGui import QColor, QImage
    from app.ui import studio_api
    _db, paths, _s = env
    img = QImage(2000, 1200, QImage.Format.Format_RGB32)
    img.fill(QColor("white"))
    studio_api.cartoon_store(SimpleNamespace(paths=paths), "ZZ.05", img)
    saved = QImage.fromData(Path(cartoons.entry(paths, "ZZ.05")["path"]).read_bytes())
    assert saved.width() == cartoons.MAX_SIDE
