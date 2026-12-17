"""0.54.0: a villain's cut-out and depth, made on the learner's computer from his pictures, for the 3D games.

Two free models (both Apache 2.0) are downloaded once, in the background, the first time a villain comes up, and run with
the onnxruntime the app already ships for the tutor's voice. For each picture <id>.jpg this leaves <id>.mask.jpg and
<id>.depth.jpg beside it. None of it is required: until the files exist, or if anything here fails, the game shows the
villain's picture with soft edges instead. Nothing is sent anywhere."""
from __future__ import annotations

import base64
import hashlib
import os
import threading
import urllib.request
from pathlib import Path

from app.core import villains

MODELS = {
    "cut": ("https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx", "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"),
    "depth": ("https://github.com/fabio-sim/Depth-Anything-ONNX/releases/download/v2.0.0/depth_anything_v2_vits.onnx", "d2b11a11c1d4a12b47608fa65a17ee9a4c605b55ee1730c8e3b526304f2562be"),
}
_BUSY = threading.Lock()
_failed: set[str] = set()      # not tried again until the app is restarted


def _model(paths, key: str) -> Path:
    url, want = MODELS[key]
    target = villains.folder(paths) / "models" / f"{key}-{want[:12]}.onnx"
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".partial")
    got = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as out:
        while chunk := r.read(1 << 20):
            got.update(chunk)
            out.write(chunk)
    if got.hexdigest() != want:
        part.unlink(missing_ok=True)
        raise ValueError(f"the {key} model did not arrive intact")
    part.replace(target)
    return target


def _run(model: Path, x):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.enable_cpu_mem_arena = False
    s = ort.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
    return s.run(None, {s.get_inputs()[0].name: x})[0]


def _rgb(image, w: int, h: int):
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    im = image.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB888)
    a = np.frombuffer(im.constBits(), np.uint8).reshape(h, im.bytesPerLine())[:, : w * 3]
    return a.reshape(h, w, 3).astype(np.float32) / 255


def _save(gray, w: int, h: int, target: Path) -> None:
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    a = np.ascontiguousarray((np.clip(gray, 0, 1) * 255).astype(np.uint8))
    im = QImage(a.data, a.shape[1], a.shape[0], a.shape[1], QImage.Format_Grayscale8)
    im = im.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    tmp = target.with_name(target.name + ".partial")
    if not im.save(str(tmp), "JPG", 88):
        raise ValueError("could not save " + target.name)
    os.replace(tmp, target)


def _soften(a, r: int):
    """A box blur, without needing anything beyond numpy."""
    import numpy as np
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
        n = a.shape[axis]
        a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=axis) - np.take(c, range(n), axis=axis)) / (2 * r + 1)
    return a


def make_one(paths, jpeg: Path) -> None:
    import numpy as np
    from PySide6.QtGui import QImage
    image = QImage(str(jpeg))
    if image.isNull():
        raise ValueError("unreadable picture")
    w, h = image.width(), image.height()
    x = _rgb(image, 1024, 1024)
    x = x / max(float(x.max()), 1e-6) - 0.5
    m = _run(_model(paths, "cut"), x.transpose(2, 0, 1)[None]).squeeze()
    m = (m - m.min()) / max(float(m.max() - m.min()), 1e-6)
    mask = m[::2, ::2]
    covered = float((mask > 0.5).mean())
    if not 0.06 < covered < 0.93:
        raise ValueError(f"no clear figure to cut out ({covered:.0%} of the picture)")
    rgb = _rgb(image, 518, 518)
    inside = _rgb(_as_image(mask), 518, 518)[..., 0]
    z = (rgb * inside[..., None] - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    d = _run(_model(paths, "depth"), z.transpose(2, 0, 1)[None].astype(np.float32)).squeeze()
    solid = inside > 0.5
    lo, hi = np.percentile(d[solid], [2, 98])
    d = np.clip((d - lo) / max(float(hi - lo), 1e-6), 0, 1)
    edge = _soften(solid.astype(np.float32), 16)
    d = _soften(d * (0.35 + 0.65 * np.sqrt(edge)) * solid, 2)
    _save(d, w, h, jpeg.with_name(jpeg.stem + ".depth.jpg"))
    _save(mask, w, h, jpeg.with_name(jpeg.stem + ".mask.jpg"))


def _as_image(gray):
    import numpy as np
    from PySide6.QtGui import QImage
    a = np.ascontiguousarray((gray * 255).astype(np.uint8))
    return QImage(a.data, a.shape[1], a.shape[0], a.shape[1], QImage.Format_Grayscale8).copy()


def prepare(paths, villain: dict, log=lambda message, exc: None) -> None:
    """Makes whatever is missing for this villain's pictures, on a background thread of its own. Returns at once."""
    if os.environ.get("CAMJR_NO_VILLAIN_3D"):
        return
    base = villains.folder(paths)
    todo = [base / f"{pid}.jpg" for pid in (villain.get("art") or {}).values()
            if villains._ID.match(str(pid)) and pid not in _failed
            and (base / f"{pid}.jpg").exists() and not (base / f"{pid}.mask.jpg").exists()]
    if not todo or not _BUSY.acquire(blocking=False):
        return

    def work():
        try:
            for jpeg in todo:
                try:
                    make_one(paths, jpeg)
                except Exception as exc:     # a picture that can't be cut keeps its soft edges
                    _failed.add(jpeg.stem)
                    log(f"Villain picture {jpeg.stem} stays flat", exc)
        finally:
            _BUSY.release()

    threading.Thread(target=work, name="villain-3d", daemon=True).start()


def art(paths, villain: dict) -> dict:
    base, out = villains.folder(paths), {}
    for kind, pid in (villain.get("art") or {}).items():
        files = {k: base / f"{pid}.{k}.jpg" for k in ("mask", "depth")}
        if villains._ID.match(str(pid)) and all(f.exists() for f in files.values()):
            out[kind] = {k: "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode("ascii") for k, f in files.items()}
    return out
