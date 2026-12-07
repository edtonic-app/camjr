"""CamJr Studio: Map book pages (register item 1b) - which textbook / workbook pages teach each objective.

One queue over all books: choose nothing, just press Copy, paste into the AI chat (with the pages PDF), copy the
answer back, look, press Save. The next pages come up by themselves, then the next book."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QStyledItemDelegate, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from app.config import PROVIDERS, SUBJECT_NAMES
from app.core import batch, curriculum, pagemap, repository
from app.ui.widgets import button, copy_to_clipboard, hrow, info, label, show_error


def open_pagemap(parent, ctx, source_id: int | None = None) -> None:
    if not pagemap.books(ctx.db):
        info(parent, "Map book pages", "No document is filed as a textbook or workbook yet. The AI step "
                                       "records what each document is.")
        return
    PageMapDialog(parent, ctx, source_id).exec()
    ctx.notify("repository")


class _Wrap(QStyledItemDelegate):
    """The teaching note must be readable in full before it is saved: rows grow to fit the second column."""

    def __init__(self, tree: QTreeWidget):
        super().__init__(tree)
        self.tree = tree

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignLeft | Qt.AlignTop

    def sizeHint(self, option, index):
        base = super().sizeHint(option, index)
        width = max(120, self.tree.columnWidth(index.column()) - 12)
        text = str(index.data() or "")
        box = option.fontMetrics.boundingRect(QRect(0, 0, width, 4000), Qt.TextWordWrap, text)
        return QSize(base.width(), max(base.height(), box.height() + 6))


class PageMapDialog(QDialog):
    def __init__(self, parent, ctx, source_id: int | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Map book pages to the syllabus")
        self.resize(1150, 720)
        self.books: list[dict] = []
        self.parts: list[tuple[int, int]] = []
        self.plan: pagemap.Plan | None = None
        self.pdf: Path | None = None
        self._own_clip = ""
        self.waiting = False
        self.applied = 0
        lay = QVBoxLayout(self)
        self.next = QLabel("")
        self.next.setWordWrap(True)
        self.next.setStyleSheet("QLabel{background:#fff4d6; color:#5c4100; border:1px solid #f0d58a; "
                                "border-radius:8px; padding:8px 12px; font-size:14px;}")
        lay.addWidget(self.next)
        self.total = label("", "Muted")
        lay.addWidget(self.total)
        body = QHBoxLayout()
        self.book_list = QListWidget()
        self.book_list.setFixedWidth(330)
        self.book_list.setWordWrap(True)
        self.book_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.part_list = QListWidget()
        self.part_list.setMaximumWidth(190)
        body.addWidget(self.book_list)
        body.addWidget(self.part_list)
        right = QVBoxLayout()
        self.provider = QComboBox()
        for key, pv in PROVIDERS.items():
            self.provider.addItem(pv["name"], key)
        self.attach = QCheckBox("Attach the original pages as a PDF")
        self.attach.setChecked(True)
        right.addLayout(hrow(QLabel("AI:"), self.provider, self.attach, None))
        self.subject = QComboBox()
        for code, name in SUBJECT_NAMES.items():
            self.subject.addItem(name, code)
        self.subject_row = QWidget()
        sl = QHBoxLayout(self.subject_row)
        sl.setContentsMargins(0, 0, 0, 0)
        for w in (QLabel("This book has no subject. It is:"), self.subject,
                  button("Set subject", "Primary", self._set_subject)):
            sl.addWidget(w)
        sl.addStretch(1)
        right.addWidget(self.subject_row)
        self.copy_btn = button("Copy prompt && open AI", "Primary", self._copy)
        self.pdf_btn = button("Show pages PDF", None, self._show_pdf)
        self.paste_btn = button("Paste AI answer", "Primary", lambda: self._paste())
        right.addLayout(hrow(self.copy_btn, self.pdf_btn, None, self.paste_btn))
        self.result = label("")
        right.addWidget(self.result)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Page / teaching note", "What it says"])
        self.tree.setWordWrap(True)
        self.tree.setTextElideMode(Qt.ElideNone)
        self.tree.setColumnWidth(0, 300)
        self.tree.setUniformRowHeights(False)
        self.tree.setItemDelegateForColumn(1, _Wrap(self.tree))
        self.tree.header().sectionResized.connect(lambda *_: self.tree.scheduleDelayedItemsLayout())
        right.addWidget(self.tree, 1)
        self.apply_btn = button("Save ticked", "Primary", self._apply)
        right.addLayout(hrow(None, self.apply_btn))
        body.addLayout(right, 1)
        lay.addLayout(body, 1)
        lay.addLayout(hrow(None, button("Close", None, self.accept)))
        self.book_list.currentRowChanged.connect(self._select_book)
        self.part_list.currentRowChanged.connect(self._select_part)
        QGuiApplication.clipboard().dataChanged.connect(self._clip_changed)
        self._fill_books(source_id)

    # ------------------------------------------------------------------ lists
    def book(self) -> dict | None:
        row = self.book_list.currentRow()
        return self.books[row] if 0 <= row < len(self.books) else None

    def part(self) -> tuple[int, int] | None:
        row = self.part_list.currentRow()
        return self.parts[row] if 0 <= row < len(self.parts) else None

    def _book_text(self, b: dict) -> str:
        state = b["why"] or ("done" if b["done"] else f"{b['pages_done']} of {b['pages']} {b['unit']}s")
        subject = SUBJECT_NAMES.get(b["subject_code"] or "", "?")
        return f"{b['title']}\n{subject} · {b['source_type']}\n{state}"

    def _fill_books(self, source_id: int | None = None):
        self.books = pagemap.books(self.ctx.db)
        self.book_list.blockSignals(True)
        self.book_list.clear()
        for b in self.books:
            self.book_list.addItem(QListWidgetItem(self._book_text(b)))
        self.book_list.blockSignals(False)
        self._show_total()
        row = next((i for i, b in enumerate(self.books) if b["source_id"] == source_id), None)
        if row is None:
            row = next((i for i, b in enumerate(self.books) if not b["done"] and not b["why"]), 0)
        self.book_list.setCurrentRow(row)

    def _show_total(self):
        p = pagemap.progress(self.ctx.db)
        self.total.setText(f"{p['pages_done']} of {p['pages']} pages mapped in {p['books']} book(s); "
                           f"{p['books_left']} book(s) still to do."
                           + (f" {p['skipped']} cannot be mapped (see the list)." if p["skipped"] else ""))

    def _select_book(self, row: int):
        b = self.book()
        self.parts = [] if not b or b["why"] else pagemap.plan_parts(self.ctx.db, b["source_id"])
        done = pagemap.done_pages(self.ctx.db, b["source_id"]).get(b["source_id"], set()) if b else set()
        self.part_list.blockSignals(True)
        self.part_list.clear()
        for a, z in self.parts:
            n = sum(1 for p in range(a, z + 1) if p in done)
            state = "Done - " if n == z - a + 1 else (f"{n} done - " if n else "")
            it = QListWidgetItem(f"{state}{b['unit']}s {a}-{z}")
            it.setData(Qt.UserRole, n == z - a + 1)
            self.part_list.addItem(it)
        self.part_list.blockSignals(False)
        if b:
            prov = (self.ctx.settings.get("providers") or {}).get(b["subject_code"] or "", "chatgpt")
            self.provider.setCurrentIndex(max(0, self.provider.findData(prov)))
        if self.parts:
            first = next((i for i in range(self.part_list.count()) if not self.part_list.item(i).data(Qt.UserRole)), 0)
            self.part_list.setCurrentRow(first)
            self._select_part(first)
        else:
            self._select_part(-1)

    def _select_part(self, row: int):
        self.plan = None
        self.pdf = None
        self.waiting = False
        self.tree.clear()
        self.apply_btn.setEnabled(False)
        self.pdf_btn.setEnabled(False)
        usable = self.part() is not None
        self.copy_btn.setEnabled(usable)
        self.paste_btn.setEnabled(usable)
        self.result.setText("")
        b = self.book()
        self.subject_row.setVisible(bool(b) and not b["subject_code"])
        if b and not b["subject_code"]:
            self._set_next("say which subject this book is, then press <b>Set subject</b>.")
            return
        if not usable:
            self._set_next(f"this document cannot be mapped: {b['why']}." if b and b["why"]
                           else "this document has no pages to map.")
            return
        if self.part_list.item(row).data(Qt.UserRole):
            self.result.setText("Already done. Running it again replaces the AI's links; your own decisions stay.")
        self._set_next(f"press <b>Copy prompt &amp; open AI</b> ({b['unit']}s {self.parts[row][0]}-{self.parts[row][1]}).")

    def _set_subject(self):
        b = self.book()
        if not b:
            return
        try:
            pagemap.set_subject(self.ctx.db, b["source_id"], self.subject.currentData())
        except repository.RepositoryError as exc:
            show_error(self, "The subject was not saved.", exc)
            return
        self.applied += 1
        self._fill_books(b["source_id"])
        self.ctx.notify("repository")

    def _set_next(self, text: str):
        self.next.setText("<b>Next:</b> " + text)

    # ------------------------------------------------------------------ copy and paste
    def _copy(self):
        b, p = self.book(), self.part()
        if not b or not p:
            return
        why, self.pdf = "", None
        try:
            if self.attach.isChecked():
                bp = batch.Part(b["source_id"], b["source_key"], b["title"], b["subject_code"], p[0], p[1],
                                self.part_list.currentRow() + 1, len(self.parts), b["stored_path"])
                self.pdf, why = batch.part_pdf_why(self.ctx.paths, bp, self.ctx.db, self.ctx.settings)
            text = pagemap.prompt(self.ctx.db, b["source_id"], p[0], p[1], self.pdf.name if self.pdf else "")
        except Exception as exc:  # noqa: BLE001
            show_error(self, "The prompt could not be prepared.", exc)
            return
        self._own_clip = text
        copy_to_clipboard(text)
        QDesktopServices.openUrl(QUrl(PROVIDERS[self.provider.currentData()]["url"]))
        self.pdf_btn.setEnabled(bool(self.pdf))
        self.result.setText("Prompt copied." + (
            f" <span style='color:#b42318'><b>No pages file:</b> {why}. The AI works from the text alone; pages "
            "that are pictures stay to be done.</span>" if why else ""))
        self.waiting = True
        self._set_next("in the AI chat, start a <b>new chat</b> and press <b>Ctrl+V</b>"
                       + (", then drag in the pages file (<i>Show pages PDF</i>)" if self.pdf else "")
                       + ". When the AI has answered, <b>copy its whole answer</b> - it appears here by itself.")

    def _show_pdf(self):
        if self.pdf and self.pdf.exists():
            import subprocess
            import sys
            if sys.platform == "win32":
                subprocess.Popen(f'explorer /select,"{self.pdf}"')  # noqa: S602,S607
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pdf.parent)))

    def _clip_changed(self):
        if not self.waiting:
            return
        text = QGuiApplication.clipboard().text() or ""
        if text and text != self._own_clip and "{" in text and '"pages"' in text:
            self._paste(text)

    def _paste(self, text: str | None = None):
        b, p = self.book(), self.part()
        if not b or not p:
            return
        text = text if isinstance(text, str) else (QGuiApplication.clipboard().text() or "")
        if not text.strip() or text == self._own_clip:
            self.result.setText("<span style='color:#b42318'>Copy the AI's whole answer first.</span>")
            self.waiting = True
            return
        try:
            self.plan = pagemap.plan(self.ctx.db, b["source_id"], p, text)
        except repository.RepositoryError as exc:
            self.result.setText(f"<span style='color:#b42318'><b>Not usable:</b> {exc}</span>")
            self.waiting = True
            self._set_next("ask the AI <i>\"Please send the complete result again as one JSON object in a code "
                           "block\"</i>, then copy its answer.")
            return
        self.waiting = False
        self._show_plan()

    def _show_plan(self):
        pl, b = self.plan, self.book()
        wording = {o["lo_code"]: o["lo_text"] for o in curriculum.objectives(self.ctx.db, b["subject_code"])}
        self.tree.clear()
        for code, note in sorted(pl.notes.items()):
            top = QTreeWidgetItem([f"How the book teaches {code}", wording.get(code, "")])
            self.tree.addTopLevelItem(top)
            for key, title, *_ in pagemap.NOTE_FIELDS:
                if note.get(key):
                    row = QTreeWidgetItem([title, note[key]])
                    row.setToolTip(1, note[key])
                    top.addChild(row)
            top.setExpanded(True)
        for page in pl.pages:
            xs = [x for x in pl.links if x.page == page]
            top = QTreeWidgetItem([f"{b['unit'].capitalize()} {page}" + ("" if xs else " - nothing from the syllabus"), ""])
            self.tree.addTopLevelItem(top)
            for x in xs:
                low = "  [low confidence - waits for you]" if x.confidence == "low" else ""
                it = QTreeWidgetItem([f"{x.lo_code} ({x.role}){low}", wording.get(x.lo_code, "")])
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Checked)
                it.setData(0, Qt.UserRole, id(x))
                it.setToolTip(0, wording.get(x.lo_code, ""))
                it.setToolTip(1, wording.get(x.lo_code, ""))
                top.addChild(it)
            top.setExpanded(True)
        if pl.problems:
            g = QTreeWidgetItem([f"Left out ({len(pl.problems)})", ""])
            self.tree.addTopLevelItem(g)
            for msg in pl.problems:
                g.addChild(QTreeWidgetItem([msg, msg]))
            g.setExpanded(True)
        missing = pl.missing
        self.result.setText(f"<b>{len(pl.links)}</b> link(s) on {len(pl.pages)} page(s)."
                            + (f" <span style='color:#b42318'><b>{len(missing)} page(s) not answered</b> - they stay "
                               "to be done.</span>" if missing else ""))
        self.apply_btn.setEnabled(True)
        self._set_next("look through the list (untick anything wrong), then press <b>Save ticked</b>.")

    def _ticked(self):
        by_id = {id(x): x for x in self.plan.links}
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                it = g.child(j)
                x = by_id.get(it.data(0, Qt.UserRole))
                if x is not None:
                    x.selected = it.checkState(0) == Qt.Checked

    def _apply(self):
        if not self.plan:
            return
        self._ticked()
        try:
            res = pagemap.apply(self.ctx.db, self.plan, auto=bool(self.ctx.settings.get("auto_accept", True)))
        except Exception as exc:  # noqa: BLE001
            show_error(self, "Nothing was saved.", exc)
            return
        self.applied += 1
        sid = self.plan.source_id
        QGuiApplication.clipboard().clear()
        msg = (f"<b>Saved:</b> {res['accepted']} link(s) accepted"
               + (f", {res['needs_you']} waiting for you (Curriculum &gt; the syllabus point)" if res["needs_you"] else "")
               + f", {res['pages']} page(s) done.")
        now = next((b for b in pagemap.books(self.ctx.db) if b["source_id"] == sid), None)
        self._fill_books(sid if now and not now["done"] else None)
        if all(b["done"] or b["why"] for b in self.books):
            self.result.setText(msg + "<br><br><b>Every book is mapped.</b>")
            self._set_next("press <b>Close</b>, then publish to the server so lessons use the pages.")
            return
        self.result.setText(msg)
        self.ctx.notify("repository")

    def done(self, r):
        self.waiting = False
        try:
            QGuiApplication.clipboard().dataChanged.disconnect(self._clip_changed)
        except (RuntimeError, TypeError):
            pass
        super().done(r)
        if self.applied:
            from app.ui.content_ui import auto_publish
            auto_publish(self.parent(), self.ctx, "Mapped book pages to the syllabus")
