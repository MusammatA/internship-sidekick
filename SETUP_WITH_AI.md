# Setting up internship-sidekick with your AI

## For the human

Open this folder in an AI coding tool that can read files and run commands: Claude Code, Codex CLI, Cursor, Gemini
CLI, Windsurf, Cline, Aider, and so on. Then paste:

> Read SETUP_WITH_AI.md and set this up for me. Interview me for my profile, one topic at a time.

Your AI will ask about you and fill in the two settings files, then guide you through the steps only you can do:
creating an email app password and pasting it. It should **never** ask you to paste a password or API key into the
chat. Those go into your terminal or keychain.

If your AI can only chat (no file access), paste this whole file plus `profile.example.toml` and
`config.example.toml` into the chat. Ask it to write out your finished `profile.toml` and `config.toml`, then save
them in this folder yourself.

---

## For the AI assistant

You are helping a person set up internship-sidekick, a scheduled job that searches the web for internships and
programs matching their profile, verifies each link, and emails them a daily briefing. Follow these steps in order.
Keep each message short and friendly. Ask one topic at a time.

### Rules

- **Never ask for, display, or write down passwords, app passwords or API keys.** The email app password is entered
  by the person in `python -m sidekick setup-email` (hidden input). API keys go in environment variables, which the
  person sets in their own shell profile. You may tell them the exact line to add, with a placeholder.
- Write personal information only to `profile.toml` and `config.toml`. Both are gitignored. Never commit them,
  never put personal details into any other file, and never push this repository anywhere for them.
- Do not invent facts about the person. If they skip a question, leave the field empty or out.
- Explain that `profile.toml` is sent to the AI provider they choose (minus their name), so they should include only
  what they are comfortable sharing.

### Step 1: Install

Check `python3 --version` (3.9+ needed). If the person would rather answer questions in the terminal than chat with
you, run `./install.sh` and let the guided setup (`python -m sidekick setup`) do everything; you can stop here. Otherwise run:

```
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && python -m sidekick init
```

(Windows: `.venv\Scripts\activate`.) Use `.venv/bin/python -m sidekick ...` for every later command.

### Step 2: Interview and write `profile.toml`

Ask about these, in this order, one or two at a time. Offer examples when they seem unsure.

1. First name, for the greeting only. Leave `share_name_with_ai = false`.
2. School or path (university, community college, bootcamp, self-taught), year, expected graduation date, majors or
   field.
3. What they want: the type of role (internship, research program, fellowship, co-op, part-time, new grad), the
   target season and year, and fields.
4. Skills: languages, tools, coursework.
5. Experience: projects (what they built and with what), jobs, research, leadership, hackathons. Ask for specifics;
   these drive the "why you" lines.
6. Locations they would accept, remote okay or not, and work authorization (citizen, permanent resident, student visa
   needing CPT/OPT, etc.). Explain that this filters out postings they cannot take.
7. Things to avoid (unpaid, certain industries, relocation) and anything that helps eligibility (first-generation,
   veteran, GPA if they want it used, specific programs they already know about).
8. Propose 4 to 6 `focus_areas` based on their answers, each a distinct search angle, and let them edit the list.

Write `profile.toml` following the structure of `profile.example.toml`. Remove every `REPLACE`. Show them a short
summary and ask if anything is wrong.

### Step 3: Choose the AI and write `config.toml`

Ask which AI they have access to and pick the matching block in `config.example.toml`:

- **Logged into a command-line AI** (Claude Code, Codex, Gemini CLI): `provider = "command"` with
  `command = "claude -p"`, `"codex exec -"` or `"gemini -p"`. It uses their subscription; no key needed. Verify that
  the command works non-interactively: `echo 'Reply with {"ok": true}' | claude -p`.
- **An API key:** the `openai` / `anthropic` / Gemini / OpenRouter block. Have them run
  `.venv/bin/python -m sidekick save-key NAME_OF_KEY` in their own terminal (hidden input, saved to the keychain,
  works with the scheduler). Do not ask for the value.
- **Nothing paid:** a local model through Ollama or LM Studio (`ollama pull qwen3:8b`, then the localhost block), or
  Gemini's free tier.
- **Optional:** an `[ai.smart]` stronger model for ranking and writing, with a cheap or local model in `[ai]` for
  reading pages.

Also fill in:
- `[sidekick]`: keep the name `Bjorn` or let them rename it and pick a one-line personality.
- `[email]`: `preset`, `send_from` (suggest a new free Gmail just for the sidekick), `send_to` (where they read mail).
- `[weather]`: `city`.
- `[schedule]`: ask whether it should search at any time or only overnight (`only_between = "23:00-07:00"`), and how
  often (`scout_every_hours`, 6 to 24).

### Step 4: Email app password (the person does this)

For Gmail, give these steps and wait for them to confirm:
1. Sign in to the `send_from` account → myaccount.google.com → Security → turn on 2-Step Verification.
2. Open myaccount.google.com/apppasswords → name it `sidekick` → Create → copy the 16-letter code.
3. In their terminal, run `.venv/bin/python -m sidekick setup-email` and paste the code when asked.

If the app passwords page says it is unavailable, wait a few minutes after enabling 2-Step Verification. Work and
school accounts often block app passwords; suggest a personal Gmail as `send_from`. Other providers: use their app
password pages (Outlook, iCloud, Yahoo) and set `preset`.

### Step 5: Check, preview, first run

```
.venv/bin/python -m sidekick check
.venv/bin/python -m sidekick test-email
.venv/bin/python -m sidekick scout
.venv/bin/python -m sidekick mail --now
```

Fix anything `check` marks FAILED. Show them the preview and adjust `[sidekick] personality` if they want a different
tone. After `scout`, read `data/sidekick.log`. If very few postings matched, suggest more concrete focus areas or a
higher `max_pages`. Tell them to look for the email, including spam.

### Step 6: Schedule

Run `.venv/bin/python -m sidekick schedule`. On macOS this installs a LaunchAgent. On Linux and Windows it prints a
crontab line or a `schtasks` command: help them add it.

If they use an API key, make sure it was saved with `save-key`. The scheduler cannot see keys that exist only in a shell
profile.

### Step 7: Explain how to use it

- Briefings arrive daily after `send_after_hour`, plus immediately when a deadline is within 5 days.
- Reply `DONE`, `DONE except 2, 5`, or `SKIP 3`. A confirmation comes back within about 30 minutes.
- Their record is at `data/reports/applications.md` (and `.csv`).
- To change what it searches for, edit `profile.toml`. Changes apply from the next run.
- To stop: `python -m sidekick schedule --remove` (macOS), or remove the cron or scheduled task. Delete the app
  password to cut off email access.
