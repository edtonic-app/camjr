"""Prompts, persona, publishing, accounts and the screens' API, against the real server code (local copy)."""
import json
import shutil

import pytest

from app.studio import accounting, api, extract, mapping, persona, prompts, publish
from app.core import chapter_pictures
from app.premium.client import PremiumError
from app.studio.client import StudioClient
from tests.test_studio_content import FakeAI, MS, QP, lib, no_text, paper, render  # noqa: F401


def ready(lib, tmp_path):
    r = paper(lib, tmp_path)
    extract.process(lib, r["id"], FakeAI(QP, MS), render, no_text)
    mapping.suggest(lib, r["id"], FakeAI({"items": [{"id": f"i{n}", "outcomes": ["9Ni.01"], "confidence": "high"} for n in (1, 2, 3)]}))
    return r


def tutor(lib):
    persona.save(lib, {"voice": {"character": "CALM-TUTOR"}})
    persona.approve(lib)


def test_the_persona_starts_filled_with_voice_and_guardrails_only(lib):
    text = persona.render(persona.draft(lib))
    assert "Communication and voice:" in text and "Behavioural guardrails:" in text
    assert "Be genuinely smart:" in text and "Never stubborn:" in text and "Limits that never bend:" in text
    assert "If the learner is upset or unsafe:" in text
    for gone in ("Big Five", "Core identity", "Backstory", "Physiology", "appearance", "Openness"):
        assert gone.lower() not in text.lower()
    assert [s[0] for s in persona.SECTIONS] == ["voice", "guardrails"]


def test_an_emptied_persona_field_adds_nothing_and_old_fields_are_ignored(lib):
    persona.save(lib, {"voice": {"character": "", "smart": "", "conversation": "", "flexible": "", "natural": ""},
                       "guardrails": {"teaching": "", "marks": "", "fair": "", "limits": "", "safety": ""},
                       "identity": {"name": "Ada"}, "personality": {"scale": 99}})
    assert persona.render(persona.draft(lib)) == ""
    with pytest.raises(persona.PersonaError):
        persona.approve(lib)
    persona.save(lib, {"voice": {"character": "ONLY-THIS"}})
    text = persona.info(lib)["text"]
    assert "ONLY-THIS" in text and "Ada" not in text and "Be genuinely smart" not in text and "Never stubborn" not in text
    assert len(persona.draft(lib)["voice"]["character"]) < 20 and "identity" not in persona.draft(lib)


def test_a_prompt_is_assembled_in_order_and_only_approved_text_is_published(lib, tmp_path):
    ready(lib, tmp_path)
    tutor(lib)
    prompts.save_shared(lib, "general", "", "", "GENERAL RULES")
    prompts.save_shared(lib, "subject", "MATH", "", "MATHS RULES")
    prompts.save_draft(lib, "9Ni.01", "learn", own={"objective": "START WITH SQUARES"})
    with pytest.raises(prompts.PromptError, match="General tutor instructions"):
        prompts.approve(lib, "9Ni.01", "learn")
    for s in prompts.shared_list(lib):
        prompts.approve_shared(lib, s["id"])
    parts = prompts.assemble(lib, "9Ni.01", "learn")
    assert [p["type"] for p in parts] == ["general", "persona", "curriculum", "subject", "objective"]
    text = prompts.joined(parts)
    assert "Work out 3^2 + 14" in text and "Never ask these as they are" in text and "0862" not in text
    prompts.approve(lib, "9Ni.01", "learn")
    assert prompts.state(lib, "9Ni.01", "learn")["state"] == "approved"
    out, shared = prompts.published(lib)
    assert shared["general||@1"] == "GENERAL RULES" and {"ref": "persona@1"} in out["9Ni.01"]["modes"]["learn"]["parts"]
    prompts.save_draft(lib, "9Ni.01", "learn", own={"objective": "CHANGED"})
    assert prompts.state(lib, "9Ni.01", "learn")["state"] == "changed"
    assert "START WITH SQUARES" in json.dumps(prompts.published(lib))            # the old one stays live
    prompts.save_shared(lib, "general", "", "", "NEWER RULES")
    assert "GENERAL RULES" in prompts.published(lib)[1].values()
    prompts.approve_shared(lib, "general||")                                      # approved once, applies everywhere
    assert "NEWER RULES" in prompts.published(lib)[1].values()
    assert "-GENERAL RULES" in prompts.compare(lib, "shared", "general||", 1, 2)
    prompts.restore(lib, "shared", "general||", 1)
    assert prompts.shared_list(lib)[0]["text"] in ("GENERAL RULES", "MATHS RULES")


def test_a_hand_edited_prompt_is_kept_as_written_and_flagged_when_a_shared_part_changes(lib):
    prompts.save_shared(lib, "general", "", "", "ONE")
    prompts.approve_shared(lib, "general||")
    prompts.save_draft(lib, "9Ni.01", "learn", full="MY OWN WHOLE PROMPT")
    prompts.approve(lib, "9Ni.01", "learn")
    assert prompts.published(lib)[0]["9Ni.01"]["modes"]["learn"]["parts"] == [{"text": "MY OWN WHOLE PROMPT"}]
    prompts.save_shared(lib, "general", "", "", "TWO")
    prompts.approve_shared(lib, "general||")
    got = prompts.state(lib, "9Ni.01", "learn")
    assert got["state"] == "changed" and "shared part changed" in got["why"][0]


def test_what_was_left_out_of_a_prompt_has_a_reason(lib, tmp_path):
    r = ready(lib, tmp_path)
    ids = [i["id"] for i in extract.items_of(lib, r["id"])]
    extract.set_item_status(lib, ids[0], "review")
    mapping.decide(lib, ids[1], "reject")
    mode = prompts.modes(lib)[0]
    got = prompts.material(lib, "9Ni.01", mode)
    assert [u["item"] for u in got["used"]] == [ids[2]]
    assert {u["reason"].split(" (")[0] for u in got["unused"]} == {"Not approved", "Not relevant"}
    off = prompts.material(lib, "9Ni.01", {**mode, "material": False})
    assert "Not appropriate for this mode" in {u["reason"] for u in off["unused"]}


def test_publishing_keeps_old_content_where_there_is_nothing_new_and_sends_no_book_names(lib, tmp_path):
    ready(lib, tmp_path)
    lib.add_picture("9Ni.01", b"jpegbytes", "A market")
    lib.add_picture("9Ni.01", b"jpegbytes2", "A second one")
    old = [{"lo_code": c, "subject": "MATH", "lo_text": "t", "examples": [{"item_key": "OLD", "body_text": "old"}], "scope": []}
           for c in ("9Ni.01", "9Nf.02")]
    out, extra, counts = publish.merge(lib, old)
    assert [e["body_text"] for e in out[0]["examples"]][0] == "Work out 3^2 + 14"
    assert out[1]["examples"][0]["item_key"] == "OLD" and old[0]["examples"][0]["item_key"] == "OLD"
    assert counts == {"studio_content": 1, "studio_prompts": 0, "pictures": 2, "notes": 0}
    assert extra["pictures"]["index"]["topics"] == {"9Ni.01": "9Ni.01"}
    assert len(extra["pictures"]["index"]["chapters"]["9Ni.01"]) == 2
    assert "0862" not in json.dumps(out) and "May/June" not in json.dumps(out)


def test_the_old_publish_button_finds_the_studio_folder(tmp_path):
    assert publish.for_local(Settings({})) is None
    assert publish.for_local(Settings({"content": {"folder": str(tmp_path)}})) is None
    api.Store(tmp_path / "Studio", user="a").write("config", "x", {"a": 1})
    assert publish.for_local(Settings({"content": {"folder": str(tmp_path)}})) is not None
    with pytest.raises(publish.PublishError, match="Google Drive"):
        publish.for_local(Settings({"studio": {"folder": str(tmp_path / "gone")}}))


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
    from app.core import charter, demo
    from app.db.connection import Database

    paths = Paths(tmp_path / "data")
    paths.ensure()
    db = Database(paths, demo=True)
    db.open()
    demo.load_demo(db, AppSettings(tmp_path / "s.json"))
    drive = tmp_path / "drive"
    (drive / "CamJr").mkdir(parents=True)
    charter.create_file(drive / "CamJr")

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

    expert, ehost = studio("expert")
    with pytest.raises(api.ApiError, match="Sign in"):
        expert.call("resources")
    ehost.open_url = lambda url: _browser(url)("expert@example.com")
    expert.client.sign_in(ehost.open_url, sleep=lambda s: None)
    boot = expert.call("boot")
    assert boot["me"]["roles"] == ["subject_expert"] and boot["objectives"], "the syllabus comes from the shared folder"
    for action in ("users", "publish", "save_persona", "accounting_excel"):
        with pytest.raises(api.ApiError, match="role"):
            expert.call(action, {"data": {}} if action == "save_persona" else {})

    r = ready(expert.lib, tmp_path)
    expert.call("approve_document", {"rid": r["id"]})
    first = extract.items_of(expert.lib, r["id"])[0]
    expert.call("map", {"iid": first["id"], "action": "set", "outcomes": ["DEMO-M1.1"], "reason": "demo"})
    seen = owner.call("dashboard")
    assert seen["counts"]["approved"] == 1 and owner.call("resource", {"rid": r["id"]})["items"][0]["mapping"]["status"] == "manual"

    owner.call("seed_shared")
    owner.call("save_persona", {"data": {"voice": {"character": "CALM-TUTOR"}}})
    owner.call("approve_persona")
    for s in owner.call("prompts", {"subject": "MATH"})["shared"]:
        owner.call("approve_shared", {"id": s["id"]})
    owner.call("save_prompt", {"lo_code": "DEMO-M1.1", "mode": "learn", "own": {"objective": "BEGIN-WITH-SQUARES"}})
    assert owner.call("approve_prompts", {"targets": [["DEMO-M1.1", "learn"]]}) == {"approved": 1, "problems": []}
    png = tmp_path / "x.jpg"
    png.write_bytes(b"jpeg")
    owner.lib.add_picture("DEMO-M1.1", b"jpegbytes")
    assert owner.call("publish_summary")["studio_prompts"] == 1
    owner.call("save_lesson_style", {"style": ""})       # this checks the old lesson, which uses Studio prompts
    job = owner.call("publish")
    job = owner.call("job")
    assert job["error"] == "" and job["done"].startswith("Published version")
    live = owner.client.lessons_preview({"subject": "MATH", "lo_codes": ["DEMO-M1.1"]})["text"]
    assert "BEGIN-WITH-SQUARES" in live and "CALM-TUTOR" in live and "Work out 3^2 + 14" in live and "<report>" in live
    from tests.test_premium import _family
    learner = _family(server, tmp_path, "learner")[0]
    from types import SimpleNamespace
    mine = SimpleNamespace(root=tmp_path / "learner")
    assert chapter_pictures.sync(learner, mine)
    assert chapter_pictures.pick(mine, "DEMO-M1.1")["image"].startswith("data:image/jpeg;base64,")
    exact = owner.call("exact_prompt", {"lo_code": "DEMO-M1.1", "mode": "learn"})
    assert "BEGIN-WITH-SQUARES" in exact and "<student>" in exact
    assert owner.call("test_prompt", {"lo_code": "DEMO-M1.1", "mode": "learn", "history": [{"role": "user", "content": "hi"}]})["text"]
    assert owner.call("simulate", {"history": [{"role": "user", "content": "hello"}]})["cost_inr"] > 0

    usage = owner.call("usage")
    assert usage["month"]["calls"] == 2 and usage["total"]["cost_inr"] > 0 and usage["cap_inr"] == 2000
    ohost.save_to = str(tmp_path / "books.xlsx")
    owner.call("accounting_excel")
    wb = load_workbook(ohost.save_to)
    assert wb["Studio usage"].max_row == 3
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
    from app.core import charter, demo
    from app.db.connection import Database

    paths = Paths(tmp_path / "data")
    paths.ensure()
    db = Database(paths, demo=True)
    db.open()
    demo.load_demo(db, AppSettings(tmp_path / "s.json"))
    old = tmp_path / "gdrive" / "CamJr"
    old.mkdir(parents=True)
    charter.create_file(old)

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
    assert publish.for_local(owner.settings).root == tmp_path / "owner" / "studio_shared"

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
