"""Lesson notes written from the whole material, what has changed, model choice, inserts and the automatic maths test."""
import json

import pytest

from app.studio import api, extract, library, mapping, mathstest, modelchoice, notes, persona, prompts, publish
from tests.test_studio_content import FakeAI, MS, QP, lib, no_text, paper, render  # noqa: F401
from tests.test_studio_flow import Host, Settings, ready


class NoteAI:
    """Answers each job. `checks` are the verdicts of the checker, in turn (then always yes)."""

    def __init__(self, *checks, text="What to teach\nSQUARES-AND-ROOTS"):
        self.checks, self.text, self.calls = list(checks), text, []

    def __call__(self, task, messages, **kw):
        self.calls.append((task, messages, kw))
        reply = {"cost_inr": 1.0, "model": kw.get("model") or "m", "finish_reason": "stop"}
        if task == "exam_style":
            return {**reply, "text": "STYLE: show working"}
        if task == "notes":
            return {**reply, "text": self.text}
        ok = self.checks.pop(0) if self.checks else True
        return {**reply, "text": json.dumps({"ok": ok, "problems": [] if ok else ["WRONG-ANSWER in question 1"]})}

    def asked(self, task):
        return [c[1][0]["content"] for c in self.calls if c[0] == task]


def chapter(lib, tmp_path, items):
    pdf = tmp_path / "ch.pdf"
    pdf.write_bytes(b"%PDF-1.4 chapter")
    r = lib.add_chapter(str(pdf), kind="textbook", subject="MATH", book="Maths 9", chapter_no="1", chapter_name="Numbers")
    extract.process(lib, r["id"], FakeAI({"items": items}), render, no_text)
    return r


def test_notes_use_the_whole_chapter_and_every_reading_without_waiting_for_approval(lib, tmp_path):
    r = chapter(lib, tmp_path, [{"type": "passage", "text": "THE-WHOLE-STORY", "page": 1},
                                {"type": "explanation", "text": "A square root undoes a square", "page": 1},
                                {"type": "question", "number": "1", "text": "DOUBTFUL-TASK", "page": 2, "uncertain": True},
                                {"type": "question", "number": "2", "text": "REJECTED-TASK", "page": 2}])
    items = extract.items_of(lib, r["id"])
    mapping.suggest(lib, r["id"], FakeAI({"items": [{"id": "i1", "outcomes": ["9Ni.01"], "confidence": "low"}]}))
    extract.set_item_status(lib, items[-1]["id"], "rejected")
    ready(lib, tmp_path)
    ai = NoteAI()
    assert notes.write(lib, "9Ni.01", ai)["ok"]
    ask = ai.asked("notes")[0][0]["text"]
    assert "A square root undoes a square" in ask and "DOUBTFUL-TASK [Figure" not in ask and "[read with doubt]" in ask
    assert "REJECTED-TASK" not in ask and "Work out 3^2 + 14" in ask and "STYLE: show working" in ask
    assert "use your own knowledge" in ask.lower() or "use your own knowledge" in ask
    assert notes.get(lib, "9Ni.01")["text"].endswith("SQUARES-AND-ROOTS")


def test_nothing_is_stale_until_the_material_changes_and_a_failed_check_keeps_the_old_notes(lib, tmp_path):
    r = ready(lib, tmp_path)
    o = prompts.objective_of(lib, "9Ni.01")
    assert notes.changes(lib, o)["state"] == "new"
    assert notes.write(lib, "9Ni.01", NoteAI(False, True, text="FIRST NOTES"))["ok"], "put right on the second try"
    assert notes.changes(lib, o) == {"state": "current", "why": []}
    item = extract.items_of(lib, r["id"])[0]
    lib.store.write("item", item["id"], {"text": "A CORRECTED QUESTION"}, action="edited")
    got = notes.changes(lib, o)
    assert got["state"] == "changed" and got["why"][0].startswith("Changed:")
    bad = notes.write(lib, "9Ni.01", NoteAI(False, False, text="BROKEN NOTES"))
    assert not bad["ok"] and notes.get(lib, "9Ni.01")["text"] == "FIRST NOTES"
    assert notes.write(lib, "9Ni.01", NoteAI(text="SECOND NOTES"))["ok"]
    assert [v["n"] for v in notes.get(lib, "9Ni.01")["versions"]] == [1, 2]
    notes.restore(lib, "9Ni.01", 1)
    assert notes.text_of(lib, "9Ni.01") == "FIRST NOTES"


def test_an_objective_with_no_material_still_gets_notes_from_the_ai(lib):
    o = prompts.objective_of(lib, "9Nf.02")
    assert notes.changes(lib, o)["state"] == "empty"
    ai = NoteAI()
    assert notes.write(lib, "9Nf.02", ai)["ok"]
    assert "Write from your own knowledge" in ai.asked("notes")[0][0]["text"]


def test_a_learners_report_makes_the_notes_due_again(lib):
    notes.write(lib, "9Ni.01", NoteAI())
    lib.store.write("report", "P1", {"lo_code": "9Ni.01", "question": "TWO-ANSWERS-FIT"}, action="reported")
    o = prompts.objective_of(lib, "9Ni.01")
    assert notes.changes(lib, o)["state"] == "changed"
    ai = NoteAI()
    notes.write(lib, "9Ni.01", ai)
    assert "TWO-ANSWERS-FIT" in ai.asked("notes")[0][0]["text"] and notes.changes(lib, o)["state"] == "current"


def test_notes_are_published_without_any_prompt_approval_and_replace_the_scraps(lib, tmp_path):
    ready(lib, tmp_path)
    assert prompts.published(lib)[0] == {} and prompts.published_notes(lib) == {}
    notes.write(lib, "9Ni.01", NoteAI(text="THE-NOTES"))
    old = [{"lo_code": "9Ni.01", "subject": "MATH", "lo_text": "t", "examples": [], "scope": []}]
    out, _, counts = publish.merge(lib, old)
    text = out[0]["notes"]
    assert counts["notes"] == 1 and "studio" not in out[0], "the built-in teaching rules stay"
    assert "THE-NOTES" in text and "Cambridge Checkpoint" in text and "not limited to them" in text
    persona.save(lib, {"voice": {"character": "CALM-TUTOR"}})
    persona.approve(lib)
    assert "CALM-TUTOR" in prompts.published_notes(lib)["9Ni.01"]
    # an approved prompt made before the notes gets the newer notes in place of the pasted pieces
    prompts.save_shared(lib, "general", "", "", "GENERAL RULES")
    prompts.approve_shared(lib, "general||")
    prompts.save_draft(lib, "9Ni.01", "learn", own={"objective": "START WITH SQUARES"})
    prompts.approve(lib, "9Ni.01", "learn")
    notes.write(lib, "9Ni.01", NoteAI(text="NEWER-NOTES"))
    out, shared = prompts.published(lib)
    text = "".join(p.get("text") or shared[p["ref"]] for p in out["9Ni.01"]["modes"]["learn"]["parts"])
    assert "NEWER-NOTES" in text and "THE-NOTES" not in text and "START WITH SQUARES" in text
    assert "Never ask these as they are" not in text and "<objective>" in text


def test_the_chosen_model_and_thinking_are_sent_and_cost_is_estimated(lib, tmp_path):
    ready(lib, tmp_path)
    ai = NoteAI()
    notes.write(lib, "9Ni.01", modelchoice.chosen_ai(ai, modelchoice.get(lib)))
    assert all(c[2].get("model") is None and "thinking" not in c[2] for c in ai.calls), "as now: nothing is added"
    modelchoice.save(lib, {"notes": {"model": modelchoice.SONNET, "thinking": "high"}})
    ai = NoteAI()
    notes.write(lib, "9Ni.01", modelchoice.chosen_ai(ai, modelchoice.get(lib)))
    mine = next(c for c in ai.calls if c[0] == "notes")
    assert mine[2]["model"] == modelchoice.SONNET and mine[2]["thinking"] == "high"
    rows = [r for r in notes.overview(lib) if r["lo_code"] == "9Ni.01"]
    dear = notes.estimate(rows, [], modelchoice.get(lib))["total"]
    assert dear > notes.estimate(rows, [], {})["total"] > 0
    with pytest.raises(modelchoice.ChoiceError):
        modelchoice.save(lib, {"notes": {"model": "someone/else"}})


def test_an_insert_is_paired_uploaded_read_and_given_to_the_writer(lib, tmp_path):
    pairs = library.pair_files(["/x/0500_s25_qp_12.pdf", "/x/0500_s25_ms_12.pdf", "/x/0500_s25_in_12.pdf"])
    assert len(pairs) == 1 and pairs[0]["insert"].endswith("_in_12.pdf") and pairs[0]["qp"].endswith("qp_12.pdf")
    files = {n: tmp_path / f"{n}.pdf" for n in ("qp", "ms", "insert")}
    for n, p in files.items():
        p.write_bytes(f"%PDF-1.4 {n}".encode())
    r = lib.add_paper(str(files["qp"]), str(files["ms"]), origin="school", subject="MATH", title="Mock", insert=str(files["insert"]))
    assert r["files"]["insert"]["name"] == "insert.pdf"
    extract.process(lib, r["id"], FakeAI(QP, MS, {"items": [{"title": "Text A", "text": "THE-LIGHTHOUSE-TEXT", "page": 1}]}),
                    render, no_text)
    items = extract.items_of(lib, r["id"])
    text = [i for i in items if i["type"] == "passage"]
    assert len(text) == 1 and not text[0]["flags"]
    mapping.suggest(lib, r["id"], FakeAI({"items": [{"id": f"i{n}", "outcomes": ["9Ni.01"], "confidence": "high"} for n in (1, 2, 3)]}))
    found = notes.sources(lib, prompts.objective_of(lib, "9Ni.01"))
    assert "THE-LIGHTHOUSE-TEXT" in notes.source_text(found)


def test_the_maths_test_marks_itself():
    right = {"items": [{"n": n, "text": want} for n, (_, want) in enumerate(mathstest.LINES, start=1)]}
    got = mathstest.run(lambda *a, **k: {"text": json.dumps(right), "model": "m"}, "data:image/jpeg;base64,x")
    assert got["passed"] and got["wrong"] == []
    right["items"][0]["text"] = "x2 + 5x - 14 = 0"                       # the power was lost
    got = mathstest.run(lambda *a, **k: {"text": json.dumps(right), "model": "m"}, "data:image/jpeg;base64,x")
    assert not got["passed"] and got["wrong"] == [1]
    assert not mathstest.run(lambda *a, **k: {"text": "no idea"}, "x")["passed"]


def test_the_updates_screen_lists_runs_and_only_when_asked(lib, tmp_path):
    pdf = tmp_path / "ch.pdf"
    pdf.write_bytes(b"%PDF-1.4 chapter")
    r = lib.add_chapter(str(pdf), kind="textbook", subject="MATH", book="Maths 9", chapter_no="1", chapter_name="Numbers")

    class Client:
        calls = []

        def has_key(self):
            return True

        def ai(self, task, messages, **kw):
            self.calls.append(task)
            if task == "extract":
                return {"text": json.dumps({"items": [{"type": "explanation", "text": "Squares", "page": 1}]}), "cost_inr": 1,
                        "model": "m", "finish_reason": "stop"}
            if task == "mapping":
                return {"text": json.dumps({"items": [{"id": "i1", "outcomes": ["9Ni.01"], "confidence": "high"}]}),
                        "cost_inr": 1, "model": "m", "finish_reason": "stop"}
            return NoteAI()(task, messages, **kw)

        def reports(self):
            return [{"id": 4, "at": 1796000000, "lo_code": "9Ni.01", "subject": "MATH", "question": "Q?"}]

        def studio_usage(self, month):
            return {"spent_inr": 5, "cap_inr": 2000}

    host = Host()
    host.render, host.page_texts = render, no_text
    studio = api.StudioApi.__new__(api.StudioApi)
    studio.__init__(Settings({"content": {"folder": str(tmp_path)}, "premium": {}}), None, Client(), host)
    studio.lib, studio.me = lib, {"email": "owner", "owner": True, "permissions": ["process", "settings", "prompts_edit"]}
    studio._ensure = lambda *a, **k: None
    got = studio.do_updates()
    assert [f["why"] for f in got["files"]] == ["New"] and got["reports"][0]["question"] == "Q?"
    assert Client.calls == [], "looking costs nothing"
    assert studio.do_estimate([r["id"]], ["9Ni.01"])["total"] > 0 and Client.calls == []
    studio.do_run_updates([r["id"]], ["9Ni.01"])
    assert studio.job["error"] == "" and studio.job["done"] == "1 file(s) read, 1 set(s) of notes written."
    last = studio.do_updates()["last_run"]
    assert [i["state"] for i in last["items"]] == ["done", "done"]
    assert Client.calls == ["extract", "mapping", "exam_style", "notes", "notes_check"]
    assert studio.do_updates()["files"] == []
    assert studio.do_notes("9Ni.01")["state"] == "current"


def test_a_run_stops_at_an_empty_key_and_says_what_happened_to_each(lib, tmp_path):
    def ai(task, messages, **kw):
        if task == "notes" and "9Nf.02" in messages[0]["content"][0]["text"]:
            raise api.PremiumError("ai_unavailable", "The AI did not answer (Key limit exceeded (total limit).). Nothing was counted.")
        return NoteAI()(task, messages, **kw)

    class Client:
        def has_key(self):
            return True

    Client.ai = staticmethod(ai)
    host = Host()
    host.render, host.page_texts = render, no_text
    studio = api.StudioApi.__new__(api.StudioApi)
    studio.__init__(Settings({"content": {"folder": str(tmp_path)}, "premium": {}}), None, Client(), host)
    studio.lib, studio.me = lib, {"email": "owner", "owner": True, "permissions": ["process"]}
    studio._ensure = lambda *a, **k: None
    codes = ["9Ni.01", "9Nf.02"] + [o["lo_code"] for o in lib.curriculum()["objectives"] if o["lo_code"] not in ("9Ni.01", "9Nf.02")][:2]
    studio.do_run_updates([], codes)
    run = lib.store.get("config", "last_run")
    assert [i["state"] for i in run["items"]] == ["done", "failed"] + ["skipped"] * (len(codes) - 2)
    assert "openrouter.ai" in run["stopped"] and studio.job["error"].startswith("Stopped.")


def test_compare_plays_the_same_messages_four_ways_and_the_lean_switch_reaches_publish(lib, tmp_path):
    from app.studio import compare
    sent = []

    class Client:
        def has_key(self):
            return True

        def preview(self, body):
            sent.append(body)
            return {"text": body["style"] + " " + str(body["objective"].get("notes", ""))}

        def ai(self, task, messages, **kw):
            if task in ("notes", "notes_check"):
                return NoteAI()(task, messages, **kw)
            return {"text": f"<say>turn {len(messages) // 2}</say>", "cost_inr": 0.5}

    lib_notes = Client()
    notes.write(lib, "9Ni.01", lib_notes.ai)
    mode = prompts.modes(lib)[0]["id"]
    assert compare.textbook(lib, "9Ni.01") == "", "no book yet"
    lib.store.write("resource", "tb1", {"type": "textbook", "title": "Book 9 - Powers", "subject": "MATH", "chapter": "MATH:Number"})
    for seq, (rid, code, text) in enumerate([("p1", "9Ni.01", "A power counts repeated multiplying."),
                                             ("p2", "9Nf.02", "Another lesson's page.")]):
        lib.store.write("item", rid, {"resource": "tb1", "type": "explanation", "seq": seq, "text": text})
        lib.store.write("mapping", rid, {"status": "suggested", "outcomes": [code]})
    book = compare.textbook(lib, "9Ni.01")
    assert "repeated multiplying" in book and "Another lesson" not in book, "only the pieces of this objective"
    got = compare.run(lib, "9Ni.01", mode, "tutoring", ["hello", "why?", " "], Client(), model="anthropic/claude-sonnet-5.5")
    cols = {c["key"]: c for c in got["columns"]}
    assert list(cols) == ["today", "notes", "textbook", "both"]
    assert [t["you"] for t in cols["notes"]["turns"]] == ["hello", "why?"]
    assert [b["style"] for b in sent][:2] == ["full", "lean"]
    assert "<lesson_notes>" in sent[1]["objective"]["notes"]
    assert all(c["turns"] or c["error"] for c in got["columns"])
    assert "<textbook>" in compare.textbook(lib, "9Ni.01") and len(cols["textbook"]["turns"]) == 2 and len(cols["both"]["turns"]) == 2

    host = Host()
    studio = api.StudioApi.__new__(api.StudioApi)
    studio.__init__(Settings({"content": {"folder": str(tmp_path)}, "premium": {}}), None, Client(), host)
    studio.lib, studio.me = lib, {"email": "owner", "owner": True, "permissions": ["publish", "prompts_edit", "process"]}
    studio._ensure = lambda *a, **k: None
    assert studio._lesson_style() == "lean", "lean unless the old lesson is chosen"
    studio.do_save_lesson_style("")
    assert studio._lesson_style() == ""
    studio.do_save_lesson_style("lean")
    assert studio._lesson_style() == "lean"
    with pytest.raises(api.ApiError):
        studio.do_save_lesson_style("other")
    studio.do_compare_ways("9Ni.01", mode, ["hello"])
    assert studio.job["error"] == "" and len(studio.do_last_ways("9Ni.01")["columns"]) == 4

    asked = []
    Client.levels = lambda self: [{"id": "lite", "name": "Lite", "thinking": "low", "max_tokens": 2000,
                                   "models": {"MATH": "deepseek/deepseek-v4.1-flash"}}]
    Client.ai = lambda self, task, messages, **kw: asked.append(kw) or {"text": "<say>ok</say>"}
    assert studio.do_ways_models("9Ni.01")["models"][0][0] == "level:lite"
    studio.do_compare_ways("9Ni.01", mode, ["hello"], "level:lite")
    assert asked[-1]["model"] == "deepseek/deepseek-v4.1-flash" and asked[-1]["thinking"] == "low"
    assert studio.do_last_ways("9Ni.01")["level"] == "Lite"
