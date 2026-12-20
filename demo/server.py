"""The small live demo behind the case page: one message in, facts, score and reply out. Nothing is emailed or stored.

It uses the instructions from n8n/4-answer.json, so it answers like the real system.
Limits: messages per visitor per hour, AI dollars per day. Past them the page shows the recorded examples.
Only the Python standard library. Run: ANTHROPIC_API_KEY=... python demo/server.py
"""
import json
import os
import pathlib
import threading
import time
import urllib.request
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
ORIGIN = os.environ.get("ALLOWED_ORIGIN", "https://aarseniev.github.io")
PER_HOUR = int(os.environ.get("PER_VISITOR_PER_HOUR", "6"))
BUDGET = float(os.environ.get("DAILY_BUDGET_USD", "0.20"))
SPENT_FILE = pathlib.Path(os.environ.get("SPENT_FILE", "spent.json"))
MAX_CHARS = 1000
API = os.environ.get("ANTHROPIC_URL", "https://api.anthropic.com/v1/messages")


def settings() -> dict:
    nodes = json.loads((ROOT / "n8n/4-answer.json").read_text("utf-8"))["nodes"]
    node = next(n for n in nodes if n["name"] == "Settings")
    return {a["name"]: a["value"] for a in node["parameters"]["assignments"]["assignments"]}


S = settings()


def score(f: dict, phone: str = "") -> tuple[int, str, list[str]]:
    """The same rules as crm.score_facts in db/schema.sql; tests/test_db.py compares the two."""
    if f.get("kind") != "lead":
        return 0, "none", ["Not a sales request"]
    n, why = 0, []

    def add(points: int, text: str) -> None:
        nonlocal n
        n += points
        why.append(f"{points:+d} {text}")

    add(*{"yes": (35, "we offer this"), "partly": (15, "we offer a part of this")}.get(f.get("service_fit"), (0, "we do not offer this")))
    for field, rules in (("timing", {"now": (25, "wants to start now"), "this_month": (15, "wants to start this month"), "later": (5, "wants to start later")}),
                         ("budget_fit", {"enough": (20, "budget fits"), "too_low": (-15, "budget is too low")}),
                         ("decision_maker", {"yes": (10, "decides alone")}),
                         ("in_area", {"yes": (5, "in our area"), "no": (-30, "outside our area")})):
        if f.get(field) in rules:
            add(*rules[f[field]])
    if phone:
        add(5, "left a phone number")
    n = max(0, min(100, n))
    return n, "hot" if n >= 70 else "warm" if n >= 40 else "cold", why


class Limits:
    def __init__(self) -> None:
        self.lock, self.seen, self.busy = threading.Lock(), defaultdict(deque), 0

    def spent(self) -> float:
        try:
            d = json.loads(SPENT_FILE.read_text())
            return d["usd"] if d["day"] == time.strftime("%F", time.gmtime()) else 0.0
        except (OSError, ValueError, KeyError):
            return 0.0

    def enter(self, ip: str) -> str | None:
        with self.lock:
            now = time.time()
            for k in [k for k, q in self.seen.items() if q[-1] < now - 3600]:
                del self.seen[k]
            q = self.seen.get(ip, deque())
            while q and q[0] < now - 3600:
                q.popleft()
            if len(q) >= PER_HOUR:
                return "visitor"
            if self.spent() >= BUDGET or self.busy >= 3:
                return "busy"
            q.append(now)
            self.seen[ip] = q
            self.busy += 1

    def leave(self, usd: float) -> None:
        with self.lock:
            self.busy -= 1
            if usd:
                SPENT_FILE.write_text(json.dumps({"day": time.strftime("%F", time.gmtime()), "usd": self.spent() + usd}))


LIMITS = Limits()


def ask(message: str) -> tuple[dict, float]:
    body = {"model": S["model"], "max_tokens": 2000,
            "output_config": {"effort": S["effort"], "format": {"type": "json_schema", "schema": json.loads(S["answer_format"])}},
            "system": S["instructions"].replace("ABOUT_THE_BUSINESS", S["about_business"]),
            "messages": [{"role": "user", "content": f"Source: web_form\nName: \n\n<message>\n{message}\n</message>"}]}
    req = urllib.request.Request(API, json.dumps(body).encode(), {"content-type": "application/json", "anthropic-version": "2023-06-01",
                                                                  "x-api-key": os.environ["ANTHROPIC_API_KEY"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    usd = (d["usage"]["input_tokens"] * S["dollars_per_million_input"] + d["usage"]["output_tokens"] * S["dollars_per_million_output"]) / 1e6
    if d["stop_reason"] != "end_turn":
        return {}, usd
    return json.loads(next(c["text"] for c in d["content"] if c["type"] == "text")), usd


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def answer(self, code: int, data: dict) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in {"Content-Type": "application/json; charset=utf-8", "Content-Length": len(raw), "Cache-Control": "no-store",
                     "Access-Control-Allow-Origin": ORIGIN, "Access-Control-Allow-Headers": "content-type", "Vary": "Origin"}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.answer(200, {})

    def do_GET(self) -> None:
        self.answer(200, {"ok": True}) if self.path.endswith("/healthz") else self.answer(404, {"error": "not_found"})

    def do_POST(self) -> None:
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= 8000:
                raise ValueError
            message = json.loads(self.rfile.read(size))["message"]
            if not isinstance(message, str) or not 3 <= len(message.strip()) <= MAX_CHARS:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.answer(400, {"error": "message", "text": f"Please write a message of 3 to {MAX_CHARS} characters."})
        ip = (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[-1].strip()
        refused = LIMITS.enter(ip)
        if refused == "visitor":
            return self.answer(429, {"error": "limit", "text": "That was the last free try for this hour. The recorded examples still work."})
        if refused:
            return self.answer(503, {"error": "busy", "text": "The live demo has reached its daily limit or is busy. Please use the recorded examples."})
        start, usd, facts = time.perf_counter(), 0.0, {}
        try:
            facts, usd = ask(message.strip())
        except Exception as e:  # whatever goes wrong, the visitor gets an answer and the log gets the reason
            print("claude failed:", type(e).__name__, e, flush=True)
        finally:
            LIMITS.leave(usd)
        if not facts:
            return self.answer(503, {"error": "ai", "text": "The AI did not answer just now. Please try again in a minute."})
        points, grade, why = score(facts)
        seconds = round(time.perf_counter() - start, 1)
        print(f"answered kind={facts['kind']} score={points} seconds={seconds} usd={usd:.5f}", flush=True)
        self.answer(200, {"answer": facts, "score": points, "grade": grade, "reasons": why, "seconds": seconds})

    def log_message(self, *a) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
