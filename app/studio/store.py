"""Shared records in a Google Drive folder, safe for several people.

Drive cannot be a database: two computers writing one file lose each other's work. So nothing is ever rewritten.
Every action writes one NEW small file holding what changed; each computer reads all of them and adds them up.

* The files are the history (who, when, what): nothing is lost, nothing is overwritten.
* Two people changing the same field of the same record without seeing each other's change is a **clash**: the later
  value shows, both are kept, and the record is flagged until someone picks one.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

RECORDS = "records"


class StoreError(Exception):
    pass


_clock_lock = threading.Lock()
_last = datetime.min.replace(tzinfo=timezone.utc)


def now(after: str = "") -> str:
    """The time of a change, never the same twice and never before `after`.

    Windows' clock moves in steps of about 15 ms, so two quick changes would otherwise get one time and be listed in
    a random order."""
    global _last
    with _clock_lock:
        t = datetime.now(timezone.utc)
        floor = _last
        if after:
            floor = max(floor, datetime.fromisoformat(after))
        if t <= floor:
            t = floor + timedelta(microseconds=1)
        _last = t
        return t.isoformat(timespec="microseconds")


def new_id(prefix: str = "") -> str:
    return f"{prefix}{secrets.token_hex(6)}"


class _Record:
    def __init__(self):
        self.data: dict = {}
        self.setter: dict = {}       # field -> id of the change that set it
        self.clashes: dict = {}      # field -> [ {value, by, at, id}, ... ]
        self.history: list = []
        self.created: str = ""
        self.updated: str = ""
        self.updated_by: str = ""


class Store:
    def __init__(self, root: Path, user: str = "owner", device: str = ""):
        self.root = Path(root)
        self.user = user
        self.device = device or secrets.token_hex(3)
        self._lock = threading.RLock()
        self._files: set[str] = set()
        self._events: dict[str, dict] = {}
        self._records: dict[tuple[str, str], _Record] = {}
        self._pending: list[dict] | None = None
        self._revisions: dict[str, int] = {}      # kind -> how many changes seen, so lists can be cached
        self.refresh()

    # ------------------------------------------------------------- reading
    def refresh(self) -> int:
        """Pick up files other computers have added. Returns how many new changes."""
        with self._lock:
            fresh: list[dict] = []
            base = self.root / RECORDS
            if base.is_dir():
                for month in sorted(base.iterdir()):
                    if not month.is_dir():
                        continue
                    for entry in os.scandir(month):
                        name = f"{month.name}/{entry.name}"
                        if name in self._files or not entry.name.endswith(".json"):
                            continue
                        try:
                            doc = json.loads(Path(entry.path).read_text(encoding="utf-8"))
                            events = list(doc["events"])
                        except (OSError, ValueError, KeyError, TypeError):
                            continue                      # still arriving from Drive: try again next time
                        self._files.add(name)
                        fresh += [e for e in events if e.get("id") and e["id"] not in self._events]
            self._apply(fresh)
            return len(fresh)

    def _apply(self, events: list[dict]) -> None:
        waiting = sorted(events, key=lambda e: (e.get("at", ""), e["id"]))
        known = set(self._events)
        while waiting:
            held = []
            for e in waiting:
                if all(s in known for s in (e.get("seen") or {}).values() if s):
                    self._one(e)
                    known.add(e["id"])
                else:
                    held.append(e)
            if len(held) == len(waiting):        # what they were based on has not synced yet: apply anyway
                for e in held:
                    self._one(e)
                return
            waiting = held

    def _one(self, e: dict) -> None:
        self._events[e["id"]] = e
        self._revisions[e["kind"]] = self._revisions.get(e["kind"], 0) + 1
        r = self._records.setdefault((e["kind"], e["rid"]), _Record())
        r.history.append(e)
        r.history.sort(key=lambda x: (x.get("at", ""), x["id"]))
        r.created = min(filter(None, [r.created, e.get("at", "")]), default="")
        seen = e.get("seen") or {}
        resolves = set(e.get("resolves") or [])
        for field, value in (e.get("data") or {}).items():
            mine = {"value": value, "by": e.get("by", ""), "at": e.get("at", ""), "id": e["id"]}
            current = r.setter.get(field)
            if current is None or seen.get(field) == current:
                r.data[field], r.setter[field] = value, e["id"]
                if field in resolves:
                    r.clashes.pop(field, None)
                continue
            other = self._events[current]
            theirs = {"value": r.data.get(field), "by": other.get("by", ""), "at": other.get("at", ""), "id": current}
            newer = (mine["at"], mine["id"]) >= (theirs["at"], theirs["id"])
            if newer:
                r.data[field], r.setter[field] = value, e["id"]
            if value != theirs["value"]:
                have = r.clashes.setdefault(field, [theirs])
                if all(c["id"] != mine["id"] for c in have):
                    have.append(mine)
        if (e.get("at", ""), e["id"]) >= (r.updated, ""):
            r.updated, r.updated_by = e.get("at", ""), e.get("by", "")

    # ------------------------------------------------------------- writing
    @contextmanager
    def batch(self):
        """Several changes in one file (processing a paper makes hundreds)."""
        with self._lock:
            outer = self._pending is None
            if outer:
                self._pending = []
            try:
                yield
                if outer and self._pending:
                    self._save(self._pending)
            finally:
                if outer:
                    self._pending = None

    def write(self, kind: str, rid: str, data: dict, action: str = "", note: str = "", resolves=()) -> dict:
        """Change some fields of a record (creating it if new). Fields that do not change are not written."""
        with self._lock:
            r = self._records.get((kind, rid))
            changed = {k: v for k, v in data.items() if r is None or k not in r.data or r.data[k] != v or k in resolves}
            if not changed and not action:
                return self.get(kind, rid)
            e = {"id": secrets.token_hex(8), "kind": kind, "rid": rid, "data": changed,
                 "seen": {k: r.setter.get(k) for k in changed} if r else {},
                 "by": self.user, "at": now(r.updated if r else ""), "action": action, "note": note}
            if resolves:
                e["resolves"] = list(resolves)
            self._one(e)
            if self._pending is not None:
                self._pending.append(e)
            else:
                self._save([e])
            return self.get(kind, rid)

    def _save(self, events: list[dict]) -> None:
        stamp = datetime.now(timezone.utc)
        folder = self.root / RECORDS / stamp.strftime("%Y-%m")
        name = f"{stamp.strftime('%Y%m%dT%H%M%S%f')}-{self.device}-{secrets.token_hex(3)}.json"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / (name + ".partial")
            tmp.write_text(json.dumps({"v": 1, "events": events}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, folder / name)
        except OSError as exc:
            raise StoreError("Could not save to the shared folder. Check that Google Drive is running.") from exc
        self._files.add(f"{folder.name}/{name}")

    def resolve(self, kind: str, rid: str, field: str, value) -> dict:
        return self.write(kind, rid, {field: value}, action="clash settled", resolves=(field,))

    # ------------------------------------------------------------- asking
    def revision(self, *kinds: str) -> tuple:
        return tuple(self._revisions.get(k, 0) for k in kinds)

    def get(self, kind: str, rid: str) -> dict | None:
        with self._lock:
            r = self._records.get((kind, rid))
            if r is None:
                return None
            out = json.loads(json.dumps(r.data))           # a copy: callers cannot change the store by accident
            out.update(id=rid, created_at=r.created, updated_at=r.updated, updated_by=r.updated_by)
            if r.clashes:
                out["clashes"] = json.loads(json.dumps(r.clashes))
            return out

    def all(self, kind: str, include_deleted: bool = False, **where) -> list[dict]:
        with self._lock:
            out = []
            for (k, rid), r in self._records.items():
                if k != kind or (r.data.get("deleted") and not include_deleted):
                    continue
                if any(r.data.get(f) != v for f, v in where.items()):
                    continue
                out.append(self.get(k, rid))
            return sorted(out, key=lambda x: (x["created_at"], x["id"]))

    def history(self, kind: str, rid: str) -> list[dict]:
        with self._lock:
            r = self._records.get((kind, rid))
            return [{k: e.get(k) for k in ("at", "by", "action", "note", "data")} for e in (r.history if r else [])]

    def clashes(self) -> list[dict]:
        with self._lock:
            return [{"kind": k, "rid": rid, "fields": json.loads(json.dumps(r.clashes))}
                    for (k, rid), r in self._records.items() if r.clashes]
