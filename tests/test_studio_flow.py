"""Publishing, accounts and the screens' API, against the real server code (local copy)."""
import json
import shutil

import pytest

from app.studio import accounting, api, extract, mapping
from app.core import chapter_pictures
from app.premium.client import PremiumError
from app.studio.client import StudioClient
from tests.test_studio_content import FakeAI, MS, QP, lib, no_text, paper, render  # noqa: F401


def ready(lib, tmp_path):
    r = paper(lib, tmp_path)
    extract.process(lib, r["id"], FakeAI(QP, MS), render, no_text)
    mapping.suggest(lib, r["id"], FakeAI({"items": [{"id": f"i{n}", "outcomes": ["9Ni.01"], "confidence": "high"} for n in (1, 2, 3)]}))
    return r



def test_the_excel_has_four_sheets_and_the_summary_adds_them_up(tmp_path):
    wb = accounting.workbook(
        [{"at": 1796000000, "account": "S9-AAAA", "level": "lite/MATH", "model": "m", "tokens_in": 10, "tokens_out": 5,
          "cost_usd": 0.01, "inr_per_usd": 90, "topic": "9Ni.01", "charged_paise": 225, "kind": "chat"}],
        [{"at": 1796000000, "account": "S9-AAAA", "amount_paise": 10000, "payment_id": "pay_1"}],
        [{"at": 1796000000, "email": "e@x.com", "file": "=cmd()", "task": "extract", "model": "m", "pages": 2,
          "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.02, "inr_per_usd": None, "subject": "MATH"}], 85, {"9Ni.01": "Powers"})
    assert wb.sheetnames == ["Monthly summary", "Learner usage", "Top-ups", "Studio usage"]
    path = tmp_path / "a.xlsx"
    wb.save(path)
    from openpyxl import load_workbook
    again = load_workbook(path)
    assert again["Studio usage"]["D2"].data_type == "s" and again["Studio usage"]["K2"].value == 85
    assert again["Learner usage"]["E2"].value == "9Ni.01 Powers" and again["Learner usage"]["K2"].value == "=I2*J2"
    assert again["Monthly summary"]["F2"].value == "=C2-D2-E2" and again["Monthly summary"]["A3"].value == "Total"
    soffice = shutil.which("soffice")
    if soffice:                                      # let a real spreadsheet program do the sums
        import subprocess
        subprocess.run([soffice, "--headless", "--convert-to", "csv", "--outdir", str(tmp_path), str(path)], check=True,
                       capture_output=True, timeout=120)
        row = (tmp_path / "a.csv").read_text().splitlines()[1].split(",")
        assert [float(x) for x in row[1:5]] == [100.0, 2.25, 0.9, 1.7]


# ------------------------------------------------------------------ against the real server code
class Host:
    def __init__(self):
        self.files, self.opened = [], []

    def emit(self, *a):
        pass

    def run(self, fn):
        fn()

    def choose_files(self, *a):
        return self.files

    def open_url(self, url):
        self.opened.append(url)

    render = staticmethod(render)
    page_texts = staticmethod(no_text)

    def save_file(self, name, kind):
        return self.save_to


@pytest.fixture
def server():
    from tests.test_lessons import server as real
    gen = real.__wrapped__()
    yield next(gen)
    next(gen, None)


class Settings:
    def __init__(self, data):
        self.data = data

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


def _browser(url):
    """Plays the person in the browser at the fake Google."""
    import urllib.error
    import urllib.parse
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    def go(email):
        try:
            urllib.request.build_opener(Stay).open(url, timeout=20)
        except urllib.error.HTTPError as exc:
            where = urllib.parse.urlparse(exc.headers["location"])
        q = urllib.parse.parse_qs(where.query)
        back = urllib.parse.urlparse(q["redirect_uri"][0])
        target = f"{back.geturl()}?" + urllib.parse.urlencode({"code": f"ok:{email}:{q['nonce'][0]}", "state": q["state"][0]})
        try:
            urllib.request.urlopen(target, timeout=20).read()
        except urllib.error.HTTPError:
            pass
    return go


def test_owner_and_expert_work_in_one_folder_and_publishing_reaches_the_lesson(tmp_path, server):
    from openpyxl import load_workbook
    from app.config import Paths
    from app.config import Settings as AppSettings
    from app.core import demo
    from app.db.connection import Database

    paths = Paths(tmp_path / "data")
    paths.ensure()
    db = Database(paths, demo=True)
    db.open()
    demo.load_demo(db, AppSettings(tmp_path / "s.json"))
    drive = tmp_path / "drive"
    (drive / "CamJr").mkdir(parents=True)

    def studio(name, key=False):
        client = StudioClient(server["url"], tmp_path / name / "key.json", tmp_path / name / "session.json", "test")
        if key:
            client.save_key(server["admin_key"])
        host = Host()
        settings = Settings({"content": {"folder": str(drive / "CamJr")}, "premium": {}})
        return api.StudioApi(settings, db if key else None, client, host), host

    owner, ohost = studio("owner", key=True)
    boot = owner.call("boot")
    assert boot["folder_ok"] and boot["me"]["owner"] and any(o["lo_code"] == "DEMO-M1.1" for o in boot["objectives"])
    owner.call("save_user", {"email": "expert@example.com", "name": "E", "roles": ["subject_expert"]})
    over, gaps = owner.call("overview"), owner.call("gaps")          # the Overview and Gaps screens
    assert over["run"]["notes"] == len(over["topics"]) > 0 and over["counts"]["qp"] == over["files"]
    assert gaps["total"]["qp"] >= 54 and gaps["topics"] == len(over["topics"])

    expert, ehost = studio("expert")
    with pytest.raises(api.ApiError, match="Sign in"):
        expert.call("resources")
    ehost.open_url = lambda url: _browser(url)("expert@example.com")
    expert.client.sign_in(ehost.open_url, sleep=lambda s: None)
    boot = expert.call("boot")
    assert boot["me"]["roles"] == ["subject_expert"] and boot["objectives"], "the syllabus comes from the shared folder"
    for action in ("users", "publish", "publish_visuals", "save_voice", "accounting_excel"):
        with pytest.raises(api.ApiError, match="role"):
            expert.call(action, {"text": "x"} if action == "save_voice" else {})

    r = ready(expert.lib, tmp_path)
    expert.call("approve_document", {"rid": r["id"]})
    first = extract.items_of(expert.lib, r["id"])[0]
    expert.call("map", {"iid": first["id"], "action": "set", "outcomes": ["DEMO-M1.1"], "reason": "demo"})
    seen = owner.call("dashboard")
    assert seen["counts"]["approved"] == 1 and owner.call("resource", {"rid": r["id"]})["items"][0]["mapping"]["status"] == "manual"

    png = tmp_path / "x.jpg"
    png.write_bytes(b"jpeg")
    owner.lib.add_picture("DEMO-M1.1", b"jpegbytes")

    # each part has its own publish
    assert owner.call("publish_summary")["objectives"] > 0
    owner.call("publish")
    job = owner.call("job")
    assert job["error"] == "" and job["done"].startswith("Published the topic list")
    assert owner.call("publish_instructions", {"safety_confirmed": True}) == {"version": 1}
    owner.call("save_voice", {"text": "CALM-TUTOR"})
    assert owner.call("publish_voice") == {"version": 1}
    owner.call("save_topic", {"lo_code": "DEMO-M1.1", "add": "BEGIN-WITH-SQUARES", "top": "Apply"})
    assert owner.call("notes_status")["waiting"] == 1 and not owner.call("notes_status")["can_undo"]
    owner.call("publish_notes")
    assert owner.call("job")["error"] == "" and owner.call("notes_status")["waiting"] == 0
    assert owner.call("visuals_status")["changed"] and owner.call("visuals_status")["pictures"] == 1
    owner.call("publish_visuals")
    assert owner.call("job")["done"] == "Published lesson visuals (1 new image(s) sent)"
    assert not owner.call("visuals_status")["changed"]
    with pytest.raises(api.ApiError, match="up to date"):
        owner.call("publish_visuals")

    from tests.test_premium import _family
    learner = _family(server, tmp_path, "learner")[0]
    from types import SimpleNamespace
    mine = SimpleNamespace(root=tmp_path / "learner")
    assert chapter_pictures.sync(learner, mine)
    assert chapter_pictures.pick(mine, "DEMO-M1.1")["image"].startswith("data:image/jpeg;base64,")
    owner.call("undo_part", {"part": "pictures"})
    assert chapter_pictures.sync(learner, mine) and not chapter_pictures.pick(mine, "DEMO-M1.1"), "undo reaches the learner"
    owner.call("publish_visuals")
    assert owner.call("job")["done"] == "Published lesson visuals (0 new image(s) sent)", "the image is still on the server"
    assert chapter_pictures.sync(learner, mine) and chapter_pictures.pick(mine, "DEMO-M1.1")

    exact = owner.call("preview_instructions", {"lo_code": "DEMO-M1.1"})
    assert "BEGIN-WITH-SQUARES" in exact and "CALM-TUTOR" in exact and "<student>" in exact
    assert owner.call("try_lesson", {"lo_code": "DEMO-M1.1", "history": [{"role": "user", "content": "hi"}]})["text"]
    assert owner.call("undo_notes")["restored"] == 1 and owner.call("notes_status")["waiting"] == 1

    usage = owner.call("usage")
    assert usage["month"]["calls"] == 1 and usage["total"]["cost_inr"] > 0 and usage["cap_inr"] == 2000
    ohost.save_to = str(tmp_path / "books.xlsx")
    owner.call("accounting_excel")
    wb = load_workbook(ohost.save_to)
    assert wb["Studio usage"].max_row == 2
    db.close()


def test_bringing_in_the_old_library_copies_pdfs_once_and_pairs_papers(tmp_path):
    from app.config import Paths
    from app.config import Settings as AppSettings
    from app.core import repository
    from app.db.connection import Database
    from tests.test_studio_content import pdf

    paths = Paths(tmp_path / "data")
    paths.ensure()
    db = Database(paths)
    db.open()
    stored = []
    for name, kind, role in (("0862_s24_qp_11", "past_paper", "question"), ("0862_s24_ms_11", "past_paper", "mark_scheme"),
                             ("Unit 3 Powers", "textbook", None)):
        stored.append({"stored_path": pdf(tmp_path / f"{name}.pdf", name), "subject_code": "MATH", "title": name,
                       "source_type": kind, "resource_role": role, "original_filename": f"{name}.pdf",
                       "edition": "Book" if kind == "textbook" else None, "year": None, "paper": None})
    real = repository.list_sources
    repository.list_sources = lambda db: stored
    try:
        plan = api.old_library(db, AppSettings(tmp_path / "s.json"))
        (tmp_path / "drive").mkdir()
        settings = Settings({"studio": {"folder": str(tmp_path / "drive" / "Studio")}})
        client = StudioClient("http://127.0.0.1:9", tmp_path / "k.json", tmp_path / "sess.json", "test")
        client.has_key = lambda: True
        studio = api.StudioApi(settings, db, client, Host())
        studio.call("bring_in")
        assert studio.call("job")["done"] == "2 brought in, 0 already there or unreadable"
        studio.call("bring_in")
        assert studio.call("job")["done"] == "0 brought in, 2 already there or unreadable"
    finally:
        repository.list_sources = real
        db.close()
    assert sorted(p["type"] for p in plan) == ["book", "qp"]
    paper = next(r for r in studio.call("resources") if r["type"] == "qp")
    assert paper["has_qp"] and paper["has_ms"] and paper["year"] == 2024 and paper["status"] == "not_processed"


def test_an_invited_person_needs_only_the_google_sign_in(tmp_path, server):
    """The owner connects the Drive once; someone else starts from an empty computer with no folder at all."""
    from app.config import Paths
    from app.config import Settings as AppSettings
    from app.core import demo
    from app.db.connection import Database

    paths = Paths(tmp_path / "data")
    paths.ensure()
    db = Database(paths, demo=True)
    db.open()
    demo.load_demo(db, AppSettings(tmp_path / "s.json"))
    old = tmp_path / "gdrive" / "CamJr"
    old.mkdir(parents=True)

    def studio(name, key=False, content=None):
        client = StudioClient(server["url"], tmp_path / name / "key.json", tmp_path / name / "session.json", "test")
        if key:
            client.save_key(server["admin_key"])
        host = Host()
        host.copied = []
        host.copy_text = host.copied.append
        host.events = []
        host.emit = lambda *a: host.events.append(a)
        settings = Settings({"content": {"folder": str(content)} if content else {}, "premium": {}})
        (tmp_path / name).mkdir(exist_ok=True)
        return api.StudioApi(settings, db if key else None, client, host, mirror=tmp_path / name / "studio_shared"), host

    owner, ohost = studio("owner", key=True, content=old)
    boot = owner.call("boot")
    assert boot["folder_ok"] and not boot["drive"]
    before = paper(owner.lib, tmp_path)                              # work done before the Drive was connected

    ohost.open_url = _browser_for("owner.drive@example.com")
    owner.call("connect_drive")
    assert owner.job["error"] == "" and "owner.drive@example.com" in owner.job["done"]
    boot = owner.call("boot")
    assert boot["drive"] and boot["drive_email"] == "owner.drive@example.com" and boot["folder"] == str(tmp_path / "owner" / "studio_shared")
    assert [r["id"] for r in owner.call("resources")] == [before["id"]], "earlier work came across"

    owner.call("save_user", {"email": "sme@example.com", "name": "Meera Rao", "roles": ["subject_expert"]})
    invite = owner.call("invite", {"email": "SME@example.com", "name": "Meera Rao"})
    assert invite["body"].startswith("Hi Meera,") and "CamJrStudio-Setup-" in invite["body"] and "sme@example.com" in invite["body"]
    assert "Drive" not in invite["body"]

    sme, shost = studio("sme")
    sme.client.sign_in(_browser_for("sme@example.com"), sleep=lambda s: None)
    boot = sme.call("boot")
    assert boot["folder_ok"] and boot["drive"] and boot["arriving"], "nothing to choose or set up"
    sme.sync_once()
    assert shost.events[-1][1]["first"] and sme.sync_state["state"] == "ok"
    boot = sme.call("boot")
    assert any(o["lo_code"] == "DEMO-M1.1" for o in boot["objectives"])
    assert [r["id"] for r in sme.call("resources")] == [before["id"]]

    original = before["files"]["qp"]["path"]
    mine = sme.mirror / original
    assert not mine.exists(), "PDFs only come down when wanted"
    assert sme.lib.path(original).read_bytes() == (owner.mirror / original).read_bytes() and mine.exists()

    # her work reaches the owner, a PDF she adds as well, and nothing is sent twice
    chapter = tmp_path / "Chapter 3.pdf"
    chapter.write_bytes((owner.mirror / original).read_bytes() + b"%% another")
    rid = sme.call("add_chapter", {"path": str(chapter), "kind": "textbook", "subject": "MATH", "book": "B", "chapter_no": "3",
                                   "chapter_name": "Powers"})
    assert len(sme.sync.waiting()) == 2
    sme.sync_once()
    assert sme.sync.waiting() == []
    owner.sync_once()
    assert owner.lib.require(rid)["added_by"] == "sme@example.com"
    added = owner.lib.require(rid)["files"]["chapter"]["path"]
    assert owner.lib.path(added).read_bytes() == chapter.read_bytes()
    count = len(json.loads(_get(server["fake"] + "/control/drive")))
    owner.sync_once()
    sme.sync_once()
    assert len(json.loads(_get(server["fake"] + "/control/drive"))) == count

    # a Studio that is started again picks up where it was
    again, _ = studio("sme2")
    again.client.sign_in(_browser_for("sme@example.com"), sleep=lambda s: None)
    again.call("boot")
    again.sync_once()
    assert {r["id"] for r in again.call("resources")} == {before["id"], rid}

    owner.call("save_user", {"email": "sme@example.com", "roles": [], "active": False})
    with pytest.raises(PremiumError):
        sme.sync_once()


def _browser_for(email):
    return lambda url: _browser(url)(email)


def _get(url):
    import urllib.request
    return urllib.request.urlopen(url, timeout=20).read()


def test_one_file_that_cannot_go_does_not_hold_up_the_rest(tmp_path, server, monkeypatch):
    """What a real folder holds: double dots in names, Windows' own desktop.ini, empty and oversized files."""
    from app.studio import sync

    client = StudioClient(server["url"], tmp_path / "key.json", tmp_path / "session.json", "test")
    client.save_key(server["admin_key"])
    client.connect_drive(_browser_for("owner.drive@example.com"), sleep=lambda s: None)
    root = tmp_path / "mirror"
    files = {"originals/R1/qp-0123abcd-Unit 1..pdf": b"%PDF dots", "originals/R1/desktop.ini": b"[x]", "originals/desktop.ini": b"[x]",
             "records/desktop.ini": b"[x]", "records/2026-12/desktop.ini": b"[x]", "pictures/Thumbs.db": b"x",
             "originals/R2/empty.pdf": b"", "originals/R3/huge.pdf": b"%PDF" + b"0" * 5000,
             "originals/R4/odd [name].pdf": b"%PDF odd", "records/2026-12/a-b-c.json": b'{"v":1,"events":[]}'}
    for name, data in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    monkeypatch.setattr(sync, "MAX_BYTES", 1000)
    s = sync.Sync(root, client)
    got = s.run()
    there = {f["name"] for f in json.loads(_get(server["fake"] + "/control/drive"))}
    assert {"originals/R1/qp-0123abcd-Unit 1..pdf", "records/2026-12/a-b-c.json"} <= there
    assert not any("desktop" in n or "Thumbs" in n for n in there)
    assert got["sent"] == 2 and s.ever_finished and s.waiting() == []
    assert sorted(s.refused) == ["originals/R2/empty.pdf", "originals/R3/huge.pdf", "originals/R4/odd [name].pdf"]
    assert s.problem() == "Not shared: empty.pdf (and 2 more). The file is empty."
    assert "95 MB" in s.refused["originals/R3/huge.pdf"]
