"""0.32.0 - a new learner's computer gets its topics from the server after sign-in: no connection file, no library."""
from __future__ import annotations

import json

import pytest

from app.config import Paths, Settings
from app.core import content, curriculum, lesson_export, menu, repository, sessions
from app.db.connection import Database
from app.premium.client import PremiumClient, PremiumError
from app.premium.lesson import LessonChat
from app.premium import device
from app.studio import instructions
from app.ui import web_api
from test_lessons import _admin, _new_session, server  # noqa: F401 - server is a fixture
from test_premium import _family


def _prerequisite(db, code, needs):
    db.repo.execute("INSERT OR REPLACE INTO lo_prerequisites(lo_code, prerequisite_lo_code, origin, status, rationale, "
                    "created_at) VALUES (?,?,'human','verified','PRIVATE-REASON',datetime('now'))", (code, needs))


def _topics(db):
    return [(o["subject_code"], o["topic_name"], o["lo_code"], o["lo_text"]) for o in curriculum.objectives(db)]


@pytest.fixture
def fresh(tmp_path):
    paths = Paths(tmp_path / "new-computer")
    paths.ensure()
    settings = Settings(paths.settings)
    settings.set("content", {"role": "student"})
    db = Database(paths, demo=False)
    db.open()
    yield db, settings
    db.close()


def test_the_menu_holds_topics_only(env):
    db, _, _ = env
    _prerequisite(db, "DEMO-M1.2", "DEMO-M1.1")
    m = content.menu_export(db)
    assert set(m) == {"source_ref", "subjects", "edition", "prerequisites"}
    assert {"lo_code": "DEMO-M1.2", "prerequisite_lo_code": "DEMO-M1.1"} in m["prerequisites"]
    text = json.dumps(m)
    assert "PRIVATE-REASON" not in text
    bodies = [r[0] for r in db.repo.execute("SELECT body_text FROM content_items WHERE item_type != 'objective_text'")]
    assert bodies and not any(b and len(b) > 30 and b in text for b in bodies)


def test_a_new_computer_gets_its_topics_after_sign_in_and_can_start_a_lesson(env, server, fresh, tmp_path):  # noqa: F811
    studio, _, studio_settings = env
    _prerequisite(studio, "DEMO-M1.2", "DEMO-M1.1")
    adm = _admin(server)
    adm._admin("PUT", "/v1/admin/lessons/instructions", {"part": "rules", "body": {**instructions.DEFAULTS, "check_wrong": False}})
    done = adm.publish_topic_list(lesson_export.topic_list(studio), content.menu_export(studio))
    assert done["menu_sent"]
    st = adm.settings()
    for lv in st["levels"]:
        lv["models"] = {"MATH": "test/m", "ENG": "test/e", "SCI": "test/s"}
    st.update(margin=1.5, test_price_paise=300, starter_paise=10000)
    adm.save_settings(st)

    stray = PremiumClient(server["url"], tmp_path / "stray" / "premium.json", "test",
                          hashes={"win": device.hashed("win", "menu-stray")})
    with pytest.raises(PremiumError) as e:
        stray.menu()                                              # nobody signed in: nothing is given
    assert e.value.code == "needs_sign_in"

    client = _family(server, tmp_path, "menu-pc")[0]
    db, settings = fresh
    assert menu.wanted(settings, db) and menu.version(settings, db) == 0 and not curriculum.curriculum_loaded(db)
    got = client.menu(0)
    menu.apply(db, settings, got["version"], got["menu"])
    assert _topics(db) == _topics(studio)                          # same subjects, topics, wording and order
    assert [p["prerequisite_lo_code"] for p in repository.prerequisites_for(db, "DEMO-M1.2", verified_only=True)] == ["DEMO-M1.1"]
    assert db.repo.execute("SELECT COUNT(*) FROM content_items").fetchone()[0] == 0
    assert db.repo.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    assert client.menu(menu.version(settings, db)) == {"version": got["version"], "unchanged": True}
    menu.apply(db, settings, got["version"], got["menu"])          # again: nothing doubled
    assert _topics(db) == _topics(studio)

    class Ctx:
        pass
    ctx = Ctx()
    ctx.db, ctx.settings = db, settings
    assert web_api.learn(ctx, "MATH")["strands"]
    lo = curriculum.objective(db, lo_code="DEMO-M1.2")
    assert web_api.objective(ctx, lo["lo_id"])["prerequisites"]
    sid = _new_session(db, "MATH", "DEMO-M1.2")
    r = LessonChat(db, settings, client, sid, "standard").begin()  # a real, charged lesson message
    assert r.text and r.charge_paise > 0
    assert sessions.get_session(db, sid)["objectives"][0]["lo_code"] == "DEMO-M1.2"


def test_publishing_without_a_menu_says_there_is_none(env, server, tmp_path):  # noqa: F811
    studio, _, settings = env
    assert not _admin(server).publish_topic_list(lesson_export.topic_list(studio))["menu_sent"]
    client = _family(server, tmp_path, "menu-pc-2")[0]
    with pytest.raises(PremiumError) as e:
        client.menu()
    assert e.value.code == "no_menu"


def test_a_computer_with_content_packs_is_left_alone(fresh):
    db, settings = fresh
    assert menu.wanted(settings, db)
    for changes in ({"remote": {"channel": "x" * 20, "key": "k"}}, {"folder": "G:/CamJr"}, {"installed_version": 3}):
        settings.set("content", {"role": "student", **changes})
        assert not menu.wanted(settings, db)


def test_studio_sends_the_content_pack_to_the_website_and_a_child_gets_the_same_bytes(server, tmp_path):
    """0.67: the pack the Windows app installs also goes to the server, in chunks; a signed-in child downloads it."""
    import base64
    import hashlib
    import urllib.request
    import zipfile
    from test_premium import _family
    zpath = tmp_path / "stage9-content-v0001.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"version": 1, "format": 1}))
        z.writestr("repository.db", bytes(range(256)) * 9000)          # about 2.3 MB: more than one chunk once base64
        z.writestr("noise.bin", __import__("os").urandom(900_000))     # does not shrink: the pack is several chunks
    adm = _admin(server)
    seen = []
    done = adm.publish_pack(zpath, seen.append)
    assert done["size"] == zpath.stat().st_size and done["chunks"] >= 2 and len(seen) == done["chunks"]
    c, h, pt, kid = _family(server, tmp_path, "pack-pc", child="Pia")
    req = urllib.request.Request(server["url"] + "/v1/pack", headers={"Authorization": f"Bearer {c._load()['token']}"})
    with urllib.request.urlopen(req) as r:
        sent = base64.b64decode(r.read())
        assert r.headers["X-Pack-Sha256"] == hashlib.sha256(sent).hexdigest()
    assert sent == zpath.read_bytes()
