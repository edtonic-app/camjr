"""The lesson inside CamJr (0.18.0): the logic, without screens.

A lesson is a chat with the tutor, paid with credits. The teaching brief is built on the credits server; this computer
sends only
  * which lesson: subject, objective code(s), session type, the plan with the activities the student skipped,
  * what the student's OWN records say about those objectives and their direct prerequisites (the snapshot),
  * the chat so far.
The chat is kept in the local database (session_drafts), never on the server. At the end the tutor writes the session
report (the same report the copy-paste tutor wrote) and the app's own checker accepts or rejects it, exactly as before.
"""
from __future__ import annotations

import json
import threading
import time

from app.config import Settings
from app.core import curriculum, mistakes, repository, scoring, session_plan, sessions
from app.core.prompts import ENGLISH_SPEC_DEFAULT
from app.db.connection import Database
from app.logging_setup import get_logger
from app.premium import notebook
from app.premium.client import PremiumClient, PremiumError, Reply

LESSON_PROVIDER = "claude"        # lessons use the report wrapper of this workflow: <session_report> ... </session_report>
START_TEXT = "Hello, I am ready to start."
END_TEXT = "END SESSION"
SCREEN = "notebook3"              # tells the server this app shows spoken line + notebook (app/premium/notebook.py) and
#                                   reads <heard> (0.32.6); "notebook2" apps do not, so they are never sent that part


class LessonError(Exception):
    pass


def lesson_mode() -> bool:
    """CamJr (the learner's app) has the tutor inside and is paid only: there is no copy-paste step. The Studio and a
    source checkout keep the copy-paste prompt (a source checkout can switch the lesson on with CAMJR_LESSONS=1)."""
    import os

    from app import edition
    return edition.is_student() or bool(os.environ.get("CAMJR_LESSONS"))


def snapshot(db: Database, session_id: int) -> dict:
    """The student's records for the session's objective(s) and their direct prerequisites - nothing else."""
    s = sessions.get_session(db, session_id)
    evidence, prereq, errors, last = {}, {}, [], {}
    approach = False
    for o in s["objectives"]:
        code = o["lo_code"]
        prog = curriculum.objective(db, lo_id=o["lo_id"]) or {}
        evidence[code] = sessions.evidence_summary(db, o)
        ls = sessions._last_session(db, o["lo_id"])
        if ls:
            last[code] = ls
        approach = approach or (prog.get("consecutive_low") or 0) >= 2
        for p in repository.prerequisites_for(db, code, verified_only=True):
            po = curriculum.objective(db, lo_code=p["prerequisite_lo_code"])
            if po:
                prereq[po["lo_code"]] = po.get("status") or "not_started"
        for e in sessions.open_errors_for(db, o["lo_id"]):
            errors.append({k: e.get(k) for k in ("lo_code", "diagnosis_status", "recurrence_count", "description")})
    return {"evidence": evidence, "prereq_status": prereq, "open_errors": errors, "last_session": last,
            "approach_change": approach}


def asked_before(db: Database, error_id: int, session_id: int) -> list[str]:
    """The questions earlier Power Up sessions on this mistake have put on the screen, so none is asked again."""
    rows = db.student.execute("SELECT session_id FROM learning_sessions WHERE power_error_id=? AND session_id<>? "
                              "ORDER BY session_id", (error_id, session_id)).fetchall()
    asked: dict[str, None] = {}
    for row in rows:
        for m in sessions.kept_chat(db, row[0]):
            if m["role"] == "assistant":
                for b in notebook.parse(m["content"], cue=False)["blocks"]:
                    if b["type"] == "question":
                        asked[b["text"][:200]] = None
    return list(asked)[-10:]


def lesson_body(db: Database, session_id: int, level: str, messages: list[dict], record: dict | None = None) -> dict:
    """`record`: the student's records as they were when the lesson began, so the tutor is told the same thing on every
    message (and the unchanged start of the prompt can be reused)."""
    s = sessions.get_session(db, session_id)
    body = {"level": level, "subject": s["subject_code"], "lo_codes": [o["lo_code"] for o in s["objectives"]],
            "session_type": s["session_type"], "session_ref": s["session_ref"], "report_version": 2,
            "plan": [{"id": a["id"], "skip": bool(a.get("skip")), "minutes": a.get("minutes")} for a in s["plan"]],
            "snapshot": record or snapshot(db, session_id), "messages": messages, "screen": SCREEN}
    if s.get("english_spec_json"):
        body["english_spec"] = json.loads(s["english_spec_json"])
    m = mistakes.get(db, s["power_error_id"]) if s.get("power_error_id") else None
    if m:
        body["power_up"] = {"kind": m["kind"], "stage": m["stage"], "description": mistakes.title_of(db, m),
                            "question": m["example_question"], "answer": m["example_answer"],
                            "passage": mistakes.passage(db, m), "used": asked_before(db, m["error_id"], session_id),
                            "came_back": bool(m["came_back"])}
    return body


def power_up_open(db: Database, error_id: int) -> int | None:
    """The unfinished Power Up session on this mistake, if there is one."""
    return next((s["session_id"] for s in sessions.unfinished_sessions(db) if s.get("power_error_id") == error_id), None)


def power_up_session(db: Database, settings: Settings, error_id: int) -> int:
    """A new session on one mistake: the same lesson screen, led by the mistake instead of the plan."""
    m = mistakes.get(db, error_id)
    if m is None:
        raise LessonError("That one is no longer on your list.")
    subject = scoring.lo_subject(db, m["lo_id"])
    session_id = sessions.create_session(
        db, subject, "practice", [m["lo_id"]], LESSON_PROVIDER, session_plan.get_plan(settings, subject, "practice"),
        dict(ENGLISH_SPEC_DEFAULT) if subject == "ENG" else None, mistakes.SESSION_REASON)
    mark_power_up(db, session_id, error_id)
    return session_id


def mark_power_up(db: Database, session_id: int, error_id: int) -> None:
    db.student.execute("UPDATE learning_sessions SET power_error_id=? WHERE session_id=?", (error_id, session_id))


def strip_reports(messages: list[dict]) -> list[dict]:
    """The chat without any report the app asked for (and the request that asked for it)."""
    out: list[dict] = []
    for m in messages:
        if m["role"] == "assistant" and "<session_report>" in m["content"]:
            if out and out[-1]["role"] == "user":
                out.pop()
            continue
        out.append(m)
    return out


def noted(text: str) -> str:
    return f"{text}\n(I sent a picture of my work.)"


class LessonChat:
    """One lesson's conversation. The chat is saved after every reply, so closing the app loses nothing."""

    def __init__(self, db: Database, settings: Settings, client: PremiumClient, session_id: int, level: str = "lite"):
        self.db, self.settings, self.client, self.session_id = db, settings, client, session_id
        self.level = level
        self.messages: list[dict] = []
        self.last: Reply | None = None
        self.marks: dict = {}              # what the learner wrote or highlighted, by notebook page
        self.reported = 0                  # 0.39.0: messages already counted by an earlier progress update
        self.updating = False              # a progress update is being made (app/premium/progress.py)
        self.record: dict | None = None    # the student's records, fixed when the lesson's first message is sent
        d = sessions.get_draft(db, session_id)
        try:
            state = json.loads(d["state_json"]) if d and d.get("state_json") else {}
        except (TypeError, ValueError):
            state = {}
        if isinstance(state, dict) and isinstance(state.get("chat"), list):
            self.messages = [m for m in state["chat"] if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                             and isinstance(m.get("content"), str)]
            self.level = state.get("level") or level
        if isinstance(state, dict) and isinstance(state.get("marks"), dict):
            self.marks = state["marks"]
        if isinstance(state, dict) and isinstance(state.get("reported"), int):
            self.reported = max(0, state["reported"])
        if isinstance(state, dict) and isinstance(state.get("record"), dict):
            self.record = state["record"]

    def window(self, messages: list[dict]) -> list[dict]:
        """For a report after an earlier update: only the question on the screen then, and everything since."""
        if not self.reported:
            return messages
        opening = START_TEXT
        asked = [b["text"] for b in notebook.screen(messages[:self.reported])["board"] if b["type"] == "question"]
        if asked:                          # the last reply may only be a nudge: say what the question was
            opening += f"\n(The question on the screen is: {asked[-1]})"
        return [{"role": "user", "content": opening}] + messages[self.reported - 1:]

    def save(self) -> None:
        sessions.save_draft(self.db, self.session_id, {"chat": self.messages, "level": self.level, "lesson": True,
                                                       "marks": self.marks, "reported": self.reported,
                                                       "record": self.record})

    @property
    def started(self) -> bool:
        return bool(self.messages)

    def shown(self) -> list[dict]:
        """What the student sees: the chat without the app's own opening line."""
        return [m for i, m in enumerate(self.messages) if not (i == 0 and m["role"] == "user" and m["content"] == START_TEXT)]

    # The screen runs the network call on a background thread, and the database must stay on the main thread: so a
    # message is three steps - prepare (database), deliver (network only), accept (database). `send` does all three,
    # with `net` (default: deliver itself) as the way to run the network step, e.g. on a background thread.
    def prepare(self, text: str, report: bool = False, picture: str = "") -> dict:
        text = (text or "").strip()
        if not text:
            raise LessonError("Type something first.")
        content = text
        if not report:                     # carrying on after an update that did not get through: its report goes
            self.messages = strip_reports(self.messages)
        if picture:                        # only the newest message carries the picture; the saved chat stays text
            content = [{"type": "text", "text": noted(text)}, {"type": "image_url", "image_url": {"url": picture}}]
        sent = self.messages + [{"role": "user", "content": content}]
        if self.record is None:
            self.record = snapshot(self.db, self.session_id)
        body = lesson_body(self.db, self.session_id, self.level, self.window(sent) if report else sent, self.record)
        if report and self.updating:
            body["update"] = True          # the credit list calls this a progress update
        if report:
            body["report"] = True          # 0.25.0: the server allows a longer reply for the session report
        else:
            tries = notebook.tries_after(self.messages, text)
            if tries >= 2:                 # 0.32.6: the same question, a second message or more: the server insists on a smaller step
                body["stuck"] = tries
        return body

    def deliver(self, body: dict) -> Reply:
        started = time.perf_counter()
        r = self.client.lesson(body)
        get_logger().info("Tutor reply (%s, %s): %.1f s in all, %.1f s of it the AI; %d tokens in, %d out",
                          body.get("subject"), body.get("level"), time.perf_counter() - started, r.ai_ms / 1000,
                          r.tokens_in, r.tokens_out)
        if not r.text.strip():
            raise LessonError("The tutor sent an empty reply (nothing was lost). Please send your message again.")
        return r

    def accept(self, text: str, r: Reply) -> Reply:
        self.messages.append({"role": "user", "content": text.strip()})
        self.messages.append({"role": "assistant", "content": r.text})
        self.last = r
        sessions.note_lesson_brief(self.db, self.session_id)
        self.save()
        error_id = sessions.get_session(self.db, self.session_id).get("power_error_id")
        if error_id and text.strip() != END_TEXT and "<session_report>" not in r.text:   # the write-up moves nothing
            mistakes.follow(self.db, error_id, self.messages)
        return r

    def send(self, text: str, net=None, report: bool = False, picture: str = "") -> Reply:
        if text.strip() == notebook.WRONG:
            self._report_wrong()
        body = self.prepare(text, report, picture)
        r = (net or self.deliver)(body)
        return self.accept(noted(text.strip()) if picture else text, r)

    def _report_wrong(self) -> None:
        """Tell Studio which question the learner says is wrong. Never holds up or breaks the lesson."""
        said = next((m["content"] for m in reversed(self.messages) if m["role"] == "assistant"), "")
        s = sessions.get_session(self.db, self.session_id)
        subject, codes = s["subject_code"], [o["lo_code"] for o in s["objectives"]]

        def post():
            try:
                self.client.report_wrong(subject, codes[0], said)
            except Exception as exc:                                  # noqa: BLE001
                get_logger().warning("Could not send the report of a wrong question: %s", type(exc).__name__)
        if said and codes:
            threading.Thread(target=post, daemon=True).start()

    def begin(self, net=None) -> Reply:
        return self.send(START_TEXT, net)

    def _report_text(self) -> str | None:
        for m in reversed(self.messages):
            if m["role"] == "assistant" and "<session_report>" in m["content"]:
                return m["content"]
            if m["role"] == "assistant":
                break
        return None

    def _cut_off(self, text: str) -> bool:
        cut = (self.last is not None and self.last.text == text and self.last.finish == "length") or \
            ("<session_report>" in text and "</session_report>" not in text)
        if cut:
            get_logger().warning("The session report of session %s was cut off", self.session_id)
        return cut

    def finish(self, net=None, step=None) -> sessions.SubmitResult:
        """Ask the tutor for the report (unless it has just written it), let the app check it, and when the checker
        asks for corrections, pass them to the tutor - up to the app's retry limit. The last result is returned."""
        step = step or (lambda n: None)          # 0.24.0: 0 = the tutor writes it up, 1 = the app checks it
        step(0)
        text = self._report_text()
        if text is None:
            text = self.send(END_TEXT, net, report=True).text
        sessions.mark_started(self.db, self.session_id)
        sessions.note_lesson_brief(self.db, self.session_id)      # also a lesson begun before 0.32.1
        sessions.save_draft(self.db, self.session_id, None, text)
        step(1)
        res = sessions.submit_report(self.db, self.settings, self.session_id, text)
        # 0.25.0: a report that was cut off is not sent for correction - the rewrite would be paid for and cut again
        while not res.accepted and not res.already and res.correction_prompt and res.retries_left > 0 \
                and not self._cut_off(text):
            text = self.send(res.correction_prompt, net, report=True).text
            sessions.save_draft(self.db, self.session_id, None, text)
            res = sessions.submit_report(self.db, self.settings, self.session_id, text)
        return res


GATE_CODES = ("needs_sign_in", "consent_needed")


def friendly(exc: PremiumError) -> str:
    """A plain sentence for a student or parent for the errors a lesson can meet."""
    code = getattr(exc, "code", "")
    if code in ("lessons_empty", "lesson_missing", "lessons_not_set_up", "lesson_not_ready"):
        return "This lesson is not ready yet. Please tell the person who runs CamJr."
    if code == "no_credits":
        return "Your credits are used up. Add credit to carry on - your lesson is saved."
    if code == "slow_down":
        return "That was a lot of messages in a minute. Wait a moment, then send again."
    if code == "level_not_ready":
        return "This level has no tutor for this subject yet. Choose another level."
    if code == "blocked":
        return "This account is paused. Please tell the person who runs CamJr."
    return str(exc)
