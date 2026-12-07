"""CamJr Studio: Link examiner reports, and make one lesson prompt per syllabus point.

Both use the copy-paste AI queue: press Copy, paste into the AI chat, copy the answer back. Studio gathers the
material itself; the person reads the result and presses Save / Approve."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from app.config import PROVIDERS, SUBJECT_NAMES
from app.core import content, curriculum, lessonprompt, reportmap, repository
from app.ui.widgets import button, copy_to_clipboard, hrow, info, label, show_error

NEXT_STYLE = ("QLabel{background:#fff4d6; color:#5c4100; border:1px solid #f0d58a; "
              "border-radius:8px; padding:8px 12px; font-size:14px;}")


def master_folder(ctx) -> str:
    return content.config(ctx.settings).get("folder") or ""


def open_reportmap(parent, ctx) -> None:
    if not reportmap.parts(ctx.db):
        info(parent, "Examiner reports", "No report was found. A report is a document whose title says it is an "
             "examiner, performance or end of series report.")
        return
    ReportDialog(parent, ctx).exec()
    ctx.notify("repository")


def open_lessonprompts(parent, ctx) -> None:
    problem = content.folder_problem(master_folder(ctx))
    if problem:
        info(parent, "Lesson prompts", f"Approved prompts are kept in the Drive master folder. {problem}")
        return
    LessonPromptDialog(parent, ctx).exec()
    ctx.notify("repository")


class _CopyPaste(QDialog):
    """The shared part: a list on the left, copy / paste buttons, the answer picked up from the clipboard."""

    marker = ""             # text every usable answer contains

    def __init__(self, parent, ctx, title: str):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle(title)
        self.resize(1150, 740)
        self._own_clip = ""
        self.waiting = False
        lay = QVBoxLayout(self)
        self.next = QLabel("")
        self.next.setWordWrap(True)
        self.next.setStyleSheet(NEXT_STYLE)
        lay.addWidget(self.next)
        self.total = label("", "Muted")
        lay.addWidget(self.total)
        split = QSplitter()
        left = QWidget()
        self.left = QVBoxLayout(left)
        self.left.setContentsMargins(0, 0, 0, 0)
        self.items = QListWidget()
        self.items.setWordWrap(True)
        self.left.addWidget(self.items, 1)
        split.addWidget(left)
        right = QWidget()
        self.right = QVBoxLayout(right)
        self.right.setContentsMargins(0, 0, 0, 0)
        self.provider = QComboBox()
        for key, pv in PROVIDERS.items():
            self.provider.addItem(pv["name"], key)
        self.copy_btn = button("Copy prompt && open AI", "Primary", self._copy)
        self.paste_btn = button("Paste AI answer", None, lambda: self._paste())
        self.right.addLayout(hrow(QLabel("AI:"), self.provider, self.copy_btn, None, self.paste_btn))
        self.result = label("")
        self.result.setWordWrap(True)
        self.right.addWidget(self.result)
        split.addWidget(right)
        split.setSizes([360, 790])
        lay.addWidget(split, 1)
        lay.addLayout(hrow(None, button("Close", None, self.reject)))
        QGuiApplication.clipboard().dataChanged.connect(self._clip_changed)

    def _set_next(self, text: str):
        self.next.setText("<b>Next:</b> " + text)

    def _bad(self, text: str):
        self.result.setText(f"<span style='color:#b42318'><b>Not usable:</b> {text}</span>")

    def _copy(self):
        try:
            text = self.build_prompt()
        except Exception as exc:  # noqa: BLE001
            show_error(self, "The prompt could not be prepared.", exc)
            return
        self._own_clip = text
        copy_to_clipboard(text)
        QDesktopServices.openUrl(QUrl(PROVIDERS[self.provider.currentData()]["url"]))
        self.waiting = True
        self.result.setText(f"Prompt copied ({len(text):,} characters).")
        self._set_next("in the AI chat, start a <b>new chat</b> and press <b>Ctrl+V</b>. When the AI has answered, "
                       "<b>copy its whole answer</b> - it appears here by itself.")

    def _clip_changed(self):
        if not self.waiting:
            return
        text = QGuiApplication.clipboard().text() or ""
        if text and text != self._own_clip and self.marker in text:
            self._paste(text)

    def _paste(self, text: str | None = None):
        text = text if isinstance(text, str) else (QGuiApplication.clipboard().text() or "")
        if not text.strip() or text == self._own_clip:
            self._bad("copy the AI's whole answer first.")
            return
        try:
            self.take(text)
        except repository.RepositoryError as exc:
            self._bad(str(exc))
            self.waiting = True
            return
        self.waiting = False

    def done(self, r):
        self.waiting = False
        try:
            QGuiApplication.clipboard().dataChanged.disconnect(self._clip_changed)
        except (RuntimeError, TypeError):
            pass
        super().done(r)


class ReportDialog(_CopyPaste):
    marker = '"comments"'

    def __init__(self, parent, ctx):
        super().__init__(parent, ctx, "Link examiner reports to the syllabus")
        self.parts: list[dict] = []
        self.parsed: dict | None = None
        self.saved = 0
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Objective / mistake"])
        self.tree.setWordWrap(True)
        self.tree.setTextElideMode(Qt.ElideNone)
        self.right.addWidget(self.tree, 1)
        self.save_btn = button("Save", "Primary", self._save)
        self.right.addLayout(hrow(None, self.save_btn))
        self.items.currentRowChanged.connect(self._select)
        self._fill()

    def part(self) -> dict | None:
        row = self.items.currentRow()
        return self.parts[row] if 0 <= row < len(self.parts) else None

    def _fill(self):
        self.parts = reportmap.parts(self.ctx.db)
        self.items.blockSignals(True)
        self.items.clear()
        for p in self.parts:
            self.items.addItem(f"{'Done - ' if p['done'] else ''}{SUBJECT_NAMES[p['subject']]}, pages "
                               f"{p['first']}-{p['last']}\n{p['title']}")
        self.items.blockSignals(False)
        done = sum(1 for p in self.parts if p["done"])
        self.total.setText(f"{done} of {len(self.parts)} parts done.")
        first = next((i for i, p in enumerate(self.parts) if not p["done"]), 0)
        self.items.setCurrentRow(first)
        self._select(first)

    def _select(self, row: int):
        self.parsed, self.waiting = None, False
        self.tree.clear()
        self.save_btn.setEnabled(False)
        self.result.setText("")
        p = self.part()
        if p:
            self._set_next("every part is done - press <b>Close</b>." if all(x["done"] for x in self.parts)
                           else "press <b>Copy prompt &amp; open AI</b>.")
            prov = (self.ctx.settings.get("providers") or {}).get(p["subject"], "chatgpt")
            self.provider.setCurrentIndex(max(0, self.provider.findData(prov)))

    def build_prompt(self) -> str:
        return reportmap.prompt(self.ctx.db, self.part())

    def take(self, text: str):
        self.parsed = reportmap.parse(self.ctx.db, self.part(), text)
        wording = {o["lo_code"]: o["lo_text"] for o in curriculum.objectives(self.ctx.db, self.part()["subject"])}
        self.tree.clear()
        n = 0
        for code, entries in sorted(self.parsed["comments"].items()):
            top = QTreeWidgetItem([f"{code}  {wording.get(code, '')}"])
            top.setToolTip(0, wording.get(code, ""))
            self.tree.addTopLevelItem(top)
            for e in entries:
                for m in e["mistakes"]:
                    top.addChild(QTreeWidgetItem([f"{e['question']}: {m}" if e["question"] else m]))
                    n += 1
            top.setExpanded(True)
        for msg in self.parsed["problems"]:
            self.tree.addTopLevelItem(QTreeWidgetItem([msg]))
        self.result.setText(f"<b>{n}</b> mistake(s) for {len(self.parsed['comments'])} objective(s).")
        self.save_btn.setEnabled(True)
        self._set_next("glance through the list, then press <b>Save</b>.")

    def _save(self):
        if not self.parsed:
            return
        try:
            reportmap.apply(self.ctx.db, self.part(), self.parsed)
        except Exception as exc:  # noqa: BLE001
            show_error(self, "Nothing was saved.", exc)
            return
        QGuiApplication.clipboard().clear()
        self.saved += 1
        self._fill()

    def done(self, r):
        super().done(r)
        if self.saved:
            from app.ui.content_ui import auto_publish
            auto_publish(self.parent(), self.ctx, "Linked examiner reports to the syllabus")


class LessonPromptDialog(_CopyPaste):
    marker = "</mistakes>"

    def __init__(self, parent, ctx):
        super().__init__(parent, ctx, "Lesson prompts - one for each syllabus point")
        self.codes: list[str] = []
        self.wording: dict[str, str] = {}
        self.subject = QComboBox()
        for code, name in SUBJECT_NAMES.items():
            self.subject.addItem(name, code)
        self.left.insertWidget(0, self.subject)
        self.have = label("", "Muted")
        self.have.setWordWrap(True)
        self.right.addWidget(self.have)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("The lesson prompt appears here. You can correct it before approving.")
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setPlaceholderText("The AI's notes for you: what is missing, what it added, what disagrees.")
        self.right.addWidget(self.text, 3)
        self.right.addWidget(label("Notes for the approver (not sent to students)", "Muted"))
        self.right.addWidget(self.notes, 1)
        self.approve_btn = button("Approve", "Primary", self._approve)
        self.right.addLayout(hrow(None, self.approve_btn))
        self.subject.currentIndexChanged.connect(lambda *_: self._fill())
        self.items.currentRowChanged.connect(self._select)
        self._fill()

    def code(self) -> str:
        row = self.items.currentRow()
        return self.codes[row] if 0 <= row < len(self.codes) else ""

    def _fill(self, after: str = ""):
        objs = curriculum.objectives(self.ctx.db, self.subject.currentData())
        self.codes = [o["lo_code"] for o in objs]
        self.wording = {o["lo_code"]: o["lo_text"] for o in objs}
        done = lessonprompt.approved_codes(master_folder(self.ctx))
        self.items.blockSignals(True)
        self.items.clear()
        for c in self.codes:
            it = QListWidgetItem(f"{'Approved - ' if c in done else ''}{c}  {self.wording[c]}")
            it.setToolTip(self.wording[c])
            self.items.addItem(it)
        self.items.blockSignals(False)
        self.total.setText(f"{sum(1 for c in self.codes if c in done)} of {len(self.codes)} approved in "
                           f"{self.subject.currentText()}.")
        start = self.codes.index(after) + 1 if after in self.codes else 0
        order = list(range(start, len(self.codes))) + list(range(start))
        row = next((i for i in order if self.codes[i] not in done), 0)
        self.items.setCurrentRow(row)
        self._select(row)

    def _select(self, row: int):
        self.waiting = False
        code = self.code()
        self.copy_btn.setEnabled(bool(code))
        self.paste_btn.setEnabled(bool(code))
        self.result.setText("")
        self.notes.clear()
        self.text.clear()
        if not code:
            self.have.setText("")
            self.approve_btn.setEnabled(False)
            self._set_next("there are no syllabus points for this subject.")
            return
        try:
            mat = lessonprompt.material(self.ctx.db, self.ctx.settings, code)
            old = lessonprompt.approved(master_folder(self.ctx), code)
        except Exception as exc:  # noqa: BLE001
            show_error(self, "This syllabus point could not be read.", exc)
            return
        missing = [name for key, name in lessonprompt.PARTS if not mat[key]]
        self.have.setText(f"<b>{code}</b>: {self.wording[code]}<br>Found: {lessonprompt.counts(mat)}."
                          + (f" <span style='color:#b42318'>Nothing yet for: {', '.join(missing)}.</span>"
                             if missing else ""))
        self.text.setPlainText(old)
        self.approve_btn.setEnabled(bool(old))
        prov = (self.ctx.settings.get("providers") or {}).get(self.subject.currentData(), "chatgpt")
        self.provider.setCurrentIndex(max(0, self.provider.findData(prov)))
        self._set_next("this one is approved. To redo it, press <b>Copy prompt &amp; open AI</b>." if old
                       else "press <b>Copy prompt &amp; open AI</b>.")

    def build_prompt(self) -> str:
        return lessonprompt.generation_prompt(self.ctx.db, self.ctx.settings, self.code())

    def take(self, text: str):
        body, notes = lessonprompt.parse_answer(text)
        self.text.setPlainText(body)
        self.notes.setPlainText(notes or "(the AI wrote no notes)")
        self.approve_btn.setEnabled(True)
        self.result.setText(f"{len(body):,} characters.")
        self._set_next("read it and the notes below, correct anything wrong, then press <b>Approve</b>.")

    def _approve(self):
        code, folder = self.code(), master_folder(self.ctx)
        body = self.text.toPlainText().strip()
        reason = ""
        try:
            old = lessonprompt.approved(folder, code)
            if old and old != body:
                reason, ok = QInputDialog.getText(self, "Replace the approved prompt",
                                                  f"{code} already has an approved prompt. The old one is kept.\n"
                                                  "Why are you replacing it?")
                if not ok or not reason.strip():
                    return
            lessonprompt.approve(self.ctx.db, folder, code, body, reason)
        except Exception as exc:  # noqa: BLE001
            show_error(self, "Not approved.", exc)
            return
        QGuiApplication.clipboard().clear()
        self._fill(after=code)
        self.result.setText(f"<b>{code} approved.</b> Students get it after you publish to the server "
                            "(Settings &gt; Premium credits).")
