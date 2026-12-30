"""The parts of Studio that need the real window: file pickers, page pictures, the clipboard, background threads."""
from __future__ import annotations

import base64
import json
import threading
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt, Signal, Slot
from PySide6.QtGui import QImage, QPainter, QTextDocument
from PySide6.QtWidgets import QApplication, QFileDialog

from app.config import APP_VERSION
from app.core.cartoons import MAX_SIDE
from app.logging_setup import log_error
from app.studio.api import ApiError, StudioApi
from app.studio.library import LibraryError

READ_SIDE = 1600          # page pictures sent to the AI: sharp enough for small powers and fraction bars
SHOW_SIDE = 1400


def _jpeg(image: QImage, quality: int = 85) -> bytes:
    data = QByteArray()
    device = QBuffer(data)
    device.open(QIODevice.WriteOnly)
    image.save(device, "JPEG", quality)
    device.close()
    return bytes(data)


def _url(data: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def render_pages(path: Path) -> list[str]:
    from app.knowledge.pages import PdfRenderer
    renderer = PdfRenderer(path)
    try:
        if not renderer.ok:
            return []
        out = []
        for i in range(renderer.page_count):
            image = renderer.render(i, dpi=170, max_side=READ_SIDE)
            if image is None:
                raise LibraryError(f"Page {i + 1} could not be drawn.")
            out.append(_url(_jpeg(image)))
        return out
    finally:
        renderer.close()


def page_texts(path: Path) -> list[str]:
    """The PDF's own text, page by page, for the number check. A scan gives empty strings."""
    try:
        from pypdf import PdfReader
        return [page.extract_text() or "" for page in PdfReader(str(path)).pages]
    except Exception:  # noqa: BLE001 - no text only means no cross-check
        return []


def picture_jpeg(image: QImage) -> bytes:
    if image.isNull():
        raise LibraryError("That picture could not be opened.")
    if max(image.width(), image.height()) > MAX_SIDE:
        image = image.scaled(MAX_SIDE, MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGB32)
    for quality in (84, 70, 55):
        data = _jpeg(image, quality)
        if len(data) <= 400_000:
            break
    return data


def infograph_jpeg(image: QImage) -> bytes:
    """A tall one-page sheet: kept large enough to read, and always under what the server accepts."""
    if image.isNull():
        raise LibraryError("That picture could not be opened.")
    image = image.convertToFormat(QImage.Format_RGB32)
    for side in (1700, 1500, 1300, 1100, 900):
        shown = image if max(image.width(), image.height()) <= side else image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        for quality in (84, 74, 64, 54):
            data = _jpeg(shown, quality)
            if len(data) <= 440_000:
                return data
    return data


def _cuts(image: QImage, count: int, down: bool) -> list[tuple[int, int]]:
    """Where the cells start and end along one side: at the white dividing line nearest each equal split, if there is one."""
    length = image.height() if down else image.width()
    across = image.width() if down else image.height()

    def white(i: int) -> float:
        n = 0
        for j in range(0, across, 4):
            c = image.pixel(j, i) if down else image.pixel(i, j)
            n += min((c >> 16) & 255, (c >> 8) & 255, c & 255) > 215
        return n / len(range(0, across, 4))

    cell = length / count
    edges = [(0, 0)]
    for k in range(1, count):
        mid, reach = round(k * cell), int(cell * 0.12)
        lines = [i for i in range(mid - reach, mid + reach) if white(i) > 0.8]
        if lines:
            near = min(lines, key=lambda i: abs(i - mid))
            a = b = near
            while a - 1 in lines:
                a -= 1
            while b + 1 in lines:
                b += 1
            edges.append((a, b + 1))
        else:
            edges.append((mid, mid))
    edges.append((length, length))
    inset = max(2, round(cell * 0.015))                  # loses the outer border and any soft edge of a line
    return [(edges[k][1] + inset, edges[k + 1][0] - inset) for k in range(count)]


def sheet_jpegs(image: QImage, rows: int = 5, cols: int = 3) -> list[bytes]:
    """A character sheet cut into its cells, left to right and top to bottom."""
    if image.isNull():
        raise LibraryError("That picture could not be opened.")
    if image.height() <= image.width() or image.width() < 600:
        raise LibraryError("That doesn't look like a character sheet: it should be a tall picture with 5 rows of 3. Copy the whole sheet at full size.")
    image = image.convertToFormat(QImage.Format_RGB32)
    xs, ys = _cuts(image, cols, False), _cuts(image, rows, True)
    return [picture_jpeg(image.copy(x0, y0, x1 - x0, y1 - y0)) for y0, y1 in ys for x0, x1 in xs]


class _Relay(QObject):
    """Carries messages from background threads to the window's thread.

    The receiving end is a declared Slot on this object: connected straight to the screen bridge's plain method,
    the queued messages never arrived in the real window and Studio sat blank."""
    event = Signal(str, str)

    def __init__(self, send):
        super().__init__()
        self._send = send
        self.event.connect(self._deliver, Qt.QueuedConnection)

    @Slot(str, str)
    def _deliver(self, name: str, text: str) -> None:
        self._send(name, json.loads(text))


class QtHost:
    render = staticmethod(render_pages)
    page_texts = staticmethod(page_texts)

    def __init__(self, window, send):
        self.window = window
        self._relay = _Relay(send)

    def emit(self, name: str, payload) -> None:
        self._relay.event.emit(f"studio2_{name}", json.dumps(payload, default=str))

    def run(self, work) -> None:
        threading.Thread(target=work, daemon=True).start()

    def choose_files(self, title: str, kinds: str, many: bool) -> list[str]:
        if many:
            return QFileDialog.getOpenFileNames(self.window, title, "", kinds)[0]
        path = QFileDialog.getOpenFileName(self.window, title, "", kinds)[0]
        return [path] if path else []

    def choose_folder(self, title: str) -> str:
        return QFileDialog.getExistingDirectory(self.window, title)

    def save_file(self, name: str, kinds: str) -> str:
        return QFileDialog.getSaveFileName(self.window, "Save", str(Path.home() / "Documents" / name), kinds)[0]

    def open_url(self, url: str) -> None:
        # webbrowser, not QDesktopServices: this is called from the sign-in's background thread
        import webbrowser
        webbrowser.open(url)

    def copy_text(self, text: str) -> None:
        QApplication.clipboard().setText(text)

    def maths_sheet(self, html: str) -> str:
        """The maths test sheet as a page picture."""
        document = QTextDocument()
        document.setHtml(html)
        document.setTextWidth(900)
        size = document.size().toSize()
        image = QImage(size.width() + 80, size.height() + 80, QImage.Format_RGB32)
        image.fill(Qt.white)
        painter = QPainter(image)
        painter.translate(40, 40)
        document.drawContents(painter)
        painter.end()
        return _url(_jpeg(image, 92))

    def page_image(self, path: Path, page: int) -> dict:
        from app.knowledge.pages import PdfRenderer
        renderer = PdfRenderer(path)
        try:
            if not renderer.ok or not 1 <= page <= renderer.page_count:
                return {"error": "That page could not be opened."}
            image = renderer.render(page - 1, max_side=SHOW_SIDE)
            if image is None:
                return {"error": "That page could not be drawn."}
            return {"image": _url(_jpeg(image)), "page": page, "pages": renderer.page_count}
        finally:
            renderer.close()

    def jpeg(self, path: str) -> bytes:
        return picture_jpeg(QImage(path))

    def infograph_jpeg(self, path: str) -> bytes:
        return infograph_jpeg(QImage(path))

    def infograph_from_url(self, url: str) -> bytes:
        """A sheet the image AI sent back, as a data URL."""
        return infograph_jpeg(QImage.fromData(base64.b64decode(url.split(",", 1)[1])))

    def clipboard_infograph(self) -> bytes:
        image = QApplication.clipboard().image()
        return b"" if image.isNull() else infograph_jpeg(image)

    def clipboard_sheet(self) -> list[bytes]:
        image = QApplication.clipboard().image()
        return [] if image.isNull() else sheet_jpegs(image)

    def sheet_jpegs(self, path: str) -> list[bytes]:
        return sheet_jpegs(QImage(path))

    def clipboard_jpeg(self) -> bytes:
        image = QApplication.clipboard().image()
        return b"" if image.isNull() else picture_jpeg(image)

    def data_url(self, path: Path) -> str:
        return _url(Path(path).read_bytes())


# actions that wait for the server: run off the window's thread so the screen never freezes
SLOW = {"markhunter", "blueprints", "villains", "villains_status", "publish_villains", "exam_reports", "add_exam_report", "updates", "boot", "overview", "gaps", "counts", "quickref_plan", "usage", "users", "save_user", "conf", "save_conf", "try_lesson",
        "page", "sync_wait",
        # what the tutor is told (14 Dec 2026): these ask the server what is live
        "prompts", "prompt_today", "save_prompt", "publish_prompt", "publish_prompts", "undo_prompts", "forget_prompts", "instructions", "voice", "notes_status", "publish_instructions", "publish_voice", "papers", "save_papers", "publish_papers", "publish_notes", "undo_part",
        "preview_instructions", "undo_notes", "visuals_status", "publish_visuals"}


def make_api(ctx, host) -> StudioApi:
    from app.premium.client import server_url
    from app.studio.client import StudioClient
    client = StudioClient(server_url(ctx.settings), ctx.paths.root / "premium_admin.json",
                          ctx.paths.root / "studio_session.json", APP_VERSION)
    return StudioApi(ctx.settings, ctx.db, client, host, mirror=ctx.paths.root / "studio_shared", auto_sync=True)


def answer(api: StudioApi, action: str, args: dict) -> dict:
    try:
        return {"ok": True, "data": api.call(action, args)}
    except ApiError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - a screen must never take the app down
        ref = log_error(f"Studio action {action} failed", exc)
        return {"ok": False, "error": f"Something went wrong ({ref}). Details are in the log."}


__all__ = ["QtHost", "make_api", "answer", "SLOW"]
