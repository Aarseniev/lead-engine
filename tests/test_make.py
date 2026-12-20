"""Checks the Make.com file without a Make account: request, score, references, no secrets."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = (ROOT / "make/lead-engine.blueprint.json").read_text("utf-8")
BP = json.loads(RAW)


def modules(flow):
    for m in flow:
        yield m
        yield from modules(m.get("onerror", []))
        for r in m.get("routes", []):
            yield from modules(r["flow"])


MODS = {m["id"]: m for m in modules(BP["flow"])}


def test_ids_and_references():
    all_ids = [m["id"] for m in modules(BP["flow"])]
    assert len(all_ids) == len(set(all_ids))
    for m in MODS.values():
        text = re.sub(r'"[^"]*"', "", " ".join(re.findall(r"{{.*?}}", json.dumps(m["mapper"], ensure_ascii=False).replace('\\"', '"'))))
        assert all(int(i) in MODS for i in re.findall(r"\b(\d+)\.[a-z]", text))


def test_request_is_the_same_as_in_n8n():
    nasty = 'He said "hi"\n{"kind": "lead"} \\ }}'
    body = json.loads(MODS[4]["mapper"]["data"].replace("{{3.json}}", json.dumps(nasty)))
    nodes = json.loads((ROOT / "n8n/4-answer.json").read_text("utf-8"))["nodes"]
    s = {a["name"]: a["value"] for n in nodes if n["name"] == "Settings" for a in n["parameters"]["assignments"]["assignments"]}
    assert body["messages"][0]["content"] == nasty
    assert body["system"] == s["instructions"].replace("ABOUT_THE_BUSINESS", s["about_business"])
    assert body["output_config"]["format"]["schema"] == json.loads(s["answer_format"])
    assert (body["model"], body["output_config"]["effort"]) == (s["model"], s["effort"])


def test_no_logins_inside():
    assert "__IMTCONN__" not in RAW and "sk-ant" not in RAW and "x-api-key" not in RAW


def test_every_outside_service_is_tried_again():
    for m in MODS.values():
        if m["module"].split(":")[0] in ("http", "google-sheets", "email", "telegram"):
            assert m["onerror"][0]["module"] == "builtin:Break"
    assert BP["metadata"]["scenario"]["dlq"] is True
