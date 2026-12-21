"""Builds server/public/study/: the real lesson page (app/web/lesson.html and its scripts, unchanged) for the website.

lesson.html is changed in three ways only: the Qt web-channel script goes (tools/study_web/adapter.js stands in for it),
the page's security line lets it call its own site, and notebook.js and adapter.js load before the lesson scripts.
Run again whenever app/web changes:   python3 tools/build_study_web.py        (--check: say if the copy is out of date)
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, MINE, OUT = ROOT / "app" / "web", ROOT / "tools" / "study_web", ROOT / "server" / "public" / "study"
CSP = ("default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data: blob:; font-src 'self'; "
       "connect-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'")


def page() -> str:
    html = (WEB / "lesson.html").read_text(encoding="utf-8")
    html = re.sub(r'<script src="qrc:///qtwebchannel/qwebchannel.js"></script>\n?', "", html)
    html, n = re.subn(r'<meta http-equiv="Content-Security-Policy"[^>]*>', f'<meta http-equiv="Content-Security-Policy" content="{CSP}">', html)
    assert n == 1, "the page's security line was not found"
    html, n = re.subn(r'<script src="mathbox.js"></script>', '<script src="notebook.js"></script>\n<script src="adapter.js"></script>\n<script src="mathbox.js"></script>', html, count=1)
    assert n == 1, "the first lesson script was not found"
    html = html.replace('<link rel="stylesheet" href="lesson.css">', '<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n<link rel="stylesheet" href="lesson.css">', 1)
    return html


def build(target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    html = page()
    for name in re.findall(r'<script src="([^"]+)"', html) + re.findall(r'<link rel="stylesheet" href="([^"]+)"', html):
        if (WEB / name).exists():
            shutil.copy(WEB / name, target / name)
    for folder in ("fonts", "cartoons"):
        shutil.copytree(WEB / folder, target / folder)
    for name in ("notebook.js", "adapter.js"):
        shutil.copy(MINE / name, target / name)
    (target / "index.html").write_text(html, encoding="utf-8")


def main() -> int:
    if "--check" in sys.argv:
        import filecmp
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "study"
            build(fresh)
            def same(a: Path, b: Path) -> bool:
                cmp = filecmp.dircmp(a, b)
                return not (cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files) and all(same(a / d, b / d) for d in cmp.common_dirs)
            ok = OUT.exists() and same(fresh, OUT)
        print("server/public/study is up to date" if ok else "server/public/study is OUT OF DATE: run python3 tools/build_study_web.py")
        return 0 if ok else 1
    build(OUT)
    files = [p for p in OUT.rglob("*") if p.is_file()]
    print(f"built {OUT} ({len(files)} files, {sum(p.stat().st_size for p in files) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
