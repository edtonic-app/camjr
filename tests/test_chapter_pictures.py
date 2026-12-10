"""The learner's copy of the chapter pictures: fetched whole, one shown at random, cartoons kept elsewhere."""
import base64
from types import SimpleNamespace

import pytest

from app.core import chapter_pictures as cp

A, B = "a" * 16, "b" * 16


class Server:
    def __init__(self, version, ids, fail=False):
        self.version, self.ids, self.fail, self.fetched = version, ids, fail, []

    def pictures(self):
        pics = [{"id": i, "alt": "alt " + i[0]} for i in self.ids]
        return {"version": self.version, "index": {"chapters": {"MATH:Number": pics}, "topics": {"9Ni.01": "MATH:Number"}} if pics else {"chapters": {}, "topics": {}}}

    def picture(self, pid):
        if self.fail:
            raise OSError("lost")
        self.fetched.append(pid)
        return {"id": pid, "data": base64.b64encode(pid.encode()).decode()}


def test_pictures_arrive_once_are_picked_at_random_and_old_ones_go(tmp_path):
    paths = SimpleNamespace(root=tmp_path)
    assert cp.pick(paths, "9Ni.01") is None
    one = Server(1, [A, B])
    assert cp.sync(one, paths) and one.fetched == [A, B]
    assert not cp.sync(one, paths) and one.fetched == [A, B]
    assert cp.pick(paths, "9Ni.01", choose=lambda x: x[0])["alt"] == "alt a"
    assert cp.pick(paths, "9Ni.01", choose=lambda x: x[-1])["alt"] == "alt b"
    assert cp.pick(paths, "9Zz.09") is None
    with pytest.raises(OSError):
        cp.sync(Server(2, [A, "c" * 16], fail=True), paths)
    assert cp.pick(paths, "9Ni.01", choose=lambda x: x[-1])["alt"] == "alt b"      # the old set stays
    assert cp.sync(Server(3, []), paths) and cp.pick(paths, "9Ni.01") is None
    assert not list(cp.folder(paths).glob("*.jpg"))


def test_an_odd_id_from_the_server_never_becomes_a_file_name(tmp_path):
    paths = SimpleNamespace(root=tmp_path / "d")
    bad = Server(1, ["../../evil"])
    cp.sync(bad, paths)
    assert not bad.fetched and cp.pick(paths, "9Ni.01") is None


def test_plain_words_arrive_even_when_an_objective_has_no_picture(tmp_path):
    class Client:
        def pictures(self):
            return {"version": 3, "index": {"chapters": {}, "topics": {}, "about": {"9RV.01": "Working out a new word from the sentence around it.", "X": " "}}}

        def picture(self, pid):
            raise AssertionError("no picture to fetch")

    paths = SimpleNamespace(root=tmp_path)
    assert cp.sync(Client(), paths)
    assert cp.about(paths, "9RV.01").startswith("Working out") and cp.about(paths, "X") == "" and cp.pick(paths, "9RV.01") is None


def test_the_infographic_is_fetched_kept_and_found_by_objective(tmp_path):
    import base64
    pid = "ab12cd34ef56ab12cd34ef56"
    class Client:
        def pictures(self):
            return {"version": 5, "index": {"chapters": {}, "topics": {}, "infographs": {"9Ni.01": pid, "bad": "../x"}}}

        def picture(self, i):
            assert i == pid
            return {"id": i, "data": base64.b64encode(b"sheet").decode()}

    paths = SimpleNamespace(root=tmp_path)
    assert cp.sync(Client(), paths)
    assert cp.infograph(paths, "9Ni.01").startswith("data:image/jpeg;base64,") and cp.infograph(paths, "none") == "" and cp.infograph(paths, "bad") == ""
