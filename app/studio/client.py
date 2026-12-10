"""Studio's talk with the server: sign-in, AI calls, the money log, users, publishing.

The owner's computer uses the admin key it already holds. Everyone else signs in with Google and gets a pass that
only does what their role allows. The owner's keys are never given to anyone.
"""
from __future__ import annotations

import base64
import json
import secrets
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
        open_browser(start["url"])
        end = time.monotonic() + wait_seconds
        while time.monotonic() < end and not stop():
            sleep(2)
            got = self._plain("GET", f"/v1/auth/poll/{quote(start['id'])}", headers={"X-Poll-Key": key})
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

    # ------------------------------------------------------------ requests
    def _plain(self, method: str, path: str, body: dict | None = None, headers: dict | None = None, timeout: int = 60) -> dict:
        if not self.server:
            raise PremiumError("no_server", "The server address is not set.")
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.server + path, data=data, method=method, headers={
            "Content-Type": "application/json", "User-Agent": f"CamJrStudio/{self.app_version or 'dev'}", **(headers or {})})
        try:
            with self._open(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8") or "{}")
            except ValueError:
                payload = {}
            message = payload.get("message") or f"The server answered {exc.code}."
            if exc.code == 404 and payload.get("error") == "not_found":
                message = "The server is not updated yet. Run “Deploy credits server” once."
            raise PremiumError(str(payload.get("error") or f"http_{exc.code}"), str(message), exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PremiumError("offline", "Can't reach the server. Check the internet connection.") from exc

    def _admin(self, method: str, path: str, body: dict | None = None, timeout: int = 60) -> dict:
        key = self._key()
        if key:
            return self._plain(method, path, body, {"X-Admin-Key": key}, timeout)
        token = self.session().get("token")
        if not token:
            raise PremiumError("studio_signed_out", "Sign in with Google first.")
        return self._plain(method, path, body, {"Authorization": f"Bearer {token}"}, timeout)

    # ------------------------------------------------------------ Studio
    def me(self) -> dict:
        return self._admin("GET", "/v1/studio/me")

    def ai(self, task: str, messages: list, *, subject: str = "", file: str = "", pages: int = 0, max_tokens: int = 4000,
           model: str | None = None) -> dict:
        body = {"task": task, "messages": messages, "subject": subject, "file": file, "pages": pages, "max_tokens": max_tokens}
        if model:
            body["model"] = model
        return self._admin("POST", "/v1/studio/ai", body, timeout=AI_TIMEOUT)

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

    def preview(self, body: dict) -> dict:
        return self._admin("POST", "/v1/studio/preview", body)
