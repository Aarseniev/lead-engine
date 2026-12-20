"""Checks the database logic on a real Postgres. Set TEST_DATABASE_URL first."""
import json
import os
import pathlib
import threading

import psycopg
import pytest
from psycopg.rows import dict_row

URL = os.environ["TEST_DATABASE_URL"]
SCHEMA = (pathlib.Path(__file__).parents[1] / "db/schema.sql").read_text("utf-8")
GOOD = {"kind": "lead", "service_fit": "yes", "timing": "now", "budget_fit": "enough", "decision_maker": "yes",
        "in_area": "yes", "need": "kitchen"}


@pytest.fixture
def db():
    with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
        c.execute("drop schema if exists crm cascade")
        c.execute(SCHEMA)
        c.execute("set search_path = crm")
        yield c


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()


def save(db, **p):
    p = {"source": "web_form", "external_id": "x1", "name": "Ann Lee", "email": "Ann@Example.com", "message": "hi"} | p
    return one(db, "select * from save_lead(%s::jsonb)", json.dumps(p))


def contacted(db, **p):
    """A lead that already got the first reply."""
    i = save(db, **p)["id"]
    db.execute("select * from claim_new()")
    one(db, "select * from save_result(%s,%s::jsonb,'s','b',0.001)", i, json.dumps(GOOD))
    m = one(db, "select * from start_message(%s,0,'email','s','b')", i)["message_id"]
    db.execute("select message_sent(%s)", (m,))
    return i


def status(db, i):
    return one(db, "select * from leads where id=%s", i)


def arrive(db, **p):
    p = {"channel": "email", "external_id": "in1", "from": "ann@example.com", "body": "Yes please"} | p
    return one(db, "select * from incoming(%s::jsonb)", json.dumps(p))


def test_schema_can_run_twice(db):
    db.execute(SCHEMA)
    assert one(db, "select count(*) n from steps")["n"] == 3


def test_same_lead_twice_is_one_lead(db):
    a, b = save(db), save(db)
    assert a["is_new"] and not b["is_new"] and a["id"] == b["id"]


def test_second_message_the_same_day_joins_the_lead(db):
    a, b = save(db), save(db, external_id="x2", source="email", message="also a bathroom")
    assert a["id"] == b["id"] and "also a bathroom" in status(db, a["id"])["message"]


def test_old_lead_does_not_swallow_a_new_one(db):
    a = save(db)
    db.execute("update leads set created_at = now() - interval '3 days'")
    assert save(db, external_id="x2")["id"] != a["id"]


def test_leads_without_email_stay_separate(db):
    assert save(db, email="", external_id="a")["id"] != save(db, email="", external_id="b")["id"]


def test_parallel_saves_make_one_lead(db):
    def go(n):
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("select * from crm.save_lead(%s::jsonb)", (json.dumps(
                {"source": "web_form", "external_id": f"p{n}", "email": "a@b.co", "message": "m"}),))
    ts = [threading.Thread(target=go, args=(n,)) for n in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert one(db, "select count(*) n from leads")["n"] == 1


def test_two_workers_never_get_the_same_lead(db):
    for n in range(6):
        save(db, external_id=f"c{n}", email=f"c{n}@b.co")
    got = []

    def go():
        with psycopg.connect(URL, autocommit=True) as c:
            got.extend(r[0] for r in c.execute("select id from crm.claim_new(4)").fetchall())
    ts = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(got) == len(set(got)) == 6


def test_crashed_work_is_given_out_again_then_to_a_person(db):
    i = save(db)["id"]
    for _ in range(4):
        assert db.execute("select id from claim_new()").fetchall()
        assert not db.execute("select id from claim_new()").fetchall()      # still being worked on
        assert not db.execute("select id from give_up()").fetchall()
        db.execute("update leads set claimed_until = now() - interval '1 second'")
    assert not db.execute("select id from claim_new()").fetchall()
    assert [r["id"] for r in db.execute("select id from give_up()").fetchall()] == [i]
    assert not db.execute("select id from give_up()").fetchall()
    assert status(db, i)["status"] == "review"


@pytest.mark.parametrize("change, phone, score, grade", [
    ({}, "512", 100, "hot"), ({}, "", 95, "hot"), ({"timing": "unknown", "budget_fit": "unknown"}, "", 50, "warm"),
    ({"service_fit": "no", "timing": "later"}, "", 40, "warm"), ({"in_area": "no", "timing": "unknown"}, "", 35, "cold"),
    ({"service_fit": "no", "timing": "unknown", "budget_fit": "too_low", "in_area": "no", "decision_maker": "unknown"}, "", 0, "cold"),
    ({"kind": "spam"}, "512", 0, "none")])
def test_score(db, change, phone, score, grade):
    r = one(db, "select * from score_facts(%s::jsonb,%s)", json.dumps(GOOD | change), phone)
    assert (r["score"], r["grade"]) == (score, grade)


def test_score_reasons_add_up(db):
    r = one(db, "select * from score_facts(%s::jsonb,'')", json.dumps(GOOD))
    assert sum(int(x.split()[0]) for x in r["reasons"]) == r["score"]


@pytest.mark.parametrize("facts, email, expected, sends", [
    (GOOD, "a@b.co", "working", True), (GOOD, "", "review", False),
    ({"kind": "spam"}, "a@b.co", "spam", False), ({"kind": "other"}, "a@b.co", "review", False)])
def test_who_gets_an_answer(db, facts, email, expected, sends):
    i = save(db, email=email)["id"]
    db.execute("select * from claim_new()")
    r = one(db, "select * from save_result(%s,%s::jsonb,'s','b',0)", i, json.dumps(facts))
    assert (r["status"], r["send_reply"]) == (expected, sends)


def test_message_is_sent_once_but_a_failed_one_can_be_repeated(db):
    i = save(db)["id"]
    db.execute("select * from claim_new()")
    m = one(db, "select * from start_message(%s,0,'email','s','b')", i)
    assert m and one(db, "select * from start_message(%s,0,'email','s','b')", i) is None
    db.execute("select message_failed(%s)", (m["message_id"],))
    assert one(db, "select * from start_message(%s,0,'email','s','b')", i) == m
    db.execute("select message_sent(%s)", (m["message_id"],))
    assert one(db, "select * from start_message(%s,0,'email','s','b')", i) is None


ANY_TIME = "select * from claim_follow_ups('UTC',0,24,7)"


def due(db):
    db.execute("update leads set next_at = now() - interval '1 minute' where next_at is not null")
    return db.execute(ANY_TIME).fetchall()


def test_no_follow_up_on_a_day_off(db):
    contacted(db)
    db.execute("update leads set next_at = now() - interval '1 minute'")
    today = int(one(db, "select extract(isodow from now() at time zone 'UTC') d")["d"])
    assert db.execute("select * from claim_follow_ups('UTC',0,24,%s)", (today - 1,)).fetchall() == []


def test_crash_while_sending_never_sends_twice_and_tells_a_person(db):
    i = contacted(db)
    assert len(due(db)) == 1
    for _ in range(4):
        assert due(db) == []
    assert [x["id"] for x in db.execute("select id from give_up()").fetchall()] == [i]


def test_daily_budget_stops_the_ai_but_not_the_lead(db):
    contacted(db)                                          # cost 0.001
    i = save(db, external_id="x2", email="b@b.co")["id"]
    assert db.execute("select id from claim_new(5, 0.001)").fetchall() == []
    assert [x["id"] for x in db.execute("select id from give_up(0.001)").fetchall()] == [i]
    j = save(db, external_id="x3", email="c@b.co")["id"]
    assert db.execute("select id from give_up(1)").fetchall() == []
    assert [x["id"] for x in db.execute("select id from claim_new(5, 1)").fetchall()] == [j]


def test_whole_chain_then_finished(db):
    i = contacted(db, phone="+1 512 555 0110", whatsapp_ok=True)
    seen = []
    for _ in range(3):
        rows = due(db)
        assert len(rows) == 1 and not db.execute(ANY_TIME).fetchall()
        seen.append((rows[0]["step"], rows[0]["channel"], rows[0]["name"]))
        db.execute("select message_sent(%s)", (rows[0]["message_id"],))
    assert seen == [(1, "email", "Ann"), (2, "whatsapp", "Ann"), (3, "email", "Ann")]
    assert status(db, i)["status"] == "finished" and not due(db)


def test_no_whatsapp_without_permission(db):
    contacted(db, phone="+1 512 555 0110")
    db.execute("select message_sent(%s)", (due(db)[0]["message_id"],))
    assert due(db) == []                                   # WhatsApp step is skipped, the email waits its own turn
    assert due(db)[0]["step"] == 3


def test_no_follow_up_outside_working_hours(db):
    contacted(db)
    db.execute("update leads set next_at = now() - interval '1 minute'")
    h = int(one(db, "select extract(hour from now() at time zone 'UTC') h")["h"])
    assert db.execute("select * from claim_follow_ups('UTC',%s,%s,7)", ((h + 2) % 24, (h + 2) % 24 + 1)).fetchall() == []


def test_failed_follow_up_is_tried_again(db):
    contacted(db)
    m = due(db)[0]["message_id"]
    db.execute("select message_failed(%s)", (m,))
    assert due(db)[0]["message_id"] == m


def test_follow_up_that_never_works_goes_to_a_person(db):
    i = contacted(db)
    for _ in range(4):
        db.execute("select message_failed(%s)", (due(db)[0]["message_id"],))
    assert due(db) == []
    db.execute("update leads set claimed_until = now() - interval '1 second'")
    assert [x["id"] for x in db.execute("select id from give_up()").fetchall()] == [i]


@pytest.mark.parametrize("body, what, after", [
    ("Yes please", "reply", "replied"), ("STOP", "opt_out", "opted_out"), ("Please unsubscribe me", "opt_out", "opted_out"),
    ("When can you stop by to look at it?", "reply", "replied"),
    ("Great!\n\nOn Mon, Jan 4, 2027 Team wrote:\n> reply stop to unsubscribe", "reply", "replied")])
def test_a_reply_stops_the_chain(db, body, what, after):
    i = contacted(db)
    r = arrive(db, body=body)
    assert (r["what"], r["lead_id"]) == (what, i)
    assert status(db, i)["status"] == after and due(db) == []


def test_reply_by_whatsapp_finds_the_lead(db):
    i = contacted(db, phone="(512) 555-0110", whatsapp_ok=True)
    assert arrive(db, channel="whatsapp", **{"from": "15125550110"})["lead_id"] == i


def test_auto_reply_does_not_stop_the_chain(db):
    i = contacted(db)
    assert arrive(db, auto=True)["what"] == "auto_reply" and status(db, i)["status"] == "contacted"


def test_stranger_and_repeat(db):
    assert arrive(db)["what"] == "unknown"
    contacted(db)
    assert arrive(db)["what"] == "reply" and arrive(db)["what"] == "repeat"


def test_reply_while_the_follow_up_is_being_sent(db):
    i = contacted(db)
    m = due(db)[0]["message_id"]
    arrive(db)
    db.execute("select message_sent(%s)", (m,))
    assert status(db, i)["status"] == "replied" and due(db) == []


def test_sheet_copy_only_takes_changes(db):
    i = save(db)["id"]
    n = lambda: len(db.execute("select * from to_sync").fetchall())
    assert n() == 1
    v = one(db, "select version from to_sync")["version"]
    db.execute("update leads set crm_synced_at = %s::timestamptz", (v,))
    assert n() == 0
    db.execute("update leads set status = 'won' where id = %s", (i,))
    assert n() == 1


def test_weekly_numbers(db):
    assert one(db, "select weekly_stats() s")["s"]["leads"] == 0
    contacted(db)
    arrive(db)
    s = one(db, "select weekly_stats() s")["s"]
    assert (s["leads"], s["answered"], s["customers_replied"], s["by_grade"], s["top_needs"]) == (1, 1, 1, {"hot": 1}, ["kitchen"])


def test_text_is_never_run_as_sql(db):
    i = save(db, name="Robert'); drop table leads;--", message="$1 ' \" \\ {{ 1+1 }}")["id"]
    assert status(db, i)["message"] == "$1 ' \" \\ {{ 1+1 }}"


def test_demo_page_uses_the_same_score(db):
    from itertools import product

    from demo.server import score
    keys = ("kind", "service_fit", "timing", "budget_fit", "decision_maker", "in_area")
    values = (("lead", "spam"), ("yes", "partly", "no", "unknown"), ("now", "this_month", "later", "unknown"), ("enough", "too_low", "unknown"),
              ("yes", "no", "unknown"), ("yes", "no", "unknown"))
    for combo in product(*values):
        f = dict(zip(keys, combo))
        for phone in ("", "+15125550100"):
            r = one(db, "select * from score_facts(%s::jsonb, %s)", json.dumps(f), phone)
            assert (r["score"], r["grade"], r["reasons"]) == score(f, phone)
