"""Plays Claude, Telegram, Meta and Google for the test. Port 443 is for n8n, port 8080 for the test itself.
GET  :8080/      everything that was received
POST :8080/      {"down": ["claude", "telegram", "meta"]} or {"sheet": [row, column, value]}"""
import json
import re
import ssl
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HEAD = ["ID", "Date", "Source", "Name", "Email", "Phone", "Status", "Score", "Grade", "Why", "Need", "Message",
        "Seconds to first reply", "Result"]
state = {"telegram": [], "whatsapp": [], "claude": [], "unknown": [], "down": [], "sheet": [HEAD], "input_options": []}
META_LEADS = {"5001": [("full_name", "Bob Meta"), ("email", "bob@customer.test"), ("phone_number", "+15125550111"),
                       ("what_do_you_need", "Bathroom renovation")]}


def col(letters):
    n = 0
    for c in letters:
        n = n * 26 + ord(c) - 64
    return n - 1


def corner(a1):
    m = re.fullmatch(r"([A-Z]*)(\d*)", a1)
    return (int(m[2]) - 1 if m[2] else None), (col(m[1]) if m[1] else None)


def parse(rng):
    rng = rng.split("!")[-1].replace("$", "")
    a, _, b = rng.partition(":")
    if not re.fullmatch(r"[A-Z]{0,2}\d*", a):      # only the sheet name: everything
        a = b = ""
    return corner(a), corner(b or a)


def read(rng):
    (r1, c1), (r2, c2) = parse(rng)
    rows = state["sheet"][r1 or 0:None if r2 is None else r2 + 1]
    return [r[c1 or 0:None if c2 is None else c2 + 1] for r in rows]


def write(rng, values):
    (r, c), _ = parse(rng)
    for i, row in enumerate(values):
        while len(state["sheet"]) <= (r or 0) + i:
            state["sheet"].append([])
        line = state["sheet"][(r or 0) + i]
        for j, v in enumerate(row):
            if v is not None:
                while len(line) <= (c or 0) + j:
                    line.append("")
                line[(c or 0) + j] = v


def claude(body):
    if "output_config" not in body or "format" not in body["output_config"]:
        text = "MOCK COMMENT about the week."
    else:
        msg = body["messages"][0]["content"].split("<message>")[1].lower()
        kind = "spam" if "casino" in msg else "other" if "invoice" in msg else "lead"
        fit = "yes" if kind == "lead" else "unknown"
        hot = "soon" in msg
        text = json.dumps({
            "kind": kind, "service_fit": fit, "timing": "now" if hot else "unknown", "budget_fit": "enough" if hot else "unknown",
            "decision_maker": "yes" if hot else "unknown", "in_area": "yes", "need": "kitchen", "language": "en",
            "reply_subject": "Your kitchen" if kind == "lead" else "",
            "reply_body": "MOCK REPLY. It's about \"quotes\" & <tags> {{ 1+1 }} $1." if kind == "lead" else ""})
    return {"type": "message", "role": "assistant", "stop_reason": "end_turn", "model": body["model"],
            "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1500, "output_tokens": 200}}


class Api(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, data, code=200):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_any(self):
        host = self.headers["Host"].split(":")[0]
        url = urllib.parse.urlsplit(self.path)
        path, query = urllib.parse.unquote(url.path), dict(urllib.parse.parse_qsl(url.query))
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        if host == "api.anthropic.com":
            if "claude" in state["down"]:
                return self.answer({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}, 529)
            if self.headers.get("x-api-key") != "test-claude-key" or not self.headers.get("anthropic-version"):
                return self.answer({"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}, 401)
            state["claude"].append(body)
            return self.answer(claude(body))
        if host == "api.telegram.org":
            if "telegram" in state["down"]:
                return self.answer({"ok": False, "description": "down"}, 500)
            if not body.get("text"):
                return self.answer({"ok": False, "description": "Bad Request: message text is empty"}, 400)
            state["telegram"].append(body)
            return self.answer({"ok": True, "result": {"message_id": 1}})
        if host == "graph.facebook.com":
            if "meta" in state["down"]:
                return self.answer({"error": {"message": "down"}}, 500)
            last = path.rsplit("/", 1)[-1]
            if self.command == "POST" and last == "messages":
                state["whatsapp"].append(body)
                return self.answer({"messages": [{"id": "wamid.out"}]})
            if last in META_LEADS:
                return self.answer({"id": last, "field_data": [{"name": k, "values": [v]} for k, v in META_LEADS[last]]})
        if host == "oauth2.googleapis.com":
            return self.answer({"access_token": "t", "expires_in": 3600, "token_type": "Bearer"})
        if host == "sheets.googleapis.com":
            m = re.fullmatch(r"/v4/spreadsheets/TestSheet(?:/values/?(.*?))?(:\w+)?", path)
            if m and "/values" not in path and self.command == "GET":
                return self.answer({"sheets": [{"properties": {"sheetId": 0, "title": "Leads", "index": 0, "sheetType": "GRID",
                                                               "gridProperties": {"rowCount": 1000, "columnCount": 26}}}]})
            if path.endswith("/TestSheet:batchUpdate") and all(set(r) == {"appendDimension"} for r in body["requests"]):
                return self.answer({})             # room for one more row
            if path.endswith("/values:batchUpdate"):
                state["input_options"].append(body.get("valueInputOption"))
                for d in body["data"]:
                    write(d["range"], d["values"])
                return self.answer({})
            if path.endswith(":append"):
                state["input_options"].append(query.get("valueInputOption"))
                state["sheet"].extend([list(r) for r in body["values"]])
                return self.answer({})
            if m and self.command == "PUT":
                state["input_options"].append(query.get("valueInputOption"))
                write(m[1], body["values"])
                return self.answer({})
            if m and self.command == "GET" and m[1]:
                return self.answer({"values": read(m[1])})
        state["unknown"].append([self.command, host, self.path, raw.decode("utf-8", "replace")[:500]])
        self.answer({"error": "the mock does not know this request"}, 404)

    do_GET = do_POST = do_PUT = handle_any


class Control(Api):
    def do_GET(self):
        self.answer(state)

    def do_POST(self):
        order = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "down" in order:
            state["down"] = order["down"]
        if "sheet" in order:
            r, c, v = order["sheet"]
            while len(state["sheet"][r]) <= c:
                state["sheet"][r].append("")
            state["sheet"][r][c] = v
        self.answer({})


server = ThreadingHTTPServer(("0.0.0.0", 443), Api)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/test/out/server.pem", "/test/out/server.key")
server.socket = ctx.wrap_socket(server.socket, server_side=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
ThreadingHTTPServer(("0.0.0.0", 8080), Control).serve_forever()
