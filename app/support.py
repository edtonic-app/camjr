"""Support view on a learner's computer (0.26.0; owner 8 Dec 2026).

CamJr hides what a learner does not need: Review, the content connection and restoring a backup. Support opens
them by clicking the version number in Settings five times and typing the support code. They stay open until the
app is closed (or the version number is clicked five times again). The repository is public, so only a slow hash
of the code is here. This keeps things out of the way; it is not a security barrier.
"""
from __future__ import annotations

import hashlib
import hmac

from app import edition

SALT = "9d2b93d216944000fcf1efd508feaa75"
HASH = "e03905e3e142301ac53e0edb3b0702340ab4dcd4106798c2bd7be5e54ee97b9b"
_unlocked = False


def _digest(code: str) -> str:
    plain = "".join(c for c in str(code or "").upper() if c.isalnum())
    return hashlib.pbkdf2_hmac("sha256", plain.encode(), bytes.fromhex(SALT), 600_000).hex()


def unlock(code: str) -> bool:
    global _unlocked
    if hmac.compare_digest(_digest(code), HASH):
        _unlocked = True
    return _unlocked


def lock() -> None:
    global _unlocked
    _unlocked = False


def unlocked() -> bool:
    return _unlocked


def shown() -> bool:
    """Are the support-only screens on show? Always, except in the learner's app before the code is typed."""
    return _unlocked or not edition.is_student()
