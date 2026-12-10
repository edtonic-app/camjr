"""The shared files, for people who have nothing but their Google sign-in.

Studio keeps a copy of the shared folder on this computer and exchanges it with the owner's Google Drive through the
server. Records and pictures come down at once; the PDFs only when someone opens or reads them. Files are only ever
added: nothing is deleted or overwritten on either side, except the syllabus list.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

from app.premium.client import PremiumError
from app.studio.library import CURRICULUM, ORIGINALS, PICTURES, LibraryError
from app.studio.store import RECORDS

STATE = ".sync.json"
OVERLAP = timedelta(minutes=15)     # an upload that started earlier may only show up now: ask again a little back
MAX_BYTES = 95 * 1024 * 1024        # the server's limit for one file
SYSTEM_FILES = ("desktop.ini", "thumbs.db")            # Windows and Google Drive put these in folders by themselves
# refused for this one file: carry on with the others. Anything else (offline, Drive full) stops the round.
ONE_FILE = ("bad_name", "too_big", "empty", "http_413")
AT_ONCE = 8                         # small files travelling together: hundreds one by one would take many minutes


def _md5(path: Path) -> str:
    h = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _scan(root: Path, top: str) -> list[str]:
    """top/*/* (records, originals) or top/* (pictures), as names with forward slashes."""
    out: list[str] = []
    base = root / top
    if not base.is_dir():
        return out
    for entry in os.scandir(base):
        if top == PICTURES:
            if entry.is_file() and entry.name.endswith(".jpg"):
                out.append(f"{top}/{entry.name}")
        elif entry.is_dir():
            out += [f"{top}/{entry.name}/{e.name}" for e in os.scandir(entry.path) if e.is_file() and _ours(top, e.name)]
    return sorted(out)


def _ours(top: str, name: str) -> bool:
    if name.lower() in SYSTEM_FILES or name.startswith((".", "~")) or name.endswith(".partial"):
        return False
    return top != RECORDS or name.endswith(".json")


def import_old(old: Path, root: Path, progress=lambda text: None) -> int:
    """Once, when the shared Drive is first connected: bring over what is in the folder used until now."""
    old, root = Path(old), Path(root)
    if not old.is_dir() or old.resolve() == root.resolve():
        return 0
    names = _scan(old, ORIGINALS) + _scan(old, PICTURES) + _scan(old, RECORDS)
    if (old / CURRICULUM).is_file():
        names.append(CURRICULUM)
    done = 0
    for n, name in enumerate(names, start=1):
        dest = root / name
        if dest.exists():
            continue
        progress(f"Bringing over your files {n} of {len(names)}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".partial")
        shutil.copyfile(old / name, tmp)
        os.replace(tmp, dest)
        done += 1
    return done


class Sync:
    def __init__(self, root: Path, client):
        self.root = Path(root)
        self.client = client
        self._run = threading.Lock()
        self._state = threading.RLock()
        self._listed = False                 # the whole list is asked for once each time Studio starts
        self.refused: dict[str, str] = {}    # files that cannot go, and why; tried again when Studio is next started
        try:
            self.state = json.loads((self.root / STATE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault("files", {})

    def _save(self) -> None:
        with self._state:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp = self.root / (STATE + ".partial")
            tmp.write_text(json.dumps(self.state), encoding="utf-8")
            os.replace(tmp, self.root / STATE)

    @property
    def ever_finished(self) -> bool:
        return bool(self.state.get("finished"))

    def waiting(self) -> list[str]:
        """What this computer still has to send, in the order it must go: a record only after the files it names."""
        records = _scan(self.root, RECORDS)          # looked at first, so a file added meanwhile is not left behind
        names = _scan(self.root, ORIGINALS) + _scan(self.root, PICTURES)
        syllabus = self.root / CURRICULUM
        if syllabus.is_file() and _md5(syllabus) != self.state.get("syllabus"):
            names.append(CURRICULUM)
        with self._state:
            known = self.state["files"]
            return [n for n in names + records if (n == CURRICULUM or n not in known) and n not in self.refused]

    def problem(self) -> str:
        """What could not be sent, in words for the screen. Empty when everything went."""
        if not self.refused:
            return ""
        name, why = next(iter(sorted(self.refused.items())))
        more = f" (and {len(self.refused) - 1} more)" if len(self.refused) > 1 else ""
        return f"Not shared: {name.rsplit('/', 1)[-1]}{more}. {why}"

    def run(self, progress=lambda text: None) -> dict:
        """One round: learn what is in the Drive, send what is new here, fetch what is new there."""
        with self._run:
            self._list()
            self._syllabus_down()
            sent = self._send(progress)
            got = self._receive(progress)
            self.state["finished"] = True
            self._save()
            return {"sent": sent, "got": got}

    def _list(self) -> None:
        since = self.state.get("since", "") if self._listed else ""
        found, page = [], ""
        while True:
            answer = self.client.files(since, page)
            if self.state.get("folder") not in (None, answer["folder"]):
                # the owner connected a different Drive: everything here has to go there
                with self._state:
                    self.state = {"files": {}}
                self._listed, since, found, page = False, "", [], ""
                self.state["folder"] = answer["folder"]
                continue
            self.state["folder"] = answer["folder"]
            found += answer["files"]
            page = answer.get("next") or ""
            if not page:
                break
        with self._state:
            for f in found:
                self.state["files"][f["name"]] = {"id": f["id"], "md5": f.get("md5", "")}
            newest = max((f.get("modified", "") for f in found), default="")
            if newest:
                at = datetime.fromisoformat(newest.replace("Z", "+00:00")) - OVERLAP
                self.state["since"] = at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        self._listed = True
        self._save()

    def _syllabus_down(self) -> None:
        theirs = self.state["files"].get(CURRICULUM)
        if not theirs:
            return
        mine = self.root / CURRICULUM
        here = _md5(mine) if mine.is_file() else ""
        if here == theirs["md5"]:
            self.state["syllabus"] = here
        elif not here or here == self.state.get("syllabus"):       # not changed here: take theirs
            self._download(CURRICULUM, theirs["id"])
            self.state["syllabus"] = _md5(mine)

    def _together(self, jobs: list, work, label: str, progress, done_before: int, total: int) -> int:
        """Runs work(job) for each, several at a time. The first failure stops the rest and is passed on."""
        pool = ThreadPoolExecutor(max_workers=AT_ONCE)
        try:
            waiting = [pool.submit(work, job) for job in jobs]
            for n, finished in enumerate(as_completed(waiting), start=1):
                finished.result()
                progress(f"{label} {done_before + n} of {total}")
                if n % 20 == 0:
                    self._save()
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            self._save()
        return done_before + len(jobs)

    def _send(self, progress) -> int:
        names = self.waiting()
        sent = []

        def one(name):
            size = (self.root / name).stat().st_size
            if not size or size > MAX_BYTES:
                self.refused[name] = "A file may be at most 95 MB. Split it into chapters." if size else "The file is empty."
                return
            try:
                got = self.client.upload(name, self.root / name)
            except PremiumError as exc:
                if exc.code in ONE_FILE:
                    self.refused[name] = str(exc)
                    return
                if name == CURRICULUM and exc.code == "not_allowed":       # only an uploader changes the syllabus
                    self.state["syllabus"] = _md5(self.root / name)
                    return
                raise
            with self._state:
                self.state["files"][name] = {"id": got["id"], "md5": got.get("md5", "")}
                if name == CURRICULUM:
                    self.state["syllabus"] = got.get("md5") or _md5(self.root / name)
                sent.append(name)

        done = 0
        # one kind after another, so that a record never arrives before the files it names
        for group in ([n for n in names if n.startswith(ORIGINALS + "/")],
                      [n for n in names if n.startswith(PICTURES + "/") or n == CURRICULUM],
                      [n for n in names if n.startswith(RECORDS + "/")]):
            done = self._together(group, one, "Sending", progress, done, len(names))
        return len(sent)

    def _receive(self, progress) -> int:
        with self._state:
            wanted = sorted((n, f["id"]) for n, f in self.state["files"].items()
                            if n.startswith((RECORDS + "/", PICTURES + "/")) and not (self.root / n).exists())
        pictures = [w for w in wanted if w[0].startswith(PICTURES + "/")]
        records = [w for w in wanted if w[0].startswith(RECORDS + "/")]
        done = self._together(pictures, lambda w: self._download(*w), "Getting", progress, 0, len(wanted))
        self._together(records, lambda w: self._download(*w), "Getting", progress, done, len(wanted))
        return len(wanted)

    def _download(self, name: str, fid: str) -> None:
        dest = (self.root / name).resolve()
        if self.root.resolve() not in dest.parents:
            raise PremiumError("bad_name", "A file in the shared Drive has a name that cannot be used.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f"{dest.name}.{threading.get_ident()}.partial")
        try:
            self.client.download(fid, tmp)
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)

    def fetch(self, name: str) -> None:
        """One PDF, the moment it is wanted."""
        if not name.startswith(ORIGINALS + "/") or (self.root / name).exists():
            return
        with self._state:
            known = self.state["files"].get(name)
        if not known:
            self._list()
            with self._state:
                known = self.state["files"].get(name)
        if not known:
            raise LibraryError("This PDF has not arrived yet. Keep Studio open on the computer that added it, then try again.")
        try:
            self._download(name, known["id"])
        except OSError as exc:
            raise LibraryError("The PDF could not be saved on this computer. Is the disk full?") from exc
