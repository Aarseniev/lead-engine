"""Walks through the whole system like real customers do. Started by run.sh."""
import email.message
import email.policy
import hashlib
import hmac
import imaplib
import json
import smtplib
import ssl
import subprocess
import time
import urllib.error
import urllib.request

NO_CHECK = ssl.create_default_context()
NO_CHECK.check_hostname, NO_CHECK.verify_mode = False, ssl.CERT_NONE
SITE = "https://n8n.localhost/webhook/"


def sh(*a, text=None):
    return subprocess.run(a, input=text, text=True, check=True, capture_output=True).stdout.strip()


def sql(q):
    return sh("docker", "compose", "exec", "-T", "db", "psql", "-U", "leads", "-Atc", "set search_path=crm", "-c", q, "leads").removeprefix("SET").strip()


def call(url, data=None, headers=None):
    raw = data if isinstance(data, bytes) or data is None else json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, raw, {"Content-Type": "application/json", **(headers or {})}),
                                    context=NO_CHECK if url.startswith("https") else None, timeout=90) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def mock(order=None):
    return json.loads(call("http://127.0.0.1:8080/", order)[1])


def telegram():
    return "\n---\n".join(m["text"] for m in mock()["telegram"])


def inbox(who):
    c = imaplib.IMAP4("127.0.0.1", 3143)
    c.login(who, "x")
    c.select("INBOX", readonly=True)
    out = []
    for i in c.search(None, "ALL")[1][0].split():
        m = email.message_from_bytes(c.fetch(i, "(RFC822)")[1][0][1], policy=email.policy.default)
        out.append((m["Subject"], m.get_body().get_content()))
    c.logout()
    return out


def send(who, subject, body, **headers):
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = f"Some Body <{who}>", "hello@example.com", subject, f"<{time.time_ns()}@test>"
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    m.set_content(body)
    with smtplib.SMTP("127.0.0.1", 3025) as s:
        s.send_message(m)


failures = []


def bad(what):
    failures.append(what)
    print("FAILED:", what, flush=True)


def wait(what, ok, seconds=90):
    start = time.time()
    while time.time() - start < seconds:
        try:
            r = ok()
            if r:
                print(f"   ok  {what} ({time.time() - start:.0f} s)", flush=True)
                return r
        except (OSError, imaplib.IMAP4.error, subprocess.CalledProcessError):
            pass
        time.sleep(1)
    bad(what)


def now(what, ok):
    if not ok:
        return bad(what)
    print("   ok ", what, flush=True)


def title(t):
    print("==", t, flush=True)


def form(**p):
    return call(SITE + "lead", {"form_id": str(time.time_ns()), "name": "Ann Lee", "email": "ann@customer.test",
                                "message": "New kitchen, we want to start soon"} | p)


def status(who):
    return sql(f"select status from leads where email='{who}' order by id desc limit 1")


def signed(event):
    raw = json.dumps(event).encode()
    return call(SITE + "meta", raw, {"X-Hub-Signature-256": "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()})


def ad(number):
    return {"object": "page", "entry": [{"changes": [{"field": "leadgen", "value": {"leadgen_id": number}}]}]}


def whatsapp(sender, text):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "messages": [{"id": f"wamid.{time.time_ns()}", "from": sender, "type": "text", "text": {"body": text}}]}}]}]}


title("website form: answered, scored, told to the team, only once")
wait("the form works", lambda: form(form_id="f1", phone="+1 512 555 0110", whatsapp_ok=True)[0] == 200)
now("the same form sent twice is accepted", form(form_id="f1")[0] == 200)
mail = wait("Ann gets an answer", lambda: inbox("ann@customer.test"))
now("the text arrives exactly as written", 'It\'s about "quotes" & <tags> {{ 1+1 }} $1.' in mail[0][1] and "reply STOP" in mail[0][1])
wait("the team hears about a hot lead", lambda: "Hot lead, score 100" in telegram())
now("one lead, waiting for an answer", sql("select count(*), min(status) from leads") == "1|contacted")
now("answered in less than a minute", int(sql("select extract(epoch from first_reply_at-created_at)::int from leads")) < 60)
for what, p in {"no email": {"email": ""}, "wrong email": {"email": "ann"}, "no message": {"message": " "},
                "a robot": {"website": "x"}, "a very long text": {"message": "x" * 9000}}.items():
    now(f"refused: {what}", form(**p)[0] == 400)
now("refused: not JSON at all", call(SITE + "lead", b"{{{")[0] >= 400)

title("spam and other messages")
form(email="spam@customer.test", message="Best casino bonus")
form(email="boss@customer.test", message="Where is my invoice?")
wait("spam is marked", lambda: status("spam@customer.test") == "spam")
wait("other messages go to a person", lambda: status("boss@customer.test") == "review" and "invoice" in telegram())
now("nobody wrote to them", not inbox("spam@customer.test") and not inbox("boss@customer.test"))

title("Facebook lead ads")
q = "meta?hub.mode=subscribe&hub.challenge=777&hub.verify_token="
now("the address check works", call(SITE + q + "open-sesame") == (200, "777") and call(SITE + q + "wrong")[0] == 403)
now("a fake event is refused", call(SITE + "meta", ad("5001"), {"X-Hub-Signature-256": "sha256=00"})[0] == 403 and call(SITE + "meta", ad("5001"))[0] == 403
    and call(SITE + "meta", b"{{{", {"Content-Type": "text/plain"})[0] in (400, 403))
now("a real event is accepted", signed(ad("5001"))[0] == 200)
now("the same event again is accepted", signed(ad("5001"))[0] == 200)
wait("Bob gets an answer", lambda: len(inbox("bob@customer.test")) == 1)
now("saved once, with the form answers", sql("select count(*), min(message) from leads where source='meta_ads'") == "1|what do you need: Bathroom renovation")
mock({"down": ["meta"]})
now("Meta is down: we ask for the event again", signed(ad("5002"))[0] == 500)
mock({"down": []})
wait("and the team is told", lambda: "A Meta lead could not be read" in telegram())

title("leads by email")
send("carl@customer.test", "Quote please", "We need a new kitchen soon.")
wait("Carl gets an answer", lambda: len(inbox("carl@customer.test")) == 1)
send("robot@customer.test", "Out of office", "I am away", Auto_Submitted="auto-replied")

title("follow-ups stop when people answer")
sql("update leads set next_at=now() where email in ('ann@customer.test','carl@customer.test')")
wait("Ann and Carl get the first follow-up", lambda: len(inbox("ann@customer.test")) == 2 and len(inbox("carl@customer.test")) == 2)
now("with name and signature", "Hi Ann," in inbox("ann@customer.test")[1][1] and "Quillstone Renovations" in inbox("ann@customer.test")[1][1])
wait("next step is planned", lambda: sql("select next_step, next_at > now()+interval '2 days' from leads where email='ann@customer.test'") == "2|t")
sql("update leads set next_at=now() where email='ann@customer.test'")
wa = wait("Ann gets the WhatsApp template", lambda: mock()["whatsapp"])[0]
now("right template and number", wa["template"]["name"] == "lead_follow_up" and wa["to"] == "15125550110" and "Ann" in json.dumps(wa))
wait("last step is planned", lambda: sql("select next_step from leads where email='ann@customer.test'") == "3")
now("Ann answers on WhatsApp", signed(whatsapp("15125550110", "Yes, call me"))[0] == 200)
wait("her follow-ups stop", lambda: status("ann@customer.test") == "replied")
wait("the team reads her answer", lambda: "Customer replied on WhatsApp: Ann Lee" in telegram() and "Yes, call me" in telegram())
send("carl@customer.test", "Re: Your kitchen", "STOP")
wait("Carl asked to stop", lambda: status("carl@customer.test") == "opted_out")
send("bob@customer.test", "Re: Your kitchen", "Tuesday works\n\nOn Mon, Jan 4, 2027 Quillstone wrote:\n> reply STOP")
wait("Bob answered by email", lambda: status("bob@customer.test") == "replied" and "Tuesday works" in telegram())
now("the automatic reply made no lead", sql("select count(*) from leads where email='robot@customer.test'") == "0")

title("Claude is down")
mock({"down": ["claude"]})
now("the form still works", form(email="dora@customer.test", name="Dora")[0] == 200)
wait("the lead waits", lambda: sql("select tries from leads where email='dora@customer.test'") == "1")
time.sleep(20)
now("it is not lost", status("dora@customer.test") == "working")
mock({"down": []})
sql("update leads set claimed_until=now() where email='dora@customer.test'")
wait("Dora gets her answer later", lambda: len(inbox("dora@customer.test")) == 1)
mock({"down": ["claude"]})
form(email="finn@customer.test", name="Finn")
wait("another lead fails", lambda: sql("select tries from leads where email='finn@customer.test'") == "1")
time.sleep(15)
sql("update leads set tries=4, claimed_until=now() where email='finn@customer.test'")
wait("after 4 tries a person is asked", lambda: "Automatic handling failed 4 times" in telegram() and "finn@customer.test" in telegram())
mock({"down": []})

title("Telegram is down")
mock({"down": ["telegram"]})
form(email="gina@customer.test", name="Gina")
wait("the owner gets the news by email", lambda: any("gina@customer.test" in b for _, b in inbox("owner@example.com")))
mock({"down": []})

title("the lead database is broken")
sql("alter function save_lead(jsonb) rename to save_lead_off")
now("the customer is told to try again", form(email="hugo@customer.test")[0] == 503)
wait("the team gets an alert", lambda: "Workflow failed: Leads 1: website form" in telegram())
sql("alter function save_lead_off(jsonb) rename to save_lead")

title("Google Sheet")
wait("all leads are in the sheet", lambda: len(mock()["sheet"]) - 1 == int(sql("select count(*) from leads")), 240)
rows = mock()["sheet"]
now("no lead is there twice", len({r[0] for r in rows}) == len(rows))
now("customer text can not run as a formula", set(mock()["input_options"]) == {"RAW"})
line = next(i for i, r in enumerate(rows) if "ann@customer.test" in r)
wait("changes reach the same row", lambda: mock()["sheet"][line][6] == "replied")
mock({"sheet": [line, 13, "Won"]})
wait("'won' in the sheet reaches the database", lambda: status("ann@customer.test") == "won", 240)

title("weekly report")
wait("it arrives in Telegram", lambda: "MOCK COMMENT" in telegram() and "New leads: " in telegram())
wait("and by email", lambda: any(s.startswith("Leads last week") for s, _ in inbox("owner@example.com")))

title("the mail server is down, then comes back")
box, net = sh("docker", "compose", "ps", "-q", "mail"), sh("docker", "network", "ls", "-q", "--filter", "name=lead-engine_default")
sh("docker", "network", "disconnect", "-f", net, box)
now("the form still works", form(email="ivy@customer.test", name="Ivy")[0] == 200)
wait("sending fails and is remembered", lambda: sql("select state from messages m join leads l on l.id=lead_id where email='ivy@customer.test'") == "failed")
sh("docker", "network", "connect", "--alias", "mail", net, box)
wait("mail is back", lambda: inbox("nobody@customer.test") == [])
sql("update leads set claimed_until=now() where email='ivy@customer.test'")
wait("Ivy gets exactly one answer", lambda: len(inbox("ivy@customer.test")) == 1)
send("jack@customer.test", "Kitchen", "New kitchen please, soon")
wait("the inbox is read again after the break", lambda: len(inbox("jack@customer.test")) == 1, 420)

title("backup and restore")
before = sql("select count(*) from leads")
sh("bash", "deploy/backup.sh")
sql("delete from leads")
import glob                                                      # noqa: E402
sh("bash", "deploy/restore.sh", glob.glob("backups/leads-*.sql.gz")[0])
now("all leads are back", sql("select count(*) from leads") == before)
wait("the system works after the restore", lambda: form(email="kim@customer.test", name="Kim")[0] == 200)
wait("Kim gets an answer", lambda: len(inbox("kim@customer.test")) == 1)
now("the mock knew every request", mock()["unknown"] == [] or print(mock()["unknown"]))
print("leads:", sql("select string_agg(email||' '||status, ', ' order by id) from leads"))
if failures:
    raise SystemExit(f"{len(failures)} checks failed: {failures}")
print("ALL STACK CHECKS PASSED")
