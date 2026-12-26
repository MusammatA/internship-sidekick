# internship-sidekick

**An AI sidekick that searches the web for internships and programs that fit *you*, checks every link, and emails you a
fun, readable daily briefing. Reply `DONE` when you've applied, and it keeps track of your applications for you.**

Works with whichever AI you already use: OpenAI, Claude, Gemini, OpenRouter, a free local model (Ollama, LM Studio,
llama.cpp), or a command-line AI you are logged into (Claude Code, Codex, Gemini CLI).

![Sample briefing email](docs/email-preview.png)

The header is a little animated pixel scene showing **your city's real weather** and the **season**: rain and an umbrella,
snow, thunderstorms, stars at night, cherry blossoms in spring, falling maple leaves in fall.

![Weather and season banners](docs/banner-gallery.png)

**Meet Bjorn**, the default sidekick: a pixel viking who changes outfits with the seasons, holds an umbrella when it
rains, and signs every email. Rename him and set his personality during setup.

---

## What it does

1. **Searches.** Your AI writes search queries from your profile, and each run focuses on a different area you listed.
2. **Checks every link.** Each page is opened at search time. The AI reads it against your profile: is it open, are
   you eligible (year, graduation date, work authorization, location), is it the right season? Job board
   listings, articles and closed postings are thrown out.
3. **Ranks.** The best ones get a "why you'd crush it" line and a concrete "next move" with a date.
4. **Emails you** once a day, or right away if a deadline is close. The email has a mission list, deadline countdowns,
   fit ratings and an **Open the application** button on every posting.
5. **Tracks.** Reply `DONE`, `DONE except 2, 5`, or `SKIP 3`. The sidekick confirms by email and keeps your record in
   `data/reports/applications.md` and `applications.csv` (opens in Excel or Google Sheets).
6. **Resumes.** If your AI hits a rate limit or your laptop sleeps, the next run picks up where the last one stopped.

## Setup

### The easy way (about 10 minutes, no files to edit)

```bash
git clone https://github.com/MusammatA/internship-sidekick.git
cd internship-sidekick
./install.sh                       # Windows (PowerShell): powershell -ExecutionPolicy Bypass -File install.ps1
```

The installer sets everything up and starts a guided setup that:
1. **Finds your AI.** It detects Claude Code, Codex CLI, Gemini CLI, Ollama, LM Studio or llama.cpp on your computer,
   or lets you paste an API key (OpenAI, Claude, Gemini, OpenRouter). Keys are stored in your system keychain, never
   in a file. It tests the connection before moving on.
2. **Asks about you.** School, year, target season, skills, projects, locations, work authorization. Your AI then
   suggests search angles for you.
3. **Connects email.** It opens the app-password page for you and tests the login.
4. **Adds the fun parts.** Your city for the weather banner, and your sidekick's name and personality.
5. **Sends you a sample briefing**, turns on the schedule, and runs your first search.

Needs Python 3.9 or newer. Run `python -m sidekick setup` again any time to redo it.

### Or let your AI set it up

Open this folder in your AI coding tool (Claude Code, Codex, Cursor, Gemini CLI...) and say:

> Read SETUP_WITH_AI.md and set this up for me.

### Or set it up by hand

```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m sidekick init            # creates profile.toml and config.toml for you to fill in
```

### 2. Tell it about you (`profile.toml`)

This file is what makes the search *yours*. Fill in your school or path, year, graduation date, target season, the
kinds of roles you want, skills, real projects and experience, locations, and work authorization.
`focus_areas` are rotated one per run, so list 3 to 8 different angles (for example: "fintech internships for
sophomores", "national lab research programs", "startups building developer tools").

Real projects and specifics give better matches and better "why you" lines.

### 3. Pick your AI (`config.toml` → `[ai]`)

Uncomment **one** block in `config.toml`:

| You use... | Set | Cost |
|---|---|---|
| OpenAI | `provider = "openai"`, key in `OPENAI_API_KEY` | pay per use, cents per run with a mini model |
| Claude (API) | `provider = "anthropic"`, key in `ANTHROPIC_API_KEY` | pay per use |
| Gemini | `provider = "openai"` + Gemini's `base_url`, key in `GEMINI_API_KEY` | free tier available |
| OpenRouter | `provider = "openai"` + OpenRouter `base_url` | many models, one key |
| Ollama / LM Studio / llama.cpp | `provider = "openai"` + `http://localhost:...` | free, runs on your computer |
| Claude Code / Codex / Gemini CLI | `provider = "command"`, `command = "claude -p"` etc. | uses your existing subscription |

Keys never go in the file. Run `python -m sidekick save-key OPENAI_API_KEY` (use your block's `api_key_env` name) to
store the key in your system keychain, or set it as an environment variable.

**Two models (optional):** the `[ai]` model reads every page (about 25 small calls per run), so a cheap or local
model is fine. Add `[ai.smart]` for a stronger model to rank and write the email (2 calls per run). For local
models, 7B parameters or larger reads pages well. For the writing, a bigger model is noticeably funnier and
more accurate.

### 4. Email (`config.toml` → `[email]`)

- `send_from` is the account that sends the briefing. A fresh free Gmail just for the sidekick keeps your inbox tidy.
- `send_to` is where you want to read it (your main or school email). You reply from there.

For Gmail, sending needs an **app password**:
1. Go to myaccount.google.com → Security → turn on **2-Step Verification**.
2. Go to **myaccount.google.com/apppasswords**, type a name like `sidekick`, and click **Create**.
3. Copy the 16-letter code, then run:

```bash
python -m sidekick setup-email     # paste the code when asked (it is hidden as you type)
```

The code is stored in your system keychain, never in the repo. Outlook, iCloud, Yahoo and Fastmail work the same
way with their own app passwords (set `preset`).

If the first email lands in spam, mark it **Not spam** once.

### 5. Weather (`config.toml` → `[weather]`)

Set `city = "Your City"`. Set `enabled = false` for no banner.

### 6. Test, then schedule

```bash
python -m sidekick check            # tests the AI, search, weather and email login
python -m sidekick test-email       # sends you a sample briefing
python -m sidekick preview --open   # sample email in your browser (add --ai to let your AI write it)
python -m sidekick scout            # a real search now (takes a few minutes)
python -m sidekick mail --now       # send the briefing now
python -m sidekick schedule         # run every 30 minutes from now on (macOS installs it; Linux and Windows print the line to add)
```

The schedule wakes it every 30 minutes. It checks your replies, searches every `scout_every_hours`, and sends the
daily briefing after `send_after_hour`. Use `only_between = "23:00-07:00"` to search only while you sleep. The
computer must be on (plugged in and awake) for runs to happen.

## Replying

| Reply with | Meaning |
|---|---|
| `DONE` | I applied to everything in this email |
| `DONE except 2, 5` | I applied to all except #2 and #5 (they show up again in later emails) |
| `SKIP 3` | Not interested in #3, never show it again |
| `DONE except 4 skip 2` | Both at once |

Postings you haven't answered appear under "Still open from earlier briefings" until the deadline passes.

## Privacy

- **Stays on your computer:** `profile.toml`, `config.toml`, everything in `data/` (your list, your applications,
  logs). All are in `.gitignore`.
- **Goes to the AI you chose:** your profile (minus your name, unless `share_name_with_ai = true`) and the text of
  job pages.
- **Goes to search engines:** the search queries. They are about roles, never about you by name.
- **Goes to Open-Meteo:** your city's coordinates, for the weather.
- Your email password stays in the system keychain.

## Customizing

- **Rename the sidekick** and give it a personality in `[sidekick]`.
- **Draw your own character:** `sidekick/sprite.json` holds 32×32 pixel grids, one per season and mood, plus a
  color palette.
- **Not a student?** It works for any job search. Describe what you want in `profile.toml`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `web search: no results` | Search engines rate-limit sometimes. It tries several automatically; wait and retry. |
| `HTTP 401` / "no API key found" | Save the key with `python -m sidekick save-key <NAME>`. The scheduler cannot see keys set only in `~/.zshrc`, but it can read the keychain. |
| AI rate limit / quota | Nothing to do. It pauses `pause_minutes_when_rate_limited` and resumes where it stopped. |
| Gmail login failed | 2-Step Verification must be on, and you need the app password, not your normal password. |
| Few matches | Add more concrete `focus_areas`, loosen `avoid`, raise `max_pages`. |

Logs are in `data/sidekick.log`. Tests: `python -m unittest`.

## License

MIT
