"""Settings > Consent on a learner's computer, and the UPI top-up window (CamJr).

A computer has no account of its own - a parent signs in with Google and links it to their child
(app/ui/account_ui.py); "Account..." opens that. Nothing here holds a key: the learner's app only ever has its
own account token.

Top up (0.16.8, opened from the Credits page): the server makes a Razorpay UPI QR code (0.65.1) or, if Razorpay
refuses, a payment link for the chosen amount; this window shows it as a QR code. The window asks the server every
few seconds until Razorpay says it was paid, then shows a receipt with the new balance.
0.65.2: four screens - choose an amount (with the balance after), scan to pay (steps, a live countdown, a calm note
when the payment has not arrived yet), paid (receipt) and expired.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QDialog, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QLayout, QSizePolicy, QStackedWidget,
                               QVBoxLayout, QWidget)

from app.premium import rupees
from app.premium.client import PremiumError, client_for
from app.ui.widgets import button, card, hrow, label, run_responsive, warn


class ConsentCard:
    """Settings > Consent (0.26.0): the account this computer is linked to - it can only be linked with consent.
    Credits live on the Credits page."""

    def __init__(self, page):
        self.page = page
        self.ctx = page.ctx
        self.frame, lay = card("Consent")
        self.state = label("")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        self.account_btn = button("Account...", None, self.open_account,
                                  "A parent signs in with Google to see or take back consent, or remove a computer")
        lay.addLayout(hrow(None, self.account_btn))

    def refresh(self):
        from app.core import content
        learner = content.role(self.ctx.settings) != "studio"
        self.frame.setVisible(learner)
        if not learner:
            return
        c = client_for(self.ctx)
        if c.is_linked():
            self.state.setText(f"Consent given for <b>{c.student_name() or c.saved_account()}</b>.")
        else:
            self.state.setText("No consent yet. A parent or guardian signs in with Google under <b>Account...</b>.")

    def open_account(self):
        from app.ui.account_ui import AccountDialog, open_gate
        AccountDialog(self.page, self.ctx, gate=False).exec()
        if not client_for(self.ctx).is_linked():
            open_gate(self.page.window(), self.ctx)          # this computer was removed: CamJr locks until it is linked again
        self.refresh()


def qr_pixmap(text: str, scale: int = 5) -> QPixmap | None:
    """A QR code of text, or None if the QR library is missing."""
    try:
        import io

        import segno
    except ImportError:
        return None
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="png", scale=scale, border=2)
    pm = QPixmap()
    pm.loadFromData(buf.getvalue(), "PNG")
    return pm


def qr_svg(text: str) -> str:
    """A QR code of text as a picture address a web page can show (empty if the QR library is missing)."""
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(text, error="m").svg_data_uri(scale=6, border=2)


def show_qr(lab: QLabel, url: str) -> None:
    """Put the QR code of url in lab, sized exactly to the picture so it can never spill onto the text below."""
    pm = qr_pixmap(url)
    if pm is not None:
        lab.setText("")
        lab.setPixmap(pm)
        lab.setFixedSize(pm.size() + QSize(8, 8))
    else:
        lab.setPixmap(QPixmap())
        lab.setMinimumSize(0, 0)
        lab.setMaximumSize(16777215, 16777215)
        lab.setWordWrap(True)
        lab.setText(f"<a href='{url}'>{url}</a>")
        lab.setOpenExternalLinks(True)


def _plain(paise) -> str:
    return rupees(paise).replace(".00", "")


class TopupDialog(QDialog):
    POLL_MS = 5000
    LINK_SECONDS = 3600              # the code and the link work for one hour
    GIVE_UP_TICKS = 12 * 60          # one hour of 5-second checks
    LOW_SECONDS = 300                # the countdown turns amber for the last five minutes

    def __init__(self, parent, client, account):
        super().__init__(parent)
        self.client = client
        self.acc = account
        self.link = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.ticks = 0
        self.amount = None
        self.left = 0
        self.manual_check = False
        self.setWindowTitle("Top up with UPI")
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        self.stack = QStackedWidget()
        v.addWidget(self.stack)
        self.p_choose = self._build_choose()
        self.p_pay = self._build_pay()
        self.p_done = self._build_done()
        self.p_expired = self._build_expired()
        for page in (self.p_choose, self.p_pay, self.p_done, self.p_expired):
            self.stack.addWidget(page)
        self.stack.currentChanged.connect(self._fit)
        self._fit()
        self.timer = QTimer(self)
        self.timer.setInterval(self.POLL_MS)
        self.timer.timeout.connect(self._tick)
        self.clock = QTimer(self)
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self._second)

    # ------------------------------------------------------------ pages
    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        return w, lay

    def _build_choose(self) -> QWidget:
        w, lay = self._page()
        top = self.acc.topup
        lay.addWidget(label("Add credit", "H2"))
        lay.addWidget(label(f"Account <b>{self.acc.account}</b> · Balance <b>{rupees(self.acc.balance_paise)}</b>", "Muted"))
        lay.addWidget(label("Choose an amount", "Small"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.amount_btns = []
        for i, amt in enumerate(top.amounts_paise):
            b = button(_plain(amt), "Amount", lambda _=False, a=amt: self._select(a))
            b.setCheckable(True)
            b.setMinimumHeight(52)
            grid.addWidget(b, i // 2, i % 2)
            self.amount_btns.append((amt, b))
        lay.addLayout(grid)
        self.other = QDoubleSpinBox()
        self.other.setRange(top.min_paise / 100, top.max_paise / 100)
        self.other.setPrefix("₹ ")
        self.other.setDecimals(0)
        self.other.setSingleStep(100)
        self.other.setMinimumHeight(36)
        self.other.setValue(max(top.min_paise / 100, 100))
        self.other.valueChanged.connect(lambda _v: self._select(round(self.other.value() * 100), other=True))
        lay.addLayout(hrow(label("Other amount"), self.other, None))
        lay.addWidget(label(f"From {_plain(top.min_paise)} to {_plain(top.max_paise)}", "Small"))
        self.after = label("", "Small")
        lay.addWidget(self.after)
        self.pay_btn = button("", "Primary", lambda: self.start(self.amount))
        self.pay_btn.setMinimumHeight(46)
        lay.addWidget(self.pay_btn)
        lay.addWidget(label("Use GPay, PhonePe, Paytm or BHIM. The full amount is added to your credit.", "Small"))
        lay.addStretch(1)
        first = top.amounts_paise[0] if top.amounts_paise else max(top.min_paise, 10000)
        self._select(first)
        return w

    def _build_pay(self) -> QWidget:
        w, lay = self._page()
        lay.setSpacing(10)
        back = button("← Change amount", "Ghost", self._back)
        lay.addLayout(hrow(back, None))
        self.pay_title = label("", "H2")
        lay.addWidget(self.pay_title)
        lay.addWidget(label("Scan with any UPI app", "Muted"))
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.qr, 0, Qt.AlignHCenter)
        self.howto = label("", None)
        lay.addWidget(self.howto)
        box, bl = card()
        bl.setContentsMargins(14, 10, 14, 10)
        row = QHBoxLayout()
        self.dot = QLabel("●")
        self.dot.setStyleSheet("color: #1b7a4a;")
        self.status = label("Waiting for your payment")
        self.status.setStyleSheet("font-weight: 600;")
        self.clock_label = label("", "Small", wrap=False)
        row.addWidget(self.dot)
        row.addWidget(self.status, 1)
        row.addWidget(self.clock_label)
        bl.addLayout(row)
        lay.addWidget(box)
        self.note = label("", "Small")
        self.note.setVisible(False)
        lay.addWidget(self.note)
        self.check_btn = button("I've paid, check now", None, self._check_now)
        self.check_btn.setMinimumHeight(40)
        self.open_btn = button("Can't scan? Open the payment page", "Ghost", self.open_page)
        lay.addWidget(self.check_btn)
        lay.addWidget(self.open_btn, 0, Qt.AlignHCenter)
        lay.addWidget(label("Payments are processed by Razorpay. Your credit is added once, and only after the payment arrives.", "Small"))
        return w

    def _build_done(self) -> QWidget:
        w, lay = self._page()
        lay.setSpacing(12)
        icon = QLabel("✓")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(64, 64)
        icon.setStyleSheet("background: #dcefe9; color: #1b7a4a; border-radius: 32px; font-size: 30px; font-weight: 700;")
        lay.addWidget(icon, 0, Qt.AlignHCenter)
        self.done_title = label("", "H2")
        self.done_title.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.done_title)
        self.done_balance = label("", "Muted")
        self.done_balance.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.done_balance)
        box, bl = card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        self.receipt = {}
        for i, key in enumerate(("Paid with", "Amount", "Reference", "Date and time", "Account")):
            grid.addWidget(label(key, "Small"), i, 0)
            val = label("")
            val.setStyleSheet("font-weight: 600;")
            grid.addWidget(val, i, 1)
            self.receipt[key] = val
        grid.setColumnStretch(1, 1)
        bl.addLayout(grid)
        lay.addWidget(box)
        done = button("Done", "Primary", self.accept)
        done.setMinimumHeight(46)
        lay.addWidget(done)
        lay.addWidget(button("Add more credit", "Ghost", self._back), 0, Qt.AlignHCenter)
        lay.addStretch(1)
        return w

    def _build_expired(self) -> QWidget:
        w, lay = self._page()
        lay.setSpacing(12)
        lay.addWidget(label("This code has expired", "H2"))
        lay.addWidget(label("Codes work for one hour. Nothing was charged. If you paid a moment ago, your balance updates by itself "
                            "once the payment arrives. Choose an amount to get a new code.", "Muted"))
        again = button("Make a new code", "Primary", self._back)
        again.setMinimumHeight(46)
        lay.addWidget(again)
        lay.addStretch(1)
        return w

    def _fit(self, *_):
        """Size the window to the page showing (QR code and text included), not to the tallest page."""
        cur = self.stack.currentWidget()
        for i in range(self.stack.count()):
            pg = self.stack.widget(i)
            pg.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred if pg is cur else QSizePolicy.Ignored)
        m = self.layout().contentsMargins()
        width = 460
        cl = cur.layout()
        cl.invalidate()
        cl.activate()
        inner = width - m.left() - m.right()
        h = cl.totalHeightForWidth(inner) if cl.hasHeightForWidth() else cl.totalMinimumSize().height()
        h = max(h, cl.totalMinimumSize().height())
        self.setFixedSize(width, h + m.top() + m.bottom())

    # ------------------------------------------------------------ choose
    def _select(self, amount_paise: int, other: bool = False):
        self.amount = int(amount_paise)
        for amt, b in self.amount_btns:
            b.setChecked(amt == self.amount and not other)
        if not other:
            self.other.blockSignals(True)
            self.other.setValue(min(max(self.amount / 100, self.other.minimum()), self.other.maximum()))
            self.other.blockSignals(False)
        self.pay_btn.setText(f"Pay {_plain(self.amount)} with UPI")
        self.after.setText(f"Balance after: <b>{rupees(self.acc.balance_paise + self.amount)}</b>")

    def _back(self):
        self.timer.stop()
        self.clock.stop()
        self.stack.setCurrentWidget(self.p_choose)

    # ------------------------------------------------------------ steps
    def start(self, amount_paise: int):
        try:
            self.link = run_responsive(self.client.start_topup, int(amount_paise), busy_text="Making the payment code...",
                                       parent=self)
        except PremiumError as exc:
            warn(self, "Top up", str(exc))
            return
        self.amount = int(self.link.get("amount_paise") or amount_paise)
        upi = self.link.get("upi")
        show_qr(self.qr, upi or self.link["url"])
        amt = rupees(self.link["amount_paise"])
        self.pay_title.setText(f"Pay {_plain(self.link['amount_paise'])}")
        if upi:        # a real UPI QR: any UPI app opens straight on the payment
            self.howto.setText("<b>1</b>&nbsp; Open GPay, PhonePe, Paytm or BHIM on your phone<br>"
                               "<b>2</b>&nbsp; Choose <b>Scan any QR code</b><br>"
                               f"<b>3</b>&nbsp; Pay <b>{amt}</b>")
            self.open_btn.setVisible(bool(self.link.get("url")))
        else:
            self.howto.setText(f"Pay <b>{amt}</b>: scan this code with your phone's camera, or click <b>Open payment page</b> - "
                               "it shows a UPI QR code for GPay, PhonePe, Paytm or BHIM.")
            self.open_btn.setVisible(True)
        self.status.setText("Waiting for your payment")
        self.dot.setStyleSheet("color: #1b7a4a;")
        self.note.setVisible(False)
        self.manual_check = False
        self.ticks = 0
        self.left = self.LINK_SECONDS
        self._paint_clock()
        self.stack.setCurrentWidget(self.p_pay)
        self._fit()
        self.timer.start()
        self.clock.start()

    def open_page(self):
        if self.link and self.link.get("url"):
            QDesktopServices.openUrl(QUrl(self.link["url"]))

    def _say(self, text: str | None):
        """The small note under the status line; the window grows or shrinks with it."""
        if text:
            self.note.setText(text)
        self.note.setVisible(bool(text))
        self._fit()

    def _check_now(self):
        self.manual_check = True
        self.poll()

    def poll(self):
        if self.link and self.pending is None:
            self.pending = self.pool.submit(self.client.topup_status, self.link["id"])

    def _paint_clock(self):
        m, sec = divmod(max(self.left, 0), 60)
        self.clock_label.setText(f"{m}:{sec:02d} left")
        low = self.left <= self.LOW_SECONDS
        self.clock_label.setStyleSheet("color: #b45309; font-weight: 600;" if low else "")

    def _second(self):
        self.left -= 1
        self._paint_clock()
        if self.left <= 0:
            self._expire()

    def _expire(self):
        self.timer.stop()
        self.clock.stop()
        self.stack.setCurrentWidget(self.p_expired)

    def _tick(self):
        self.ticks += 1
        if self.pending is not None and self.pending.done():
            fut, self.pending = self.pending, None
            try:
                self._show(fut.result())
            except PremiumError as exc:
                self._say(f"Could not check yet ({exc}). Trying again...")
        elif self.pending is None:
            self.poll()
        if self.ticks > self.GIVE_UP_TICKS:
            self._expire()

    def _show(self, st: dict):
        status = st.get("status")
        if status == "paid":
            self.timer.stop()
            self.clock.stop()
            paid = int(st.get("amount_paise") or self.amount or 0)
            when = datetime.fromtimestamp(st["paid_at"]) if st.get("paid_at") else datetime.now()
            self.done_title.setText(f"{_plain(paid)} added")
            self.done_balance.setText(f"Your new balance is <b>{rupees(st.get('balance_paise'))}</b>")
            self.receipt["Paid with"].setText("UPI")
            self.receipt["Amount"].setText(rupees(paid))
            self.receipt["Reference"].setText(str(st.get("payment_id") or (self.link or {}).get("id") or ""))
            self.receipt["Date and time"].setText(when.strftime("%d %b %Y, %I:%M %p").lstrip("0"))
            self.receipt["Account"].setText(str(self.acc.account))
            self.stack.setCurrentWidget(self.p_done)
        elif status in ("expired", "cancelled"):
            self._expire()
        else:
            self.status.setText("Waiting for your payment")
            if self.manual_check:
                self._say("Not received yet. Banks can take a minute, so we keep checking. Please don't pay twice.")
                self.manual_check = False
            elif self.note.isVisibleTo(self):
                self._say(None)

    def done(self, r):
        self.timer.stop()
        self.clock.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().done(r)
