"""CamJr Studio only: look after the credits server (Premium, step 1).

The admin key lives protected in the Studio's data folder (premium_admin.json). CamJr is built
without this module, so a learner's computer can never hold it.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from app.core import protect
from app.premium.client import PremiumClient, PremiumError


class AdminClient(PremiumClient):
    def __init__(self, server: str, key_file: Path, app_version: str = "", opener=None):
        super().__init__(server, key_file.with_name("premium_admin_unused.json"), app_version, opener)
        self.key_file = Path(key_file)

    # ------------------------------------------------------------ the key
    def save_key(self, key: str) -> None:
        key = (key or "").strip()
        if len(key) < 24:
            raise PremiumError("bad_key", "The admin key should be at least 24 characters.")
        blob = base64.b64encode(protect.protect(key.encode("utf-8"), "CamJr Premium admin")).decode("ascii")
        self.key_file.parent.mkdir(parents=True, exist_ok=True)
        self.key_file.write_text(json.dumps({"key": blob}), encoding="utf-8")

    def has_key(self) -> bool:
        return bool(self._key())

    def _key(self) -> str:
        try:
            blob = json.loads(self.key_file.read_text(encoding="utf-8"))["key"]
            return protect.unprotect(base64.b64decode(blob)).decode("utf-8")
        except (OSError, ValueError, KeyError, protect.ProtectError):
            return ""

    def _admin(self, method: str, path: str, body: dict | None = None) -> dict:
        key = self._key()
        if not key:
            raise PremiumError("no_key", "Enter the admin key first.")
        import urllib.error
        import urllib.request
        if not self.server:
            raise PremiumError("no_server", "Enter the credits server address first.")
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.server + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "X-Admin-Key": key,
                                              "User-Agent": f"CamJrStudio/{self.app_version or 'dev'}"})
        try:
            with self._open(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8") or "{}")
            except ValueError:
                payload = {}
            raise PremiumError(str(payload.get("error") or f"http_{exc.code}"),
                               str(payload.get("message") or f"The credits server answered {exc.code}."), exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PremiumError("offline", "Can't reach the credits server.") from exc

    # ------------------------------------------------------------ what Studio uses
    def health(self) -> dict:
        return self._call("GET", "/v1/health")

    def settings(self) -> dict:
        return self._admin("GET", "/v1/admin/settings")

    def save_settings(self, s: dict) -> dict:
        return self._admin("PUT", "/v1/admin/settings", s)

    def accounts(self) -> list[dict]:
        return list(self._admin("GET", "/v1/admin/accounts").get("accounts") or [])

    def credit(self, account: str, paise: int, reason: str = "") -> int:
        return int(self._admin("POST", "/v1/admin/credit",
                               {"account": account, "paise": int(paise), "reason": reason})["balance_paise"])

    def note(self, account: str, note: str) -> None:
        self._admin("POST", "/v1/admin/note", {"account": account, "note": note})

    def usage(self) -> dict:
        return self._admin("GET", "/v1/admin/usage")

    # 0.16.8: learners, money and OpenRouter
    def block(self, account: str, blocked: bool, reason: str = "") -> None:
        self._admin("POST", "/v1/admin/block", {"account": account, "blocked": bool(blocked), "reason": reason})

    def ledger(self, account: str) -> list[dict]:
        from urllib.parse import quote
        return list(self._admin("GET", f"/v1/admin/ledger?account={quote(account)}").get("rows") or [])

    def topups(self) -> dict:
        return self._admin("GET", "/v1/admin/topups")

    def report(self, month: str | None = None) -> dict:
        return self._admin("GET", "/v1/admin/report" + (f"?month={month}" if month else ""))

    def openrouter(self) -> dict:
        return self._admin("GET", "/v1/admin/openrouter")

    # 0.17.0: parents, consent and linked computers
    def computers(self, account: str) -> list[dict]:
        from urllib.parse import quote
        return list(self._admin("GET", f"/v1/admin/computers?account={quote(account)}").get("computers") or [])

    def unlink(self, account: str | None = None, link: str | None = None) -> int:
        """Remove one computer (link id) or all of a child's computers (account)."""
        body = {"link": link} if link else {"account": account}
        return int(self._admin("POST", "/v1/admin/unlink", body).get("removed") or 0)

    def activate_consent(self, account: str) -> None:
        """Switch consent on by hand, once the parent has agreed (for example a payment made outside the app)."""
        self._admin("POST", "/v1/admin/consent", {"account": account})

    # lessons on the server: the topic list goes up in stages and only becomes live when the server has all of it
    def lessons_status(self) -> dict:
        return self._admin("GET", "/v1/admin/lessons")

    def lessons_image(self, name: str, data: bytes, content_type: str = "image/png") -> dict:
        """Put one picture in the server's R2 store (0.18.0 has the store ready; nothing sends pictures yet)."""
        import urllib.error
        import urllib.request
        from urllib.parse import quote
        key = self._key()
        if not key or not self.server:
            raise PremiumError("no_key", "Enter the server address and the admin key first.")
        req = urllib.request.Request(f"{self.server}/v1/admin/lessons/image?name={quote(name)}", data=data, method="PUT",
                                     headers={"Content-Type": content_type, "X-Admin-Key": key,
                                              "User-Agent": f"CamJrStudio/{self.app_version or 'dev'}"})
        try:
            with self._open(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8") or "{}")
            except ValueError:
                payload = {}
            raise PremiumError(str(payload.get("error") or f"http_{exc.code}"),
                               str(payload.get("message") or f"The credits server answered {exc.code}."), exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PremiumError("offline", "Can't reach the credits server.") from exc

    def publish_pack(self, zip_path, progress=None) -> dict:
        """The content pack (the zip the Windows app installs) -> the server, for the website. Background thread (no database).
        Sent in chunks of base64 text; the server switches to it only when every chunk is there."""
        import base64
        import hashlib
        from pathlib import Path
        say = progress or (lambda text: None)
        data = Path(zip_path).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        text = base64.b64encode(data).decode("ascii")
        step = 600_000                                   # a multiple of 4, so every chunk is whole base64
        pieces = [text[i:i + step] for i in range(0, len(text), step)]
        upload = int(self._admin("POST", "/v1/admin/pack/begin", {})["upload"])
        for n, piece in enumerate(pieces):
            say(f"Sending the lessons to the website: part {n + 1} of {len(pieces)}")
            self._admin("PUT", "/v1/admin/pack/chunk", {"upload": upload, "seq": n, "data": piece})
        done = self._admin("POST", "/v1/admin/pack/commit",
                           {"upload": upload, "chunks": len(pieces), "size": len(data), "sha256": sha})
        return {"version": int(done.get("version") or upload), "size": len(data), "chunks": len(pieces)}

    def publish_topic_list(self, objectives: list[dict], menu: dict | None = None, progress=None) -> dict:
        """The syllabus topics -> the server, then switch over. Background thread (no database)."""
        say = progress or (lambda text: None)
        say("Starting")
        version = int(self._admin("POST", "/v1/admin/lessons/begin", {})["version"])
        menu_sent = False
        if menu is not None:
            say("Sending the menu of subjects and topics")
            self._admin("PUT", "/v1/admin/lessons/menu", {"version": version, "menu": menu})
            menu_sent = True
        for i in range(0, len(objectives), 25):
            self._admin("POST", "/v1/admin/lessons/objectives", {"version": version, "objectives": objectives[i:i + 25]})
            say(f"Sent {min(i + 25, len(objectives))} of {len(objectives)} objectives")
        say("Switching to the new topic list")
        done = self._admin("POST", "/v1/admin/lessons/commit", {"version": version, "expect": len(objectives), "counts": {}})
        return {"version": int(done.get("version") or version), "objectives": int(done.get("objectives") or len(objectives)),
                "menu_sent": menu_sent}
