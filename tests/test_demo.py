"""The live demo server against a stand-in for Claude: limits, budget, bad input, AI failure."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from demo import server

FACTS = {"kind": "lead", "service_fit": "yes", "timing": "now", "budget_fit": "enough", "decision_maker": "yes", "in_area": "yes",
         "need": "Kitchen", "language": "en", "reply_subject": "Your kitchen", "reply_body": "Hello"}


@pytest.fixture
def post(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "LIMITS", server.Limits())
    monkeypatch.setattr(server, "SPENT_FILE", tmp_path / "spent.json")
    monkeypatch.setattr(server, "ask", lambda m: (FACTS, 0.0003))
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()

    def send(raw, ip="203.0.113.1"):
        req = urllib.request.Request(f"http://127.0.0.1:{http.server_port}/", raw if isinstance(raw, bytes) else json.dumps(raw).encode(),
                                     {"X-Forwarded-For": ip})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    yield send
    http.shutdown()


def test_answer(post):
    code, d = post({"message": "Kitchen please"})
    assert (code, d["score"], d["grade"]) == (200, 95, "hot") and d["answer"]["reply_body"] == "Hello"


@pytest.mark.parametrize("raw", [b"{", b"[]", {"message": ""}, {"message": 5}, {}, {"message": "x" * 1001}, b"x" * 9000])
def test_bad_input(post, raw):
    assert post(raw)[0] == 400


def test_limit_per_visitor(post):
    assert [post({"message": "Kitchen"})[0] for _ in range(server.PER_HOUR + 1)] == [200] * server.PER_HOUR + [429]
    assert post({"message": "Kitchen"}, "203.0.113.2")[0] == 200
    assert post({"message": "Kitchen"}, "1.2.3.4, 203.0.113.1")[0] == 429  # a made-up first address does not help


def test_daily_budget(post, monkeypatch):
    monkeypatch.setattr(server, "ask", lambda m: (FACTS, server.BUDGET))
    assert post({"message": "Kitchen"})[0] == 200
    assert post({"message": "Kitchen"}, "203.0.113.9")[0] == 503


def test_ai_down(post, monkeypatch):
    def broken(m):
        raise OSError("down")
    monkeypatch.setattr(server, "ask", broken)
    for _ in range(5):  # more than the three places: a failure must free its place
        assert post({"message": "Kitchen"})[0] == 503
    assert server.LIMITS.busy == 0
