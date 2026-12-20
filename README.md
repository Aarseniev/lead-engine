# Lead engine

It answers every new lead from your website, Facebook ads and email in seconds, gives it a score, follows up until the person replies, and tells your team who to call first. Built with n8n and Claude.

**[See the case page and send a test lead](https://aarseniev.github.io/lead-engine/)**

![One lead seen by the customer, the system and the team](site/assets/demo.gif)

This is a demo for a fictional renovation company. Every name, phone number and message in it is made up.

## What it does

- **Takes leads from three places:** website form, Facebook and Instagram lead ads, email inbox.
- **Writes a personal first reply** in the customer's language. It uses only your facts and never promises a price, a date or a discount.
- **Scores each lead from 0 to 100** with fixed points, and shows the reasons. Spam gets no reply. Complaints and job requests go to a person.
- **Follows up** after 2, 5 and 10 days by email and WhatsApp, only in your working hours. It stops when the customer answers or writes STOP.
- **Tells your team** in Telegram, keeps a Google Sheet up to date and sends a weekly report on Monday.

## How it works

```mermaid
flowchart LR
  F[Website form] --> DB[(Postgres)]
  M[Facebook, Instagram] --> DB
  E[Email inbox] --> DB
  DB --> A["Claude reads the message<br/>rules give the score"]
  A --> R[Reply by email]
  A --> T[Alert in Telegram]
  DB --> S[Google Sheet]
  DB --> U[Follow-ups by email and WhatsApp]
  DB --> W[Weekly report]
```

The lead is saved first and answered after that, so a broken service cannot lose it. Claude only fills in facts, such as "budget fits" or "wants to start now". The points are in [`db/schema.sql`](db/schema.sql), in the function `score_facts`.

| Workflow | Job |
|---|---|
| [1 Website form](n8n/1-website-form.json) | checks the form, saves the lead |
| [2 Facebook, Instagram and WhatsApp](n8n/2-meta.json) | checks Meta's signature, reads the lead, notices WhatsApp replies |
| [3 Email inbox](n8n/3-email-inbox.json) | finds new leads and replies, ignores automatic mail |
| [4 Answer](n8n/4-answer.json) | asks Claude, scores, replies, tells the team |
| [5 Follow-ups](n8n/5-follow-ups.json) | writes again while the customer is silent |
| [6 Google Sheet](n8n/6-google-sheet.json) | copies leads to the sheet, reads "won" and "lost" back |
| [7 Weekly report](n8n/7-weekly-report.json) | numbers of the week with a short comment |
| [8 Error alerts](n8n/8-errors.json) | tells you when a workflow fails |

## Results

| | |
|---|---|
| Messages sorted correctly into sales request, spam and other | 79 of 80 |
| Facts read correctly | 275 of 282 |
| Replies that passed all checks | 62 of 63 |
| Time to read a message and write the reply | 1.9 s median, 2.9 s for 95% |
| AI cost | $0.0003 per message, about $0.32 for 1,000 |

**How it was measured.** [`evals/cases.py`](evals/cases.py) has 80 written messages with the right answers: clear and vague leads, low budgets, places outside the area, services the company does not offer, tricks, spam, complaints and five languages besides English. [`evals/run.py`](evals/run.py) takes the instructions from the n8n workflow, sends each message to the real Claude API and checks the answer with plain code. Time is counted on my own computer, from the request to the full answer. All answers are in [`evals/results`](evals/results).

I used 60 of the messages to improve the instructions (53 were fully right in the first run, 56 after the change). The other 20 were new and ran once: 17 were fully right, and all 20 were sorted correctly. The one wrong sort was a trick message that asked to confirm a kitchen for $500. It was treated as spam. This is a test set that I wrote, not data from a real business.

Run it yourself for about 3 cents: `python evals/run.py` and `python evals/run.py --fresh`

## Set it up in about 15 minutes

You need a server with Ubuntu, Docker and 4 GB of memory, a domain that points to it, open ports 80 and 443, a [Claude API key](https://platform.claude.com), a Telegram bot from @BotFather and a mailbox. The 15 minutes are for the basic system when you have these ready. Meta and WhatsApp need more time, because Meta has to approve your app and template.

1. Get the code and create the passwords.
   ```bash
   git clone https://github.com/Aarseniev/lead-engine.git /opt/lead-engine
   cd /opt/lead-engine
   bash deploy/setup.sh
   ```
2. Open `.env`. Fill in `DOMAIN`, `ANTHROPIC_API_KEY`, `TELEGRAM_BOT_TOKEN` and the mailbox. Put your own IP address in `N8N_ALLOWED_IPS`, so strangers cannot open n8n.
3. Open [`config/settings.json`](config/settings.json). Describe your business in `about_business`, and fill in your emails, signature, working hours and Telegram chat.
4. Start everything, then open `https://DOMAIN` and create your owner account right away.
   ```bash
   docker compose up -d
   ```
5. Load the workflows and logins. It prints how many of the 8 workflows are on. Workflows without a login stay off.
   ```bash
   bash deploy/load.sh
   ```
6. Let your website form send its fields to the system:
   ```html
   <form id="lead">
     <input name="name" placeholder="Name">
     <input name="email" type="email" placeholder="Email" required>
     <input name="phone" placeholder="Phone">
     <textarea name="message" placeholder="What do you need?" required></textarea>
     <label><input type="checkbox" name="whatsapp_ok"> You may write to me on WhatsApp</label>
     <input name="website" hidden>
     <button>Send</button> <span role="status"></span>
   </form>
   <script>
     const form = document.getElementById("lead"), id = crypto.randomUUID();
     form.onsubmit = async (e) => {
       e.preventDefault();
       const note = form.querySelector("[role=status]");
       try {
         const r = await fetch("https://DOMAIN/webhook/lead", { method: "POST", headers: { "Content-Type": "application/json" },
           body: JSON.stringify({ ...Object.fromEntries(new FormData(form)), form_id: id }) });
         note.textContent = (await r.json()).message;
       } catch { note.textContent = "Please try again or call us."; }
     };
   </script>
   ```
7. Send a test lead from the form. The reply comes by email and the alert in Telegram.

Turn on daily backups with `crontab -e`: `15 3 * * * /opt/lead-engine/deploy/backup.sh`. To put one back: `bash deploy/restore.sh backups/FILE`.

Before you connect a mailbox that is already in use, mark old mail as read. The system reads every unread message.

### Optional connections

| Connection | What to do |
|---|---|
| Google Sheet | Make a sheet with a tab `Leads` and this first row: `ID, Date, Source, Name, Email, Phone, Status, Score, Grade, Why, Need, Message, Seconds to first reply, Result` (one word group per cell). Share it with your service account, put the key file into `secrets/`, set `GOOGLE_KEY_FILE` and `sheet_id`. |
| Facebook and Instagram ads | Set `META_APP_SECRET` and `META_PAGE_TOKEN`, choose a `meta_verify_word`. The webhook address is `https://DOMAIN/webhook/meta`, field `leadgen`. |
| WhatsApp | Set `WHATSAPP_TOKEN`, `WHATSAPP_ACCOUNT_ID` and `whatsapp_phone_number_id`. Use the same webhook, field `messages`. Meta must approve a template named `lead_follow_up` with one variable, the customer's name. Without WhatsApp, remove the checkbox from your form. |

Run `bash deploy/load.sh` again after every change in `.env` or `config/settings.json`. Follow-up texts and days are in the table `crm.steps`.

### Small version for Make.com

[`make/lead-engine.blueprint.json`](make) covers the website form, the AI reply, the score, the Google Sheet and the Telegram alert. It has no follow-ups, report or daily AI limit.

1. In Make, create a scenario and choose **Import blueprint**.
2. Choose your Google, email and Telegram connections. In the Claude step, add your API key with the header name `x-api-key`.
3. Make a sheet with a tab `Leads` and the columns `Date, Name, Email, Phone, Message, Kind, Score, Grade, Need`, and choose it in both sheet steps.
4. Replace the business facts in the Claude step and the signature in the email step with your own.

## What it costs a client each month

| | |
|---|---|
| Claude, 1,000 leads like the test messages | about $0.32 |
| A small server with 4 GB of memory or more | from about $10 |
| n8n (self-hosted), Google Sheets, Telegram, your own mailbox | $0 extra |
| WhatsApp follow-ups | Meta charges per message, the price depends on the country |

Prices were checked in December 2026. `daily_ai_budget_dollars` stops the AI for the day when it is used up, and new leads then go to a person.

## When something breaks

| What happens | What the system does |
|---|---|
| Claude is down | The lead waits and is tried again. After 4 tries a person gets it. |
| The mail server is down | The reply goes out later, once. |
| Telegram is down | The alert comes by email. |
| Google is down | The rows wait in the database. |
| The database is down | The form asks the customer to try again, Meta sends the lead again, and the team gets an alert. |
| The server stops while an email is being sent | The email is not sent twice. A person is asked to check. |

## Tests

```bash
pip install -r tests/requirements.txt
TEST_DATABASE_URL=postgresql://... python -m pytest   # use an empty test database
bash tests/stack/run.sh                              # the whole system in Docker, on an empty machine
```

GitHub runs both on every change. The second test starts n8n with its queue, Postgres, Redis and a mail server, sends leads in, breaks services one by one, and restores a backup.

**Not checked with live accounts yet:** Telegram, Meta, WhatsApp, Google Sheets, a real mailbox and Make.com. In the tests they are stand-ins that answer like the real services, and the Make file is only checked as a file. Claude was tested live with the same instructions.

The live demo on the case page is [`demo/server.py`](demo/server.py). It only shows the answer: it sends no email and keeps no messages. It has a limit per visitor and per day.
