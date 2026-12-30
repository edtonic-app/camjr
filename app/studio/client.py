"""Studio's talk with the server: sign-in, AI calls, the money log, users, publishing.

The owner's computer uses the admin key it already holds. Everyone else signs in with Google and gets a pass that
only does what their role allows. The owner's keys are never given to anyone.
"""
from __future__ import annotations

import base64
import http.client
import json
import secrets
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from app.core import protect
from app.premium.admin import AdminClient
from app.premium.client import PremiumError

AI_TIMEOUT = 270


class StudioClient(AdminClient):
    def __init__(self, server: str, key_file: Path, session_file: Path, app_version: str = "", opener=None):
        super().__init__(server, key_file, app_version, opener)
        self.session_file = Path(session_file)

    # ------------------------------------------------------------ the pass from signing in
    def session(self) -> dict:
        try:
            d = json.loads(self.session_file.read_text(encoding="utf-8"))
            d["token"] = protect.unprotect(base64.b64decode(d["token"])).decode("utf-8")
            return d
        except (OSError, ValueError, KeyError, protect.ProtectError):
            return {}

    def sign_out(self) -> None:
        self.session_file.unlink(missing_ok=True)

    def signed_in(self) -> bool:
        return self.has_key() or bool(self.session())

    def sign_in(self, open_browser, wait_seconds: int = 600, sleep=time.sleep, stop=lambda: False) -> str:
        """Opens Google in the browser and waits. Returns the email. Background thread."""
        key = secrets.token_hex(24)
        start = self._plain("POST", "/v1/auth/start", {"poll_key": key, "studio": True})
        for got in self._wait(start, key, open_browser, wait_seconds, sleep, stop):
            if got.get("status") == "done":
                blob = base64.b64encode(protect.protect(got["studio_token"].encode("utf-8"), "CamJr Studio")).decode("ascii")
                self.session_file.parent.mkdir(parents=True, exist_ok=True)
                self.session_file.write_text(json.dumps({"email": got["email"], "token": blob}), encoding="utf-8")
                return got["email"]
            if got.get("status") == "failed":
                raise PremiumError("not_a_member" if got.get("error") == "not_a_member" else "signin_failed",
                                   "That Google account is not on the list of Studio users. Ask the owner to add it."
                                   if got.get("error") == "not_a_member" else "Sign-in did not work. Try again.")
            if got.get("status") in ("expired", "used"):
                break
        raise PremiumError("signin_timeout", "The sign-in was not finished. Try again.")

    def _wait(self, start: dict, key: str, open_browser, wait_seconds, sleep, stop):
        """Opens Google, then hands over each answer until the caller has what it needs or time runs out."""
        open_browser(start["url"])
        end = time.monotonic() + wait_seconds
        while time.monotonic() < end and not stop():
            sleep(2)
            yield self._plain("GET", f"/v1/auth/poll/{quote(start['id'])}", headers={"X-Poll-Key": key})

    def connect_drive(self, open_browser, wait_seconds: int = 600, sleep=time.sleep, stop=lambda: False) -> str:
        """The owner says yes at Google, once. Returns the Google account whose Drive is used. Background thread."""
        key = secrets.token_hex(24)
        start = self._admin("POST", "/v1/studio/drive/connect", {"poll_key": key})
        for got in self._wait(start, key, open_browser, wait_seconds, sleep, stop):
            if got.get("status") == "done":
                return got["email"]
            if got.get("status") == "failed":
                why = {"no_drive": "Google did not get permission for Drive. Connect again and tick the box about Drive files.",
                       "api_off": "Turn on the “Google Drive API” in your Google Cloud project, then connect again.",
                       "no_folder": "Google would not make the folder. Try again.",
                       "cancelled": "Connecting was cancelled."}
                raise PremiumError("drive_failed", why.get(got.get("error"), "Google Drive could not be connected. Try again."))
            if got.get("status") in ("expired", "used"):
                break
        raise PremiumError("signin_timeout", "Connecting was not finished. Try again.")

    # ------------------------------------------------------------ the shared files
    def files(self, since: str = "", page: str = "") -> dict:
        return self._admin("GET", f"/v1/studio/files?since={quote(since)}&page={quote(page)}")

    def upload(self, name: str, path: Path) -> dict:
        data = Path(path).read_bytes()
        with self._raw("PUT", f"/v1/studio/files?name={quote(name)}", data) as r:
            return json.loads(r.read().decode("utf-8"))

    def download(self, file_id: str, dest: Path) -> None:
        try:
            with self._raw("GET", f"/v1/studio/files/{quote(file_id)}") as r, open(dest, "wb") as out:
                shutil.copyfileobj(r, out, 1 << 20)
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as exc:
            raise PremiumError("offline", "The download stopped. Check the internet connection.") from exc

    # ------------------------------------------------------------ requests
    def _auth(self) -> dict:
        key = self._key()
        if key:
            return {"X-Admin-Key": key}
        token = self.session().get("token")
        if not token:
            raise PremiumError("studio_signed_out", "Sign in with Google first.")
        return {"Authorization": f"Bearer {token}"}

    def _send_request(self, req, timeout: int):
        try:
            return self._open(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8") or "{}")
            except ValueError:
                payload = {}
            message = payload.get("message") or f"The server answered {exc.code}."
            if exc.code == 404 and payload.get("error") == "not_found":
                message = "The server is not updated yet. Run “Deploy credits server” once."
            raise PremiumError(str(payload.get("error") or f"http_{exc.code}"), str(message), exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            raise PremiumError("offline", "Can't reach the server. Check the internet connection.") from exc

    def _raw(self, method: str, path: str, data: bytes | None = None):
        if not self.server:
            raise PremiumError("no_server", "The server address is not set.")
        headers = {"User-Agent": f"CamJrStudio/{self.app_version or 'dev'}", **self._auth()}
        if data is not None:
            headers["Content-Type"] = "application/octet-stream"
        return self._send_request(urllib.request.Request(self.server + path, data=data, method=method, headers=headers), AI_TIMEOUT)

    def _plain(self, method: str, path: str, body: dict | None = None, headers: dict | None = None, timeout: int = 60) -> dict:
        if not self.server:
            raise PremiumError("no_server", "The server address is not set.")
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.server + path, data=data, method=method, headers={
            "Content-Type": "application/json", "User-Agent": f"CamJrStudio/{self.app_version or 'dev'}", **(headers or {})})
        with self._send_request(req, timeout) as r:
            return json.loads(r.read().decode("utf-8") or "{}")

    def _admin(self, method: str, path: str, body: dict | None = None, timeout: int = 60) -> dict:
        return self._plain(method, path, body, self._auth(), timeout)

    # ------------------------------------------------------------ Studio
    def me(self) -> dict:
        return self._admin("GET", "/v1/studio/me")

    def ai(self, task: str, messages: list, *, subject: str = "", file: str = "", pages: int = 0, max_tokens: int = 4000,
           model: str | None = None, thinking: str = "") -> dict:
        body = {"task": task, "messages": messages, "subject": subject, "file": file, "pages": pages, "max_tokens": max_tokens}
        if model:
            body["model"] = model
        if thinking:
            body["thinking"] = thinking
        return self._admin("POST", "/v1/studio/ai", body, timeout=AI_TIMEOUT)

    def levels(self) -> list[dict]:
        """The models learners get, by level: [{id, name, thinking, max_tokens, models: {subject: model}}]."""
        return self._admin("GET", "/v1/studio/levels")["levels"]

    def reports(self) -> list[dict]:
        return self._admin("GET", "/v1/studio/reports")["reports"]

    def studio_usage(self, month: int = 0) -> dict:
        return self._admin("GET", f"/v1/studio/usage?month={int(month)}")

    def accounting(self, sheet: str) -> tuple[list[dict], float]:
        """Every row of one account sheet, fetched in pieces."""
        rows: list[dict] = []
        after, rate = 0, 0.0
        while True:
            got = self._admin("GET", f"/v1/studio/accounting?sheet={sheet}&after={after}")
            rate = got.get("inr_per_usd_now") or rate
            if not got.get("rows"):
                return rows, rate
            rows += got["rows"]
            after = got["rows"][-1]["n"]

    def users(self) -> list[dict]:
        return self._admin("GET", "/v1/studio/users")["users"]

    def save_user(self, email: str, name: str, roles: list[str], active: bool = True) -> list[dict]:
        return self._admin("PUT", "/v1/studio/users", {"email": email, "name": name, "roles": roles, "active": active})["users"]

    def conf(self, changes: dict | None = None) -> dict:
        return self._admin("PUT" if changes else "GET", "/v1/studio/conf", changes)

    # the parts with their own Publish (14 Dec 2026)
    def instructions(self) -> dict:
        return self._admin("GET", "/v1/admin/lessons/instructions")

    def publish_part(self, part: str, body: dict) -> dict:
        return self._admin("PUT", "/v1/admin/lessons/instructions", {"part": part, "body": body})

    def publish_prompts(self, parts: dict) -> int:
        """All these shared pieces and task pages in one go: every one is stored, or none."""
        return self._admin("PUT", "/v1/admin/lessons/prompts", {"parts": parts})["published"]

    def undo_prompts(self) -> int:
        return self._admin("POST", "/v1/admin/lessons/prompts/undo", {})["undone"]

    def undo_part(self, part: str) -> dict:
        return self._admin("POST", "/v1/admin/lessons/instructions/undo", {"part": part})

    def publish_topics(self, topics: list[dict], progress=None) -> int:
        """Changed topics only, 25 at a time. The server keeps them as one publish, so Undo takes them all back."""
        sent, batch = 0, None
        for i in range(0, len(topics), 25):
            body = {"topics": topics[i:i + 25], **({"batch": batch} if batch else {})}
            batch = self._admin("PUT", "/v1/admin/lessons/topics", body).get("batch")
            sent += len(topics[i:i + 25])
            if progress:
                progress(f"Sent {sent} of {len(topics)} topics")
        return sent

    def undo_topics(self) -> dict:
        return self._admin("POST", "/v1/admin/lessons/topics/undo", {})

    def publish_visuals(self, index: dict, files: dict[str, str], progress=None) -> dict:
        """The new images first, then the list that points to them: a stopped upload changes nothing."""
        for n, (pid, path) in enumerate(files.items(), start=1):
            if progress:
                progress(f"Sending image {n} of {len(files)}")
            data = base64.b64encode(Path(path).read_bytes()).decode("ascii")
            self._admin("PUT", "/v1/admin/lessons/picture", {"id": pid, "data": data})
        return self.publish_part("pictures", index)

    def publish_villains(self, index: dict, files: dict[str, str], progress=None) -> dict:
        for n, (pid, path) in enumerate(files.items()):
            if progress and n % 5 == 0:
                progress(f"Sending pictures: {n} of {len(files)}")
            data = base64.b64encode(Path(path).read_bytes()).decode("ascii")
            self._admin("PUT", "/v1/admin/lessons/picture", {"id": pid, "data": data})
        return self.publish_part("villains", index)

    def preview(self, body: dict) -> dict:
        return self._admin("POST", "/v1/studio/preview", body)
