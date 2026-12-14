"""v0.9.2: the start-up splash. Shown as soon as the settings are read, it covers everything that happens
while the app opens (data checks, the window being built, the new screens loading), so nothing flashes on
screen. It uses the "Night study" design: the yellow 9 badge, the serif title and the app's colours, in
dark or light to match the chosen theme."""
from __future__ import annotations

import time

from PySide6.QtCore import QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

DARK = {"card": "#0c1322", "border": "#293a57", "text": "#eef3fb", "muted": "#8496b4", "badge": "#63a4ff",
        "ink": "#071224", "track": "#1e2c44", "bar": "#63a4ff"}
LIGHT = DARK                    # 0.28.0: the start-up signature is dark in both themes (design package)


class Splash(QWidget):
    W, H = 460, 270

    def __init__(self, dark: bool = True, version: str = ""):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.c = DARK if dark else LIGHT
        self.version = version
        self.status = "Starting CamJr..."
        from app.config import APP_NAME
        self.title = APP_NAME
        self.subtitle = "LIBRARY AND PUBLISHING" if APP_NAME.endswith("Studio") else "CAMBRIDGE CHECKPOINT  \u25c7  YEAR 9"
        self.setFixedSize(self.W, self.H)
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._timer.start()
        self._closing = False
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            g = screen.availableGeometry()
            self.move(g.center().x() - self.W // 2, g.center().y() - self.H // 2)

    def set_status(self, text: str) -> None:
        self.status = text
        self.update()
        QGuiApplication.processEvents()

    def finish(self) -> None:
        """Fade out and close."""
        if self._closing:
            return
        self._closing = True
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(220)
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self.close)
        self._anim.start()

    def paintEvent(self, _event):
        c = self.c
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        card = QRectF(6, 6, self.W - 12, self.H - 12)
        path = QPainterPath()
        path.addRoundedRect(card, 18, 18)
        p.fillPath(path, QColor(c["card"]))
        p.setPen(QPen(QColor(c["border"]), 1))
        p.drawPath(path)

        # 0.28.0: the wordmark and descriptor from the design package (the Studio keeps its own subtitle)
        left, width = card.left() + 36, card.width() - 72
        # 0.37.0: the app icon and the CamJr wordmark ("Jr" in light teal), as in docs/brand/BRAND.md
        ic = QRectF(left, card.top() + 28, 44, 44)
        ip = QPainterPath()
        ip.addRoundedRect(ic, 10, 10)
        p.fillPath(ip, QColor("#1b7a74"))
        k = ic.width() / 160.0
        cpen = QPen(QColor("#ffffff"), 22 * k)
        cpen.setCapStyle(Qt.RoundCap)
        p.setPen(cpen)
        p.drawArc(QRectF(ic.left() + 36 * k, ic.top() + 36 * k, 88 * k, 88 * k), 33 * 16, 294 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffd95a"))
        p.drawEllipse(QRectF(ic.left() + 110 * k, ic.top() + 68 * k, 24 * k, 24 * k))
        p.setBrush(Qt.NoBrush)
        f = QFont()
        f.setPixelSize(38)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        x = left + 58
        rest = self.title
        for part, col in ((("Cam", c["text"]), ("Jr", "#4fc3b8")) if self.title.startswith("CamJr") else ()):
            p.setPen(QColor(col))
            p.drawText(QRectF(x, card.top() + 26, width, 48), Qt.AlignLeft | Qt.AlignVCenter, part)
            x += fm.horizontalAdvance(part)
            rest = rest[len(part):]
        p.setPen(QColor(c["text"]))
        p.drawText(QRectF(x, card.top() + 26, width, 48), Qt.AlignLeft | Qt.AlignVCenter, rest)
        f = QFont()
        f.setPixelSize(11)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
        p.setFont(f)
        p.setPen(QColor(c["badge"]))
        p.drawText(QRectF(left, card.top() + 78, width, 18), Qt.AlignLeft | Qt.AlignVCenter, self.subtitle)
        f = QFont()
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor(c["muted"]))
        if not self.title.endswith("Studio"):
            p.drawText(QRectF(left, card.top() + 104, width, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       "Mathematics \u00b7 English \u00b7 Science")
        x = left
        for part, weight in (("by ", QFont.Normal), ("Ed", QFont.Bold), ("tonic", QFont.Light)):
            f.setWeight(weight)
            p.setFont(f)
            p.drawText(QRectF(x, card.bottom() - 36, width, 18), Qt.AlignLeft | Qt.AlignVCenter, part)
            x += p.fontMetrics().horizontalAdvance(part)
        f.setWeight(QFont.Normal)

        # status line and an indeterminate bar
        p.setPen(QColor(c["muted"]))
        f.setPixelSize(13)
        p.setFont(f)
        p.drawText(QRectF(card.left() + 36, card.bottom() - 82, card.width() - 72, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   self.status)
        track = QRectF(card.left() + 36, card.bottom() - 52, card.width() - 72, 4)
        tp = QPainterPath()
        tp.addRoundedRect(track, 2, 2)
        p.fillPath(tp, QColor(c["track"]))
        seg = track.width() * 0.28
        phase = ((time.monotonic() - self._t0) * 0.6) % 1.0
        sx = track.left() - seg + (track.width() + seg) * phase
        bar = QRectF(max(track.left(), sx), track.top(), min(sx + seg, track.right()) - max(track.left(), sx), 4)
        if bar.width() > 0:
            bpth = QPainterPath()
            bpth.addRoundedRect(bar, 2, 2)
            p.fillPath(bpth, QColor(c["bar"]))
        if self.version:
            f.setPixelSize(11)
            p.setFont(f)
            p.drawText(QRectF(card.left() + 36, card.bottom() - 36, card.width() - 72, 18), Qt.AlignRight | Qt.AlignVCenter,
                       f"Version {self.version}")
        p.end()
