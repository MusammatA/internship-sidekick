# Notes for AI coding assistants

- If the user wants this set up, follow SETUP_WITH_AI.md step by step.
- Never ask for, print, or store passwords or API keys. The email app password goes in via `python -m sidekick setup-email`.
- `profile.toml`, `config.toml` and `data/` hold the user's personal information: never commit them or copy their
  contents elsewhere.
- Code: `sidekick/` (ai.py = AI providers, scout.py = search pipeline, digest.py = email, banner.py = weather art,
  mailer.py = SMTP/IMAP, tracker.py = applications). Tests: `python -m unittest`.
