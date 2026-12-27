"""The screen and Studio must agree on which requests are answered in the background, or a press says "Unknown request"."""
import re
from pathlib import Path

from app.studio.qthost import SLOW


def test_every_request_the_screen_sends_in_the_background_is_known():
    source = (Path(__file__).resolve().parents[1] / "app" / "web" / "studio2.js").read_text(encoding="utf-8")
    listed = re.search(r"const SLOW = new Set\(\[(.*?)\]\);", source, re.S)
    assert listed, "the screen's list has moved"
    assert set(re.findall(r'"(\w+)"', listed[1])) <= set(SLOW)
