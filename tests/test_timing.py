"""Timing lines in the log: where the wait for the credits server went."""
from app.premium.client import timing_line


def test_server_steps_and_the_rest_are_shown():
    line = timing_line("POST", "/v1/lesson", 6.3, {"checks": 800, "ai": 3100, "total": 4900})
    assert line == ("Server call POST /v1/lesson: 6.3 s in all; server 4.9 s (checks 0.8, ai 3.1); "
                    "outside the server 1.4 s")


def test_an_older_server_sends_no_timing():
    assert timing_line("GET", "/v1/me", 4.3, None).endswith("4.3 s in all (the server did not send its timing)")
