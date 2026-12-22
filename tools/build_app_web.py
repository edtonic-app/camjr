"""Builds server/public/app/: the app's own screens for the website, running the app's own Python brain in the browser.

What goes in:
  index.html, *.js, styles.css, fonts, cartoons   the screens from app/web, unchanged (index.html: the Qt script is
                                                   swapped for bridge.js)
  bridge.js                                       tools/app_web/bridge.js: Qt's web channel, answered by Python in the browser
  brain.zip                                       the app's Python (app/core, app/db, app/premium, app/ui web files) + headless.py
  pyodide/                                        Python for the browser (Pyodide), from tools/app_web/pyodide (cached download)

Run again whenever app/ changes:  python3 tools/build_app_web.py       (--check: say if the copy is out of date)
"""
from __future__ import annotations

import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP, WEB, MINE = ROOT / "app", ROOT / "app" / "web", ROOT / "tools" / "app_web"
OUT = ROOT / "server" / "public" / "app"
PYODIDE_VERSION = "314.0.8"
PYODIDE_FILES = ("pyodide.js", "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
# Screens that belong to the Studio, the lesson window or the intro video are not part of the learner's website.
SKIP_WEB = re.compile(r"^(studio.*|lesson\.(html|js|css)|intro\.html|media|index\.html)$")
# Python that stays out of the browser: the Studio, Qt screens, the voice, the PDF and OCR tools.
SKIP_PY = ("app/studio", "app/knowledge", "app/speech", "app/cloud", "app/web", "app/web-src", "app/data")
KEEP_UI = {"__init__.py", "web_api.py", "web_pages.py", "webshell.py", "theme.py", "icons.py"}


def pyodide_dir() -> Path:
    """The Pyodide files, downloaded once from the project's GitHub release and kept in tools/app_web/pyodide."""
    d = MINE / "pyodide"
    if all((d / f).exists() for f in PYODIDE_FILES):
        return d
    import tarfile
    import tempfile
    url = f"https://github.com/pyodide/pyodide/releases/download/{PYODIDE_VERSION}/pyodide-{PYODIDE_VERSION}.tar.bz2"
    print("downloading Pyodide", PYODIDE_VERSION, "(once)")
    d.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".tar.bz2") as tmp:
        with urllib.request.urlopen(url) as r:
            shutil.copyfileobj(r, tmp)
        tmp.flush()
        with tarfile.open(tmp.name, "r:bz2") as t:
            for f in PYODIDE_FILES:
                m = t.getmember("pyodide/" + f)
                m.name = f
                t.extract(m, d)
    return d


def brain_files() -> list[tuple[Path, str]]:
    out = []
    for p in sorted(APP.rglob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or any(rel == s or rel.startswith(s + "/") for s in SKIP_PY):
            continue
        if rel.startswith("app/ui/") and p.name not in KEEP_UI:
            continue
        out.append((p, rel))
    out.append((MINE / "headless.py", "hb/headless.py"))
    # the QR code maker (pure Python, copied from the segno package that the Windows app also uses)
    for p in sorted((MINE / "vendor" / "segno").rglob("*.py")):
        out.append((p, "hb/" + p.relative_to(MINE / "vendor").as_posix()))
    return out


EDITION_FILE = '"""The website runs the learner edition (written by tools/build_app_web.py; the Windows build writes its own)."""\nEDITION = "student"\n'


def write_brain(target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        info = zipfile.ZipInfo("app/_edition_build.py", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, EDITION_FILE)
        for src, name in brain_files():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))     # same bytes every time
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, src.read_bytes())
        # the cartoon that comes with the app (cartoons.install reads it from app/web/cartoons)
        for p in sorted((WEB / "cartoons").glob("*")):
            info = zipfile.ZipInfo("app/web/cartoons/" + p.name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())


def page() -> str:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'src="qrc:///qtwebchannel/qwebchannel.js"' in html, "the Qt script line was not found"
    html = html.replace('<script src="qrc:///qtwebchannel/qwebchannel.js"></script>', '<script src="bridge.js"></script>')
    html = html.replace("<title>CamJr</title>", '<title>CamJr</title>\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">', 1)
    boot = ('<div id="boot" role="status" style="position:fixed;inset:0;display:grid;place-items:center;background:#f0e4cc;'
            'color:#3b2a1c;font:500 16px Inter,system-ui,sans-serif;z-index:50"><div style="text-align:center">'
            '<div style="font-size:30px;font-weight:700;margin-bottom:10px">CamJr</div><div id="boot-note">Starting CamJr…</div></div></div>\n')
    return html.replace('<div id="app">', boot + '<div id="app">', 1)


def build(target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for p in sorted(WEB.iterdir()):
        if SKIP_WEB.match(p.name):
            continue
        if p.is_dir():
            shutil.copytree(p, target / p.name)
        else:
            shutil.copy(p, target / p.name)
    (target / "index.html").write_text(page(), encoding="utf-8")
    for name in ("bridge.js", "brain-worker.js"):
        shutil.copy(MINE / name, target / name)
    write_brain(target / "brain.zip")
    (target / "pyodide").mkdir()
    src = pyodide_dir()
    for f in PYODIDE_FILES:
        shutil.copy(src / f, target / "pyodide" / f)


def main() -> int:
    if "--check" in sys.argv:
        import filecmp
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "app"
            build(fresh)

            def same(a: Path, b: Path) -> bool:
                cmp = filecmp.dircmp(a, b)
                return not (cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files) and all(same(a / d, b / d) for d in cmp.common_dirs)
            ok = OUT.exists() and same(fresh, OUT)
        print("server/public/app is up to date" if ok else "server/public/app is OUT OF DATE: run python3 tools/build_app_web.py")
        return 0 if ok else 1
    build(OUT)
    files = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"built {OUT.relative_to(ROOT)}: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB; "
          f"brain.zip {(OUT / 'brain.zip').stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
