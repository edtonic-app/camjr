"""Villain Cards: traps grouped from stored examiner points, counted by code, picked and written up. Made-up text only."""
import pytest

from app.studio import api, examiner, library, villains
from tests.test_examiner import science, upload
from tests.test_studio_content import FakeAI, lib, no_text, paper, render  # noqa: F401


def reading(lib, report, mistakes, q="1"):
    lib.store.write("exreading", f"{report['id']}:MATH-1", {
        "report": report["id"], "subject": "MATH", "paper": "1", "wide": [], "with_paper": False, "deleted": False,
        "points": [{"q": q, "codes": [], "page": 4, "mistakes": list(mistakes), "full_marks": []}]})


@pytest.fixture
def two(lib, tmp_path):
    may, march = upload(lib, tmp_path, "May"), upload(lib, tmp_path, "March")
    reading(lib, may, ["ADDED-THE-SIDES", "FORGOT-UNITS"])           # lines 1 and 2: newest series first
    reading(lib, march, ["SUMMED-THE-LENGTHS"])                      # line 3
    return lib


def traps(*rows, known=()):
    return {"traps": [{"trap": t, "topic": "Pythagoras", "lines": list(n)} for t, n in rows], "known": list(known)}


def found(lib, reply=None):
    villains.find(lib, FakeAI(reply or traps(("Adds the sides", [1, 3]), ("Leaves out units", [2]))))
    return {v["trap"]: v for v in villains.screen(lib)["villains"]}


def test_series_are_counted_by_code_and_every_line_keeps_its_source(two):
    got = found(two)
    add = got["Adds the sides"]
    assert add["series"] == ["March 2026", "May 2026"] and add["rarity"] == "Common"
    assert add["lines"][0]["where"] == "May 2026, paper 1, question 1"
    assert got["Leaves out units"]["series"] == ["May 2026"]


def test_numbers_the_ai_made_up_or_used_twice_are_dropped(two):
    got = found(two, traps(("Adds the sides", [1, 99, "3", 3]), ("Again", [1]), ("Nothing", [500])))
    assert list(got) == ["Adds the sides"] and len(got["Adds the sides"]["lines"]) == 2


def test_rarity_follows_the_bands(two):
    villains.save_bands(two, 2, 3)
    assert found(two)["Adds the sides"]["rarity"] == "Rare"
    with pytest.raises(library.LibraryError):
        villains.save_bands(two, 5, 4)


def test_finding_again_keeps_what_the_owner_decided(two):
    got = found(two, traps(("Adds the sides", [1]), ("Leaves out units", [2]), ("Other", [3])))
    villains.decide(two, got["Adds the sides"]["id"], "kept")
    villains.decide(two, got["Leaves out units"]["id"], "rejected")
    after = found(two, traps(known=[{"id": got["Adds the sides"]["id"], "lines": [1]}]))
    assert {k: v["status"] for k, v in after.items()} == {"Adds the sides": "kept", "Leaves out units": "rejected"}
    assert after["Adds the sides"]["series"] == ["March 2026", "May 2026"]


def test_a_reply_with_nothing_in_it_changes_nothing(two):
    found(two)
    out = villains.find(two, FakeAI(traps()))
    assert out["failed"] and len(villains.screen(two)["villains"]) == 2


def test_merge_puts_the_proof_together(two):
    got = found(two, traps(("Adds the sides", [1]), ("Sums lengths", [3])))
    villains.merge(two, [v["id"] for v in got.values()])
    left = villains.screen(two)["villains"]
    assert len(left) == 1 and left[0]["series"] == ["March 2026", "May 2026"]


def test_a_removed_report_no_longer_counts(two):
    found(two)
    march = next(r for r in examiner.all_reports(two) if r["series"] == "March")
    examiner.remove(two, march["id"])
    add = next(v for v in villains.screen(two)["villains"] if v["trap"] == "Adds the sides")
    assert add["series"] == ["May 2026"]


def test_cards_are_drafted_only_for_kept_villains_and_approved_by_hand(two):
    got = found(two)
    vid = got["Adds the sides"]["id"]
    villains.decide(two, vid, "kept")
    card = {"name": "The Adder", "lurks": "Pythagoras", "note": "Square first.", "character": "A hooded figure."}
    out = villains.write_cards(two, FakeAI({"cards": [{"id": vid} | card, {"id": got["Leaves out units"]["id"]} | card]}))
    assert out["written"] == 1
    v = next(x for x in villains.screen(two)["villains"] if x["id"] == vid)
    assert v["card"] == card and not v["approved"]
    villains.save_card(two, vid, card, approve=True)
    assert next(x for x in villains.screen(two)["villains"] if x["id"] == vid)["approved"]
    villains.save_card(two, vid, card | {"note": "Changed."})
    assert not next(x for x in villains.screen(two)["villains"] if x["id"] == vid)["approved"], "an edit needs approving again"


def test_two_villains_cannot_share_a_name(two):
    got = found(two)
    ids = [v["id"] for v in got.values()]
    for i in ids:
        villains.decide(two, i, "kept")
    card = {"name": "The Adder", "lurks": "x", "note": "x", "character": "x"}
    villains.save_card(two, ids[0], card)
    with pytest.raises(library.LibraryError, match="already called"):
        villains.save_card(two, ids[1], card)


def test_no_reading_says_what_to_do(lib):
    with pytest.raises(library.LibraryError, match="Read one"):
        villains.find(lib, FakeAI(traps()))


def test_the_screen_gets_cost_estimates(two):
    studio = api.StudioApi.__new__(api.StudioApi)
    studio.lib = two
    out = studio.do_villains()
    assert out["find_cost"] > 0 and out["mistakes"] == {"MATH": 3}
