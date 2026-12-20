"""Prepares the test: certificates, test logins and test settings. The workflows stay as they are,
only their timers run every few seconds, so the test does not have to wait."""
import json
import pathlib
import shutil
import subprocess

root = pathlib.Path(__file__).resolve().parents[2]
out = root / "tests/stack/out"
shutil.rmtree(out, ignore_errors=True)
(out / "config").mkdir(parents=True)
shutil.copytree(root / "n8n", out / "n8n")
for name, seconds in {"5-follow-ups.json": 10, "6-google-sheet.json": 15, "7-weekly-report.json": 30}.items():
    w = json.loads((out / "n8n" / name).read_text("utf-8"))
    for n in w["nodes"]:
        if n["type"].endswith("scheduleTrigger"):
            n["parameters"]["rule"]["interval"] = [{"field": "seconds", "secondsInterval": seconds}]
    (out / "n8n" / name).write_text(json.dumps(w), "utf-8")
s = json.loads((root / "config/settings.json").read_text("utf-8"))
s |= {"team_chat_id": "42", "timezone": "UTC", "work_from_hour": 0, "work_to_hour": 24, "work_days_per_week": 7,
      "sheet_id": "TestSheet", "whatsapp_phone_number_id": "777", "meta_verify_word": "open-sesame",
      "from_email": "Quillstone <hello@example.com>", "owner_email": "owner@example.com"}
(out / "config/settings.json").write_text(json.dumps(s), "utf-8")


def ssl(*a):
    subprocess.run(["openssl", *a], cwd=out, check=True, capture_output=True)


ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=Test CA", "-keyout", "ca.key", "-out", "ca.pem")
ssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=mock", "-keyout", "server.key", "-out", "server.csr")
(out / "ext").write_text("subjectAltName=" + ",".join("DNS:" + h for h in (
    "api.anthropic.com", "api.telegram.org", "graph.facebook.com", "oauth2.googleapis.com", "sheets.googleapis.com", "mail")))
ssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2",
    "-extfile", "ext", "-out", "server.pem")
ssl("pkcs12", "-export", "-in", "server.pem", "-inkey", "server.key", "-out", "mail.p12", "-passout", "pass:changeit")
for f in out.iterdir():
    if f.is_file():
        f.chmod(0o644)
(root / "secrets").mkdir(exist_ok=True)
(root / "secrets/google-test.json").write_text(json.dumps(
    {"client_email": "robot@test.iam.gserviceaccount.com", "private_key": (out / "server.key").read_text()}), "utf-8")
env = (root / ".env").read_text("utf-8")
for k, v in {"DOMAIN": "n8n.localhost", "ANTHROPIC_API_KEY": "test-claude-key", "TELEGRAM_BOT_TOKEN": "1:test",
             "MAIL_USER": "hello@example.com", "MAIL_PASSWORD": "x", "SMTP_HOST": "mail", "SMTP_PORT": "3025",
             "IMAP_HOST": "mail", "IMAP_PORT": "3143", "GOOGLE_KEY_FILE": "google-test.json", "META_APP_SECRET": "app-secret",
             "META_PAGE_TOKEN": "page", "WHATSAPP_TOKEN": "wa", "WHATSAPP_ACCOUNT_ID": "1"}.items():
    env = "\n".join(f"{k}={v}" if line.startswith(k + "=") else line for line in env.split("\n"))
(root / ".env").write_text(env, "utf-8")
