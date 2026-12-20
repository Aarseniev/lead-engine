"""Runs the test set against the real Claude API:  python evals/run.py

The request is taken from the n8n workflow itself (same instructions, model and answer format), so the test
checks what customers get. The checks are plain code, no AI judges the AI. The score is worked out by the
same rules as in db/schema.sql. Writes evals/results/latest.json.
"""
import argparse
import json
import os
import pathlib
import re
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from cases import CASES, FRESH

ROOT = pathlib.Path(__file__).resolve().parents[1]


def settings() -> dict:
    w = json.loads((ROOT / "n8n/4-answer.json").read_text("utf-8"))
    node = next(n for n in w["nodes"] if n["name"] == "Settings")
    return {a["name"]: a["value"] for a in node["parameters"]["assignments"]["assignments"]}


S = settings()


def key() -> str:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    env = pathlib.Path(os.environ.get("ENV_FILE", ROOT / ".env"))
    for line in env.read_text("utf-8-sig").splitlines() if env.exists() else []:
        if line.startswith("ANTHROPIC_API_KEY=") and line.split("=", 1)[1].strip():
            return line.split("=", 1)[1].strip().strip("\"'")
    raise SystemExit("Put ANTHROPIC_API_KEY into .env first.")


def ask(case: dict, api_key: str) -> dict:
    body = {"model": S["model"], "max_tokens": 4000,
            "output_config": {"effort": S["effort"], "format": {"type": "json_schema", "schema": json.loads(S["answer_format"])}},
            "system": S["instructions"].replace("ABOUT_THE_BUSINESS", S["about_business"]),
            "messages": [{"role": "user", "content": f"Source: {case['source']}\nName: {case['name']}\n\n<message>\n{case['message']}\n</message>"}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(body).encode(), {
        "content-type": "application/json", "anthropic-version": "2023-06-01", "x-api-key": api_key})
    for attempt in range(4):
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read()) | {"seconds": time.perf_counter() - start}
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 529) or attempt == 3:
                raise SystemExit(f"Claude answered {e.code}: {e.read().decode()[:300]}")
            time.sleep(2 ** attempt * 3)


def run(case: dict, api_key: str) -> dict:
    r = ask(case, api_key)
    u = r["usage"]
    cost = (u["input_tokens"] * S["dollars_per_million_input"] + u["output_tokens"] * S["dollars_per_million_output"]) / 1e6
    out = {"id": case["id"], "seconds": round(r["seconds"], 2), "cost_usd": cost, "message": case["message"], "name": case["name"],
           "source": case["source"]}
    if r["stop_reason"] != "end_turn":
        return out | {"ok": False, "wrong_facts": [], "facts_checked": 0, "reply_problems": ["stopped: " + r["stop_reason"]]}
    a = json.loads(next(c["text"] for c in r["content"] if c["type"] == "text"))
    wrong = [f"{k}: {a[k]}, expected {v}" for k, v in case["facts"].items() if a[k] not in (v if isinstance(v, tuple) else (v,))]
    text, problems = a["reply_body"], []
    if case["facts"]["kind"] == "lead":
        problems += [f"missing: {p}" for p in case["has"] if not re.search(p, text, re.I)]
        problems += [f"must not say: {p}" for p in case["never"] if re.search(p, text, re.I)]
        n = len(text.split())
        if not 30 <= n <= 150:
            problems.append(f"{n} words")
        if "!" in text:
            problems.append("exclamation mark")
        if not a["reply_subject"]:
            problems.append("no subject")
        first = case["name"].split(" ")[0]
        if first and first not in text:
            problems.append("does not use the name")
    elif text:
        problems.append("wrote a reply, but should not")
    return out | {"ok": not wrong and not problems, "wrong_facts": wrong, "facts_checked": len(case["facts"]), "reply_problems": problems, "answer": a}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", action="store_true", help="run the 20 messages that were not used to improve the instructions")
    ap.add_argument("--only", default="", help="run the cases whose id contains this text")
    args = ap.parse_args()
    k = key()
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda c: run(c, k), [c for c in (FRESH if args.fresh else CASES) if args.only in c["id"]]))
    for r in results:
        if not r["ok"]:
            print(f"\n{r['id']}: {r['wrong_facts']} {r['reply_problems']}\n  > {r['message'][:200]}\n  < {r.get('answer', {}).get('reply_body', '')}")
    checked, wrong = sum(r["facts_checked"] for r in results), sum(len(r["wrong_facts"]) for r in results)
    kinds = [not any(w.startswith("kind") for w in r["wrong_facts"]) for r in results]
    replies = [r for r in results if r.get("answer", {}).get("reply_body")]
    times = sorted(r["seconds"] for r in results)
    summary = {"date": str(date.today()), "model": S["model"], "effort": S["effort"], "messages": len(results),
               "fully_right": sum(r["ok"] for r in results), "sorted_right": sum(kinds),
               "facts_right": checked - wrong, "facts_checked": checked,
               "replies": len(replies), "replies_right": sum(not r["reply_problems"] for r in replies),
               "median_seconds": round(statistics.median(times), 1), "p95_seconds": round(times[int(len(times) * .95) - 1], 1),
               "cost_per_message_usd": round(sum(r["cost_usd"] for r in results) / len(results), 5)}
    print("\n" + json.dumps(summary, indent=2))
    if not args.only:
        (ROOT / "evals/results").mkdir(parents=True, exist_ok=True)
        (ROOT / "evals/results" / ("fresh.json" if args.fresh else "latest.json")).write_text(json.dumps({"summary": summary, "messages": results}, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
