"""Sign-in, consent and linked computers (item G, 0.17.0; owner 6 Dec 2026).

A learner's computer has no account of its own. A parent or guardian signs in with Google (in the browser), adds
the child, reads and agrees to the consent notice, pays a small UPI amount (it becomes the child's credit) and links
this computer to the child. The law (India's DPDP Act) needs a parent's consent for anyone under 18.

  AccountDialog(gate=True)   the first start, or after a computer was removed: CamJr stays closed until a computer is
                             linked. The only other way out is Quit. It is the welcome window: the brand on the left, the
                             steps on the right, and after paying a parent with one child is linked by itself (0.38.0).
  AccountDialog(gate=False)  Settings > Account: add a child, link this computer, remove computers, take consent back.
  ensure_linked(win, ctx)    called once after the window opens (learner edition only).

The parent's sign-in (a token that lasts an hour) is kept in memory in this dialog and nowhere else: the child's
computer never holds the parent's keys.
"""
from __future__ import annotations

import platform
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from app.core import brand
from app.config import resource_path
from app.premium import rupees
from app.premium.client import PremiumError, client_for
from app.ui import intro_ui, webshell
from app.ui.premium_learner_ui import qr_pixmap
from app.ui.widgets import ask, button, hrow, info, label, run_responsive, warn

POLL_MS = 2000
SIGN_IN_GIVE_UP = 10 * 60 * 1000 // POLL_MS         # the server forgets a sign-in after ten minutes
PAY_POLL_MS = 5000
PAY_GIVE_UP = 12 * 60                               # an hour of 5-second checks (the link lasts an hour)

NAVY, TEAL, LIGHT_TEAL, YELLOW, MIST = "#14305C", "#1B7A74", "#4FC3B8", "#FFD95A", "#EEF4F7"
# 0.38.0: the welcome window in the brand's colours (the first start only; Settings > Account keeps the app's theme)
_WELCOME_STYLE = f"""
QWidget#brandPanel {{ background: {NAVY}; }}
QWidget#brandPanel QLabel {{ color: #FFFFFF; background: transparent; }}
QWidget#setupPanel {{ background: #FFFFFF; }}
QWidget#setupPanel QLabel, QWidget#setupPanel QCheckBox {{ color: {NAVY}; background: transparent; }}
QWidget#setupPanel QLabel#Small {{ color: #5B6577; }}
QWidget#setupPanel QScrollArea, QWidget#setupPanel QScrollArea > QWidget > QWidget {{ background: #FFFFFF; }}
QWidget#setupPanel QLineEdit, QWidget#setupPanel QSpinBox {{ background: #FFFFFF; color: {NAVY}; border: 1px solid #C5D2DC; border-radius: 8px; padding: 7px 10px; }}
QWidget#setupPanel QFrame#Card {{ background: {MIST}; border: 1px solid #DBE3EA; border-radius: 12px; }}
QWidget#setupPanel QPushButton {{ background: #FFFFFF; color: {NAVY}; border: 1px solid #C5D2DC; border-radius: 10px; padding: 9px 18px; }}
QWidget#setupPanel QPushButton#Primary {{ background: {TEAL}; color: #FFFFFF; border: 1px solid {TEAL}; font-weight: 600; }}
QWidget#setupPanel QPushButton#Primary:disabled {{ background: #B9D3D1; border-color: #B9D3D1; }}
QWidget#setupPanel QPushButton#Link {{ border: 0; color: {TEAL}; padding: 6px 4px; font-weight: 600; }}
QWidget#setupPanel QCheckBox::indicator {{ width: 16px; height: 16px; border: 2px solid #5B6577; border-radius: 4px; background: #FFFFFF; }}
QWidget#setupPanel QCheckBox::indicator:checked {{ background: {TEAL}; border-color: {TEAL}; image: url(TICK); }}
QWidget#setupPanel QLabel#offerBox {{ background: {MIST}; border-radius: 10px; padding: 12px 14px; }}
"""
_STEPS = ("Sign in", "Add child", "Agree", "Pay", "Ready")


def _short(paise) -> str:
    p = int(paise or 0)
    return f"₹{p // 100:,}" if p % 100 == 0 else rupees(p)


def offer_line(offer: dict | None) -> str:
    """What to tell the parent about the welcome offer after linking ('' when there is nothing to say)."""
    if not offer:
        return ""
    if offer.get("paise"):
        return f"Welcome offer: {_short(offer['paise'])} of extra credit was added."
    return {
        "used": "The welcome credit is given once for each parent, UPI ID and computer. It has been given before, so it is not added again.",
        "not_upi": "The welcome credit needs a payment by UPI, so it is not added.",
        "limit": "This month's welcome offer is full, so it is not added.",
        "unchecked": "The welcome credit could not be checked just now. Write to privacy@edtonic.com if you think it should be added.",
    }.get(str(offer.get("refused") or ""), "")


_CONSENT_TEXT = {
    "none": "Consent not given yet",
    "agreed": "Agreed - waiting for the payment",
    "active": "Consent given",
}


def _ago(ts) -> str:
    if not ts:
        return "never"
    secs = max(0, int(datetime.now(timezone.utc).timestamp()) - int(ts))
    if secs < 120:
        return "just now"
    if secs < 7200:
        return f"{secs // 60} minutes ago"
    if secs < 172800:
        return f"{secs // 3600} hours ago"
    return f"{secs // 86400} days ago"


class AccountDialog(QDialog):
    def __init__(self, parent, ctx, gate: bool = False):
        super().__init__(parent)
        self.ctx = ctx
        self.gate = gate
        self.client = client_for(ctx)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.ptoken: str | None = None
        self.email = ""
        self.me: dict = {}
        self.legacy_paise = 0
        self.notice: dict | None = None
        self.signin = None
        self.pending = None
        self.ticks = 0
        self.child: dict | None = None          # the child being set up (consent page)
        self.show_waiting = False
        self.pay: dict | None = None
        self.quit_requested = False
        self.setWindowTitle("Welcome to CamJr" if gate else "Account")
        self.notice_future = None
        self.auto_link: str | None = None       # the account just paid for: this computer is linked to it by itself
        self.setModal(True)
        self.stack = QStackedWidget()
        self.steps: list[QLabel] = []
        if gate:
            self._build_welcome_frame()
        else:
            self.resize(640, 640)
            QVBoxLayout(self).addWidget(self.stack)
        self.p_sign = self._build_sign()
        self.p_kids = self._build_kids()
        self.p_add = self._build_add()
        self.p_consent = self._build_consent()
        self.p_pay = self._build_pay()
        self.p_ready = self._build_ready()
        for w in (self.p_sign, self.p_kids, self.p_add, self.p_consent, self.p_pay, self.p_ready):
            self.stack.addWidget(w)
        self.stack.currentChanged.connect(self._mark_step)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.mode = ""                            # which poll is running: "signin" or "pay"
        self.show_sign()
        if gate:
            self._mark_step()
            self._fetch_notice()

    # ------------------------------------------------------------ the welcome window (first start)
    def _build_welcome_frame(self) -> None:
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1040, area.width() - 40), min(680, area.height() - 60))
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        left = QWidget()
        left.setObjectName("brandPanel")
        left.setAttribute(Qt.WA_StyledBackground)
        left.setFixedWidth(min(400, self.width() * 2 // 5))
        lv = QVBoxLayout(left)
        lv.setContentsMargins(36, 34, 36, 26)
        lv.setSpacing(16)
        mark = QLabel()
        icon = QPixmap(str(resource_path("data/icon.png")))
        if not icon.isNull():
            mark.setPixmap(icon.scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        word = QLabel(f"<span style='font-size:24pt; font-weight:800'>Cam<span style='color:{YELLOW}'>Jr</span></span>")
        lv.addLayout(hrow(mark, word, None, spacing=12))
        head = label("<span style='font-size:19pt; font-weight:700'>A patient tutor for Cambridge Checkpoint</span>")
        lv.addSpacing(10)
        lv.addWidget(head)
        lv.addWidget(label(f"<span style='color:{LIGHT_TEAL}; font-weight:600'>Year 9 · Mathematics · English · Science</span>"))
        lv.addSpacing(8)
        for title, text in (("Learns by doing", "The tutor asks, listens and gives hints, and works it through in a notebook."),
                            ("Shows what to practise", "After each lesson you see what went well and what to work on next."),
                            ("Parents stay in charge", "You set it up once, and you can take your consent back.")):
            lv.addWidget(label(f"<span style='color:{LIGHT_TEAL}'>✓</span>&nbsp; <b>{title}</b><br>"
                               f"<span style='color:#C3CDE0'>{text}</span>"))
        lv.addStretch(1)
        lv.addWidget(label("<span style='color:#97A6C4'>" + brand.html("by Edtonic") + "</span>"))
        row.addWidget(left)
        right = QWidget()
        right.setObjectName("setupPanel")
        right.setAttribute(Qt.WA_StyledBackground)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(44, 20, 44, 20)
        rv.setSpacing(10)
        self.video_btn = button("▶  Parent video (optional)", "Link", self._parent_video)
        self.video_btn.setVisible(webshell.usable())
        rv.addLayout(hrow(None, self.video_btn))
        bar = QHBoxLayout()
        bar.setSpacing(6)
        for name in _STEPS:
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignCenter)
            self.steps.append(lab)
            bar.addWidget(lab, 1)
        rv.addLayout(bar)
        rv.addSpacing(6)
        rv.addWidget(self.stack, 1)
        row.addWidget(right, 1)
        style = _WELCOME_STYLE.replace("TICK", resource_path("data/tick.svg").as_posix())
        left.setStyleSheet(style)
        right.setStyleSheet(style)

    def _mark_step(self, *_args) -> None:
        if not self.steps:
            return
        pages = {self.p_sign: 0, self.p_kids: 1, self.p_add: 1, self.p_consent: 2, self.p_pay: 3, self.p_ready: 4}
        at = pages.get(self.stack.currentWidget(), 0)
        for i, lab in enumerate(self.steps):
            line, colour = (TEAL, NAVY) if i == at else ("#9CC9C5", "#5B6577") if i < at else ("#DBE3EA", "#5B6577")
            lab.setStyleSheet(f"border-bottom: 3px solid {line}; color: {colour}; padding: 4px 0; font-weight: {700 if i == at else 500};")

    def _fetch_notice(self) -> None:
        """The amount and the offer come from the server: asked quietly while the welcome page is read."""
        self.notice_future = self.pool.submit(self.client.notice)
        QTimer.singleShot(300, self._notice_arrived)

    def _notice_arrived(self) -> None:
        fut = self.notice_future
        if fut is None:
            return
        if not fut.done():
            QTimer.singleShot(300, self._notice_arrived)
            return
        self.notice_future = None
        try:
            self.notice = fut.result()
        except PremiumError:
            return                                  # offline: asked again on the consent page
        amount = self.notice.get("consent_paise")
        if amount and self.steps:
            self.steps[3].setText(f"Pay {_short(amount)}")
        offer = self.notice.get("offer") or {}
        if offer.get("offer_paise") and hasattr(self, "offer_box"):
            self.offer_box.setText(f"<b>Pay {_short(amount)}, get {_short(offer['offer_paise'])} credit.</b><br>"
                                   "The payment confirms that an adult is giving consent. The welcome offer is given once per parent.")
            self.offer_box.setVisible(True)

    def _parent_video(self) -> None:
        n = self.notice or {}
        intro_ui.play(self, self.ctx.settings, "parent", offer=1 if n.get("offer") else None,
                      pay=_short(n["consent_paise"]) if n.get("consent_paise") else None)

    # ------------------------------------------------------------ helpers
    def _call(self, fn, *args, busy="Please wait..."):
        """Run a server call with a small waiting box. Returns the result, or None after showing the problem."""
        try:
            return run_responsive(fn, *args, busy_text=busy, parent=self)
        except PremiumError as exc:
            if exc.code == "parent_signed_out":
                self.ptoken = None
                self.show_sign("Your sign-in has run out. Please sign in with Google again.")
            else:
                warn(self, "CamJr", str(exc))
            return None

    def _page(self, title: str, intro: str = "") -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        lay.addWidget(label(title, "H2"))
        if intro:
            lay.addWidget(label(intro, "Small"))
        return w, lay

    def _quit_or_close(self) -> None:
        if self.gate:
            self.reject()
        else:
            self.accept()

    # ------------------------------------------------------------ page 1: sign in with Google
    def _build_sign(self) -> QWidget:
        w, lay = self._page("Set up CamJr" if self.gate else "Parent sign-in")
        self.sign_intro = label("", "Small")
        lay.addWidget(self.sign_intro)
        self.offer_box = label("", "offerBox")
        self.offer_box.setVisible(False)
        lay.addWidget(self.offer_box)
        self.sign_status = label("")
        lay.addWidget(self.sign_status)
        self.sign_btn = button("Sign in with Google", "Primary", self.start_sign_in)
        self.sign_again = button("Open the sign-in page again", None, self._open_again)
        self.sign_cancel = button("Cancel", None, self._cancel_sign_in)
        self.quit_btn = button("Quit CamJr" if self.gate else "Close", None, self._quit_or_close)
        lay.addStretch(1)
        if self.gate:
            links = label(f"Sign-in opens in your web browser. <a href='https://edtonic.com/privacy' style='color:{TEAL}'>Privacy</a>"
                          f" · <a href='https://edtonic.com/terms' style='color:{TEAL}'>Terms</a><br>"
                          "Are you the student? Ask a parent to set this up.", "Small")
            links.setOpenExternalLinks(True)
            lay.addWidget(links)
        lay.addLayout(hrow(self.quit_btn, None, self.sign_again, self.sign_cancel, self.sign_btn))
        return w

    def show_sign(self, note: str = "") -> None:
        self.timer.stop()
        self.signin = None
        self.sign_intro.setText(
            "A <b>parent or guardian</b> does this once: sign in with Google, agree to how CamJr looks after your child's "
            "information, and pay to confirm. Your child does not need a Google account." if self.gate else
            "Sign in with Google to add a child, link or remove computers, or take your consent back.")
        self.sign_status.setText(note)
        for b in (self.sign_again, self.sign_cancel):
            b.setVisible(False)
        self.sign_btn.setVisible(True)
        self.sign_btn.setEnabled(True)
        self.stack.setCurrentWidget(self.p_sign)

    def start_sign_in(self) -> None:
        si = self._call(self.client.sign_in_start, busy="Starting the sign-in...")
        if si is None:
            return
        self.signin = si
        self._open_again()
        self.sign_status.setText("Finish signing in with Google in your browser. This window carries on by itself.")
        self.sign_btn.setVisible(False)
        self.sign_again.setVisible(True)
        self.sign_cancel.setVisible(True)
        self.ticks = 0
        self.mode = "signin"
        self.timer.start(POLL_MS)

    def _open_again(self) -> None:
        if self.signin:
            QDesktopServices.openUrl(QUrl(self.signin.url))

    def _cancel_sign_in(self) -> None:
        self.show_sign()

    def _signin_poll(self) -> None:
        if self.pending is not None:
            if not self.pending.done():
                return
            fut, self.pending = self.pending, None
            try:
                d = fut.result()
            except PremiumError:
                return                                  # offline for a moment: try again
            st = d.get("status")
            if st == "done":
                self.timer.stop()
                self.ptoken, self.email = d["parent_token"], d.get("email", "")
                self.signin = None
                self.load_kids()
            elif st in ("failed", "expired", "used"):
                self.show_sign("The sign-in did not work. Please try again.")
            return
        if self.signin is not None:
            self.pending = self.pool.submit(self.client.sign_in_poll, self.signin)

    # ------------------------------------------------------------ page 2: the children
    def _build_kids(self) -> QWidget:
        w, lay = self._page("Your children")
        self.kids_head = label("", "Small")
        lay.addWidget(self.kids_head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.kids_host = QWidget()
        self.kids_lay = QVBoxLayout(self.kids_host)
        self.kids_lay.setSpacing(10)
        scroll.setWidget(self.kids_host)
        lay.addWidget(scroll, 1)
        self.kids_note = label("", "Small")
        lay.addWidget(self.kids_note)
        self.add_btn = button("Add a child", "Primary", self.show_add)
        self.signout_btn = button("Sign out", None, lambda: self._sign_out())
        self.kids_quit = button("Quit CamJr" if self.gate else "Close", None, self._quit_or_close)
        lay.addLayout(hrow(self.kids_quit, self.signout_btn, None, self.add_btn))
        return w

    def _sign_out(self) -> None:
        self.ptoken, self.me = None, {}
        self.show_sign()

    def load_kids(self) -> None:
        me = self._call(self.client.parent_me, self.ptoken, busy="Loading your account...")
        if me is None:
            return
        self.me = me
        try:      # old credit this computer had before accounts existed (the server tells only when not yet linked)
            if not self.client.is_linked():
                self.legacy_paise = run_responsive(lambda: self.client.hello().legacy_balance_paise, parent=self)
        except PremiumError:
            pass
        self.render_kids()

    def _show_all_kids(self) -> None:
        self.show_waiting = True
        self.render_kids()

    def render_kids(self) -> None:
        while self.kids_lay.count():
            item = self.kids_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    w = item.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()
        kids = self.me.get("students") or []
        self.kids_head.setText(f"Signed in as <b>{self.email}</b>." + (
            "" if kids else " Add your child to get started."))
        linked = self.client.saved_account() if self.client.is_linked() else None
        # 0.26.0: from Settings only the accounts with consent are listed; the rest are one click away
        waiting = [] if self.gate else [k for k in kids if (k.get("consent") or "none") != "active"]
        for k in kids:
            if k not in waiting or self.show_waiting:
                self.kids_lay.addWidget(self._kid_card(k, linked))
        if waiting and not self.show_waiting:
            n = len(waiting)
            self.kids_lay.addLayout(hrow(button(f"Show {n} without consent", None, self._show_all_kids), None))
        self.kids_lay.addStretch(1)
        note = ""
        if self.legacy_paise > 0 and not linked:
            note = (f"This computer has {rupees(self.legacy_paise)} of credit from before accounts. It moves to the child "
                    "you link this computer to.")
        self.kids_note.setText(note)
        self.stack.setCurrentWidget(self.p_kids)

    def _kid_card(self, k: dict, linked_account: str | None) -> QFrame:
        f = QFrame()
        f.setObjectName("Card")
        lay = QVBoxLayout(f)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(6)
        title = f"<b>{k['first_name']}</b> · born {k['birth_year']}" + (" · own guardian" if k.get("adult") else "")
        lay.addWidget(label(title))
        consent = k.get("consent") or "none"
        lay.addWidget(label(_CONSENT_TEXT.get(consent, consent), "Small"))
        if consent != "active":
            lay.addLayout(hrow(None, button(f"Agree and pay {rupees(self.me.get('consent_paise'))}...", "Primary",
                                            lambda _=False, kid=k: self.show_consent(kid))))
        else:
            comps = k.get("computers") or []
            here = linked_account == k["account"]
            for c in comps:
                row = QHBoxLayout()
                used = f"last used {_ago(c.get('last_seen'))}" if c.get("last_seen") else "not used yet"
                row.addWidget(label(f"• {c.get('label') or 'A computer'} — {used}", "Small"), 1)
                row.addWidget(button("Remove", None, lambda _=False, c=c, kid=k: self.unlink(kid, c)))
                lay.addLayout(row)
            if not comps:
                lay.addWidget(label("No computer is linked yet.", "Small"))
            if here:
                lay.addWidget(label("<b>This computer is linked to " + k["first_name"] + ".</b>", "Small"))
            elif len(comps) < int(self.me.get("max_computers") or 3):
                lay.addLayout(hrow(None, button(f"Use this computer for {k['first_name']}", "Primary",
                                                lambda _=False, kid=k: self.link_here(kid))))
            else:
                lay.addWidget(label(f"{k['first_name']} already has {len(comps)} computers. Remove one to add this one.", "Small"))
        lay.addLayout(hrow(None, button("Take back consent and delete...", None, lambda _=False, kid=k: self.withdraw(kid))))
        return f

    def _link_paid_child(self) -> None:
        """0.38.0: after paying, a parent with one child has nothing more to press."""
        account, self.auto_link = self.auto_link, None
        kids = self.me.get("students") or []
        if not account or len(kids) != 1 or self.client.is_linked():
            return
        kid = kids[0]
        if kid.get("account") == account and kid.get("consent") == "active" \
                and len(kid.get("computers") or []) < int(self.me.get("max_computers") or 3):
            self.link_here(kid)

    def link_here(self, k: dict) -> None:
        name = (platform.node() or "").strip()[:40] or "A computer"
        claim = self.legacy_paise > 0
        h = self._call(self.client.parent_link, self.ptoken, k["account"], name, claim, busy="Linking this computer...")
        if h is None:
            return
        msg = f"This computer is now linked to {k['first_name']}."
        if h.moved_paise:
            msg += f"\n\nThe {rupees(h.moved_paise)} of credit this computer had moved to {k['first_name']}'s account."
        extra = offer_line(h.offer)
        if extra:
            msg += f"\n\n{extra}"
        self.legacy_paise = 0
        if self.gate:
            self.show_ready(k, h, msg)
        else:
            info(self, "CamJr", msg)
            self.load_kids()

    def unlink(self, k: dict, comp: dict) -> None:
        if not ask(self, "Remove this computer?", f"Remove \"{comp.get('label') or 'this computer'}\" from {k['first_name']}'s "
                   "account? CamJr on that computer will ask for a parent's sign-in again.", yes="Remove", no="Cancel"):
            return
        if self._call(self.client.parent_unlink, self.ptoken, comp["id"], busy="Removing...") is None:
            return
        self._after_change()

    def withdraw(self, k: dict) -> None:
        left = rupees(k.get("balance_paise"))
        if not ask(self, "Take back consent?",
                   f"This deletes {k['first_name']}'s profile and removes all of their computers. CamJr will stop working for them.\n\n"
                   f"Credit left ({left}) cannot be cashed out. Payment and credit records are kept, as the law and our accounts "
                   "need them, with a note that consent was given and taken back.\n\nTake back consent and delete?",
                   yes="Take back consent and delete", no="Cancel"):
            return
        if self._call(self.client.parent_withdraw, self.ptoken, k["account"], busy="Deleting...") is None:
            return
        self._after_change()

    def _after_change(self) -> None:
        """A computer was removed or consent withdrawn: is THIS computer still linked? If not, CamJr must lock."""
        try:
            if self.client.is_linked():
                run_responsive(self.client.hello, parent=self)      # asks the server; drops the link if it is gone
        except PremiumError:
            pass
        if not self.client.is_linked() and not self.gate:
            info(self, "CamJr", "This computer is no longer linked, so CamJr will ask for a parent's sign-in again.")
            self.accept()
            return
        self.load_kids()

    # ------------------------------------------------------------ page 3: add a child
    def _build_add(self) -> QWidget:
        w, lay = self._page("Add your child", "Only a first name and the year of birth. We use them to look after the account, nothing else.")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("First name")
        self.name_edit.setMaxLength(30)
        lay.addWidget(label("First name"))
        lay.addWidget(self.name_edit)
        year = datetime.now().year
        self.year_spin = QSpinBox()
        self.year_spin.setRange(year - 60, year - 8)
        self.year_spin.setValue(year - 14)
        if self.gate:                        # typed in; the welcome window's style has no room for the arrows
            self.year_spin.setButtonSymbols(QSpinBox.NoButtons)
        lay.addWidget(label("Year of birth"))
        lay.addWidget(self.year_spin)
        self.adult_box = QCheckBox("This learner is 18 or older and is their own guardian")
        lay.addWidget(self.adult_box)
        lay.addStretch(1)
        lay.addLayout(hrow(button("Back", None, self.render_kids), None, button("Continue", "Primary", self.add_child)))
        return w

    def show_add(self) -> None:
        self.name_edit.clear()
        self.adult_box.setChecked(False)
        self.stack.setCurrentWidget(self.p_add)
        self.name_edit.setFocus()

    def add_child(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            warn(self, "CamJr", "Please type your child's first name.")
            return
        d = self._call(self.client.parent_add_child, self.ptoken, name, self.year_spin.value(), self.adult_box.isChecked(),
                       busy="Adding...")
        if d is None:
            return
        self.me = d
        kid = (d.get("students") or [])[-1]
        self.show_consent(kid)

    # ------------------------------------------------------------ page 4: the notice and agreeing
    def _build_consent(self) -> QWidget:
        w, lay = self._page("Parent or guardian consent")
        self.consent_title = lay.itemAt(0).widget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        host = QWidget()
        self.notice_lay = QVBoxLayout(host)
        self.notice_lay.setSpacing(8)
        scroll.setWidget(host)
        lay.addWidget(scroll, 1)
        self.agree_box = QCheckBox("I am this child's parent or legal guardian. I have read this and I agree.")
        self.agree_box.toggled.connect(lambda on: self.agree_btn.setEnabled(on))
        lay.addWidget(self.agree_box)
        self.agree_btn = button("Agree and pay", "Primary", self.agree)
        self.agree_btn.setEnabled(False)
        lay.addLayout(hrow(button("Back", None, self.render_kids), None, self.agree_btn))
        return w

    def show_consent(self, kid: dict) -> None:
        if self.notice is None:
            self.notice = self._call(self.client.notice, busy="Loading...")
            if self.notice is None:
                return
        n = self.notice
        self.child = kid
        self.consent_title.setText(n.get("title") or "Parent or guardian consent")
        while self.notice_lay.count():
            item = self.notice_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.notice_lay.addWidget(label(f"<b>For {kid['first_name']}.</b> " + brand.html(str(n.get("intro") or ""))))
        for p in n.get("points") or []:
            self.notice_lay.addWidget(label("• " + str(p)))
        self.notice_lay.addStretch(1)
        self.agree_box.setChecked(False)
        self.agree_btn.setText(f"Agree and pay {rupees(n.get('consent_paise'))}")
        self.stack.setCurrentWidget(self.p_consent)

    def agree(self) -> None:
        if not self.child or not self.notice:
            return
        d = self._call(self.client.parent_consent, self.ptoken, self.child["account"], self.notice["version"],
                       busy="Making the payment link...")
        if d is None:
            return
        if d.get("status") == "active":
            self.load_kids()
            return
        self.pay = d
        self.show_pay()

    # ------------------------------------------------------------ page 5: paying
    def _build_pay(self) -> QWidget:
        w, lay = self._page("Pay to confirm", "")
        self.pay_title = lay.itemAt(0).widget()
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        self.qr.setMinimumHeight(260)
        lay.addWidget(self.qr)
        self.pay_how = label("", "Small")
        lay.addWidget(self.pay_how)
        self.pay_status = label("")
        lay.addWidget(self.pay_status)
        self.pay_open = button("Open payment page", "Primary", self._open_pay)
        self.pay_check = button("I've paid - check now", None, self._pay_check_now)
        lay.addStretch(1)
        lay.addLayout(hrow(button("Back", None, self._pay_back), None, self.pay_check, self.pay_open))
        return w

    def show_pay(self) -> None:
        d = self.pay or {}
        name = (self.child or {}).get("first_name", "")
        self.pay_title.setText("Pay to confirm")
        pm = qr_pixmap(d.get("url", ""))
        if pm is not None:
            self.qr.setPixmap(pm)
        else:
            self.qr.setText(f"<a href='{d.get('url', '')}'>{d.get('url', '')}</a>")
            self.qr.setOpenExternalLinks(True)
        offer = (self.notice or {}).get("offer") or {}
        more = f" With the welcome offer, {name} gets {_short(offer['offer_paise'])} of credit in total." if offer.get("offer_paise") else ""
        self.pay_how.setText(
            f"Pay <b>{rupees(d.get('amount_paise'))}</b> to confirm that a parent or guardian is giving consent for {name}. "
            "Scan the code with your phone's camera, or click <b>Open payment page</b> - it shows a UPI QR code for GPay, "
            f"PhonePe, Paytm or BHIM. The amount is added to {name}'s credit for the tutor.{more} The link works for one hour.")
        self.pay_status.setText("Waiting for the payment...")
        self.ticks = 0
        self.mode = "pay"
        self.timer.start(PAY_POLL_MS)
        self.stack.setCurrentWidget(self.p_pay)

    def _after_payment(self) -> None:
        if self.stack.currentWidget() is not self.p_pay:
            return                              # already moved on
        self.load_kids()
        self._link_paid_child()

    def _open_pay(self) -> None:
        if self.pay:
            QDesktopServices.openUrl(QUrl(self.pay["url"]))

    def _pay_back(self) -> None:
        self.timer.stop()
        self.load_kids()

    def _pay_check_now(self) -> None:
        if self.pending is None and self.child:
            self.pending = self.pool.submit(self.client.parent_consent_status, self.ptoken, self.child["account"])

    def _pay_poll(self) -> None:
        if self.mode != "pay":
            return
        if self.pending is not None:
            if not self.pending.done():
                return
            fut, self.pending = self.pending, None
            try:
                st = fut.result()
            except PremiumError as exc:
                if exc.code == "parent_signed_out":
                    self.timer.stop()
                    self.ptoken = None
                    self.show_sign("Your sign-in has run out. Please sign in with Google again.")
                else:
                    self.pay_status.setText(f"Could not check yet ({exc}). Trying again...")
                return
            if st.get("status") == "active":
                self.timer.stop()
                self.mode = ""                      # acted on once
                self.pay_status.setText("<b>Paid - thank you.</b> Consent is recorded.")
                self.auto_link = (self.child or {}).get("account")
                QTimer.singleShot(900, self._after_payment)
            elif st.get("payment") in ("expired", "cancelled"):
                self.timer.stop()
                self.pay_status.setText("This payment link has expired. Go back and choose Agree and pay again for a new one.")
            return
        self._pay_check_now()

    # ------------------------------------------------------------ page 6: ready (first start)
    def _build_ready(self) -> QWidget:
        w, lay = self._page("All set")
        self.ready_text = label("")
        lay.addWidget(self.ready_text)
        lay.addStretch(1)
        self.ready_btn = button("Start CamJr", "Primary", self.accept)
        lay.addLayout(hrow(None, self.ready_btn))
        return w

    def show_ready(self, kid: dict, h, msg: str) -> None:
        self.ready_text.setText(f"{msg}\n\nCredit for lessons: {rupees(h.balance_paise)}.\n\nNow hand the computer to {kid['first_name']}.")
        self.ready_text.setTextFormat(Qt.PlainText)
        self.stack.setCurrentWidget(self.p_ready)
        self.ready_btn.setFocus()

    # ------------------------------------------------------------ timers and closing
    def _tick(self) -> None:
        self.ticks += 1
        if self.mode == "signin":
            self._signin_poll()
            if self.ticks > SIGN_IN_GIVE_UP:
                self.show_sign("The sign-in took too long. Please try again.")
        elif self.mode == "pay":
            self._pay_poll()
            if self.ticks > PAY_GIVE_UP:
                self.timer.stop()
                self.pay_status.setText("Stopped waiting. If you paid, click <b>I've paid - check now</b>.")

    def reject(self) -> None:
        if self.gate and not self.client.is_linked():
            if not ask(self, "Quit CamJr?", "CamJr needs a parent or guardian to set it up before it can be used. Quit for now?",
                       yes="Quit CamJr", no="Stay"):
                return
            self.quit_requested = True
        super().reject()

    def done(self, r):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().done(r)


# ---------------------------------------------------------------------------------------------- start-up
def gate_enabled() -> bool:
    """The learner's app is locked until a computer is linked. Not in the Studio, not when running from source
    (unless asked), and not in the packaged build checks."""
    import os

    from app import edition
    if os.environ.get("CAMJR_NO_ACCOUNT_GATE") or os.environ.get("CAMJR_SELFTEST_WEB"):
        return False
    return edition.is_student() or bool(os.environ.get("CAMJR_REQUIRE_ACCOUNT"))


def ensure_linked(win, ctx) -> None:
    """Called once after the window shows. Linked and online: nothing to see (the server is asked quietly; if a parent
    removed this computer, the gate opens). Linked and offline: carry on. Not linked: ask the server (a reinstalled
    computer is recognised), otherwise open the gate."""
    if not gate_enabled():
        return
    client = client_for(ctx)
    if client.is_linked():
        pool = ThreadPoolExecutor(max_workers=1)
        fut = pool.submit(client.hello)
        timer = QTimer(win)

        def poll():
            if not fut.done():
                return
            timer.stop()
            pool.shutdown(wait=False)
            try:
                h = fut.result()
            except PremiumError:
                return                                   # offline: the saved link keeps working
            if not h.linked:
                open_gate(win, ctx)
        timer.timeout.connect(poll)
        timer.start(300)
        win._link_check_timer = timer
        return
    try:
        h = run_responsive(client.hello, busy_text="Checking this computer...", parent=win)
        if h.linked:
            check = getattr(win, "maybe_check_content", None)
            if check:
                check()                                  # a reinstalled computer
            return
    except PremiumError:
        pass                                             # offline or no server: the gate says what to do
    open_gate(win, ctx)


def open_gate(win, ctx) -> None:
    dlg = AccountDialog(win, ctx, gate=True)
    dlg.exec()
    if dlg.quit_requested or not client_for(ctx).is_linked():
        win.close()
        return
    check = getattr(win, "maybe_check_content", None)
    if check:
        check()                                          # 0.32.0: a new computer gets its topics straight away
