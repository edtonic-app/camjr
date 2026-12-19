"""Settings > Consent on a learner's computer, and the UPI top-up window (CamJr).

A computer has no account of its own - a parent signs in with Google and links it to their child
(app/ui/account_ui.py); "Account..." opens that. Nothing here holds a key: the learner's app only ever has its
own account token.

Top up (0.16.8, opened from the Credits page): the server makes a Razorpay payment link for the chosen amount;
this window shows it as a QR code and opens the payment page, where Razorpay shows its own UPI QR code. The
window asks the server every few seconds until Razorpay says it was paid, then shows the new balance.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QLabel, QLayout, QVBoxLayout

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


def qr_pixmap(text: str, scale: int = 6) -> QPixmap | None:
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


class TopupDialog(QDialog):
    POLL_MS = 5000
    GIVE_UP_TICKS = 12 * 60          # one hour of 5-second checks (the link expires after an hour)

    def __init__(self, parent, client, account):
        super().__init__(parent)
        self.client = client
        self.acc = account
        self.link = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.ticks = 0
        self.setWindowTitle("Top up with UPI")
        self.resize(460, 600)
        v = QVBoxLayout(self)
        v.setSizeConstraint(QLayout.SetMinimumSize)      # the window grows to fit the QR code and the text
        v.addWidget(label(f"Account <b>{account.account}</b> · balance now <b>{rupees(account.balance_paise)}</b>"))
        v.addWidget(label("Choose an amount:", "Small"))
        row = []
        for amt in account.topup.amounts_paise:
            row.append(button(rupees(amt).replace(".00", ""), "Primary", lambda _=False, a=amt: self.start(a)))
        if row:
            v.addLayout(hrow(*row, None))
        self.other = QDoubleSpinBox()
        self.other.setRange(account.topup.min_paise / 100, account.topup.max_paise / 100)
        self.other.setPrefix("₹ ")
        self.other.setDecimals(0)
        self.other.setValue(max(account.topup.min_paise / 100, 100))
        v.addLayout(hrow(label("Other amount"), self.other, button("Pay this", None, lambda: self.start(round(self.other.value() * 100))), None))
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        v.addWidget(self.qr, 0, Qt.AlignHCenter)
        self.howto = label("", "Small")
        self.howto.setWordWrap(True)
        v.addWidget(self.howto)
        self.status = label("")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self.open_btn = button("Open payment page", "Primary", self.open_page)
        self.check_btn = button("I've paid - check now", None, self.poll)
        self.open_btn.setVisible(False)
        self.check_btn.setVisible(False)
        v.addLayout(hrow(None, self.check_btn, self.open_btn))
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.timer = QTimer(self)
        self.timer.setInterval(self.POLL_MS)
        self.timer.timeout.connect(self._tick)

    # ------------------------------------------------------------ steps
    def start(self, amount_paise: int):
        try:
            self.link = run_responsive(self.client.start_topup, int(amount_paise), busy_text="Making the payment link...",
                                       parent=self)
        except PremiumError as exc:
            warn(self, "Top up", str(exc))
            return
        upi = self.link.get("upi")
        show_qr(self.qr, upi or self.link["url"])
        if upi:        # a real UPI QR: any UPI app opens straight on the payment
            self.howto.setText(f"Pay <b>{rupees(self.link['amount_paise'])}</b>: open GPay, PhonePe, Paytm or BHIM on your phone, "
                               "choose <b>Scan any QR code</b> and scan this one. "
                               "The credit is added as soon as the payment goes through. The code works for one hour.")
        else:
            self.howto.setText(f"Pay <b>{rupees(self.link['amount_paise'])}</b>: scan this code with your phone's camera, or "
                               "click <b>Open payment page</b> - it shows a UPI QR code for GPay, PhonePe, Paytm or BHIM. "
                               "The credit is added as soon as the payment goes through. The link works for one hour.")
        self.status.setText("Waiting for the payment...")
        self.open_btn.setVisible(bool(self.link.get("url")))
        self.check_btn.setVisible(True)
        self.ticks = 0
        self.timer.start()
        self.layout().activate()
        self.resize(self.width(), max(self.height(), self.layout().totalMinimumSize().height()))

    def open_page(self):
        if self.link:
            QDesktopServices.openUrl(QUrl(self.link["url"]))

    def poll(self):
        if self.link and self.pending is None:
            self.pending = self.pool.submit(self.client.topup_status, self.link["id"])

    def _tick(self):
        self.ticks += 1
        if self.pending is not None and self.pending.done():
            fut, self.pending = self.pending, None
            try:
                self._show(fut.result())
            except PremiumError as exc:
                self.status.setText(f"Could not check yet ({exc}). Trying again...")
        elif self.pending is None:
            self.poll()
        if self.ticks > self.GIVE_UP_TICKS:
            self.timer.stop()
            self.status.setText("Stopped waiting. If you paid, click <b>I've paid - check now</b>.")

    def _show(self, st: dict):
        status = st.get("status")
        if status == "paid":
            self.timer.stop()
            self.status.setText(f"<b>Paid - thank you.</b> New balance <b>{rupees(st.get('balance_paise'))}</b>.")
            self.open_btn.setVisible(False)
            self.check_btn.setVisible(False)
        elif status in ("expired", "cancelled"):
            self.timer.stop()
            self.status.setText("This payment link has expired. Choose an amount again to get a new one.")
        else:
            self.status.setText("Waiting for the payment...")

    def done(self, r):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().done(r)
