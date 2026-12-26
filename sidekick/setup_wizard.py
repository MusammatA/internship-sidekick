"""python -m sidekick setup: the guided setup. Asks questions, finds your AI, writes the two settings files,
connects email, sends a test briefing, and turns on the schedule. Nothing to edit by hand."""
import getpass
import json
import os
import shutil
import sys
import urllib.request
import webbrowser

from . import core

B, D, R = "\033[1m", "\033[2m", "\033[0m"
if not sys.stdout.isatty() or os.name == "nt" and not os.environ.get("WT_SESSION"):
    B = D = R = ""


def say(text=""):
    print(text)


def ask(q, default="", required=False):
    hint = f" {D}[{default}]{R}" if default else ""
    while True:
        a = input(f"{B}{q}{R}{hint}\n> ").strip()
        if a or not required or default:
            return a or default
        print("  (this one is needed)")


def ask_list(q, default=""):
    a = ask(q + f" {D}(separate with commas){R}", default)
    return [x.strip() for x in a.split(",") if x.strip()]


def yes(q, default=True):
    a = input(f"{B}{q}{R} {D}[{'Y/n' if default else 'y/N'}]{R} ").strip().lower()
    return default if not a else a.startswith("y")


def choose(q, options):
    """options: list of (label, value). Returns value."""
    say(f"{B}{q}{R}")
    for i, (label, _) in enumerate(options, 1):
        say(f"  {i}. {label}")
    while True:
        a = input("> ").strip()
        if a.isdigit() and 1 <= int(a) <= len(options):
            return options[int(a) - 1][1]
        print(f"  type a number from 1 to {len(options)}")


def toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in v) + "]"
    return json.dumps(v, ensure_ascii=False)        # JSON strings are valid TOML basic strings


def write_toml(path, sections):
    lines = ["# Written by `python -m sidekick setup`. Safe to edit by hand; run setup again any time.", ""]
    for name, values in sections.items():
        if name:
            lines.append(f"[{name}]")
        for k, v in values.items():
            if v is not None:
                lines.append(f"{k} = {toml_value(v)}")
        lines.append("")
    path.write_text("\n".join(lines))


# ---------------------------------------------------------------------------------------------- AI
def _ollama_models():
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except Exception:
        return []


def _openai_models(port):
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/v1/models", timeout=2) as r:
            return [m["id"] for m in json.load(r).get("data", [])]
    except Exception:
        return []


KEY_PROVIDERS = {
    "openai": ("OpenAI API key", {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4.1-mini",
                                  "api_key_env": "OPENAI_API_KEY"}, "https://platform.openai.com/api-keys"),
    "anthropic": ("Anthropic (Claude) API key", {"provider": "anthropic", "model": "claude-haiku-5-5", "api_key_env": "ANTHROPIC_API_KEY"},
                  "https://console.anthropic.com/settings/keys"),
    "gemini": ("Google Gemini API key (has a free tier)", {"provider": "openai", "model": "gemini-2.5-flash",
               "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "api_key_env": "GEMINI_API_KEY"},
               "https://aistudio.google.com/apikey"),
    "openrouter": ("OpenRouter API key (many models, one key)", {"provider": "openai", "base_url": "https://openrouter.ai/api/v1",
                   "model": "openai/gpt-4.1-mini", "api_key_env": "OPENROUTER_API_KEY"}, "https://openrouter.ai/keys"),
}
SMART_MODEL = {"OPENAI_API_KEY": "gpt-4.1", "ANTHROPIC_API_KEY": "claude-sonnet-5-6", "GEMINI_API_KEY": "gemini-2.5-pro"}


def detect_ai():
    found = []
    for cmd, label, line in (("claude", "Claude Code (uses your Claude subscription)", "claude -p"),
                             ("codex", "Codex CLI (uses your ChatGPT subscription)", "codex exec -"),
                             ("gemini", "Gemini CLI (free with a Google account)", "gemini")):
        if shutil.which(cmd):
            found.append((label, {"provider": "command", "command": line, "timeout_seconds": 600}))
    for m in _ollama_models()[:4]:
        found.append((f"Ollama on this computer: {m} (free, private)",
                      {"provider": "openai", "base_url": "http://localhost:11434/v1", "model": m, "timeout_seconds": 600}))
    for port, app in ((1234, "LM Studio"), (8080, "llama.cpp server"), (8000, "local server (vLLM)")):
        for m in _openai_models(port)[:3]:
            found.append((f"{app} on this computer: {m} (free, private)",
                          {"provider": "openai", "base_url": f"http://localhost:{port}/v1", "model": m, "timeout_seconds": 600}))
    for key, (label, block, _) in KEY_PROVIDERS.items():
        if os.environ.get(block["api_key_env"]):
            found.append((f"{label.split(' API')[0]} (key found in {block['api_key_env']})", dict(block)))
    return found


def _test_ai(block):
    core._cache["config"] = {"ai": block}
    from . import ai
    try:
        out = ai.ask('Reply with JSON {"ok": true}', "fast", retries=1)
        return isinstance(out, dict), ""
    except Exception as e:
        return False, str(e)[:300]
    finally:
        core._cache.pop("config", None)


def setup_ai():
    say(f"\n{B}Step 1 of 5: your AI{R}")
    while True:
        found = detect_ai()
        options = found + [(label + "  (paste a key)", ("key", k)) for k, (label, _, _) in KEY_PROVIDERS.items()]
        options.append(("Something else (I'll type the details)", ("custom", None)))
        if found:
            say(f"Found {len(found)} on this computer.")
        pick = choose("Which AI should the sidekick use?", options)
        if isinstance(pick, tuple) and pick[0] == "key":
            label, block, url = KEY_PROVIDERS[pick[1]]
            block = dict(block)
            say(f"Get a key at {url}")
            if yes("Open that page in your browser?", True):
                webbrowser.open(url)
            key = getpass.getpass(f"Paste your {label} (hidden while you type): ").strip()
            if not key:
                continue
            try:
                import keyring
                keyring.set_password("internship-sidekick", block["api_key_env"], key)
                say(f"{D}Saved in your system keychain (not in any file).{R}")
            except Exception:
                os.environ[block["api_key_env"]] = key
                say(f"No system keychain here. Add this line to your shell profile so the scheduler sees it:\n"
                    f"  export {block['api_key_env']}=<your key>")
            os.environ.setdefault(block["api_key_env"], key)
        elif isinstance(pick, tuple):
            block = {"provider": choose("What kind?", [("OpenAI-compatible server (most local and cloud APIs)", "openai"),
                                                         ("Command-line AI (reads the prompt on stdin)", "command")])}
            if block["provider"] == "openai":
                block["base_url"] = ask("Base URL", "http://localhost:11434/v1")
                block["model"] = ask("Model name", required=True)
                env = ask("Name of the environment variable holding the API key (empty if none)")
                if env:
                    block["api_key_env"] = env
            else:
                block["command"] = ask("Command", "claude -p")
            block["timeout_seconds"] = 600
        else:
            block = pick
        say(f"{D}Testing...{R}")
        ok, err = _test_ai(block)
        if ok:
            say("Works.")
            break
        say(f"That did not work: {err}\nLet's try again.")
    smart = None
    env = block.get("api_key_env")
    if env in SMART_MODEL and block.get("model") != SMART_MODEL[env]:
        if yes(f"Use the stronger {SMART_MODEL[env]} for ranking and writing the email? (2 calls a day, better jokes)", True):
            smart = {"model": SMART_MODEL[env]}
    return block, smart


# ---------------------------------------------------------------------------------------------- profile
def suggest_focus(block, prof):
    core._cache["config"] = {"ai": block}
    from . import ai
    try:
        out = ai.ask("Suggest 5 distinct web-search focus areas (each under 12 words) for this person's internship/program "
                     f"search. Profile: {json.dumps(prof)}. Return JSON {{\"focus_areas\": [\"...\"]}}", "fast", retries=1)
        return [x for x in out.get("focus_areas", []) if isinstance(x, str)][:6]
    except Exception:
        return []
    finally:
        core._cache.pop("config", None)


def setup_profile(block):
    say(f"\n{B}Step 2 of 5: about you{R}  {D}(this makes the search specific to you; Enter skips optional ones){R}")
    say(f"{D}Your answers are saved in profile.toml on this computer and sent to the AI you picked (your name is not).{R}\n")
    p = {}
    p["name"] = ask("Your first name (only for the email greeting)")
    p["share_name_with_ai"] = False
    p["school"] = ask("School or path (university, community college, bootcamp, self-taught...)", required=True)
    p["year"] = ask("Year (e.g. sophomore, 2nd year, recent grad)", required=True)
    p["graduation"] = ask("Expected graduation (e.g. May 2029)")
    p["majors"] = ask_list("Major(s) or field", "")
    p["target_season"] = ask("What season are you applying for? (e.g. Summer 2027)", required=True)
    p["looking_for"] = ask_list("What kinds of opportunities? (e.g. software internships, research programs, fellowships)",
                                "internships, research programs")
    p["skills"] = ask_list("Skills, tools and coursework (e.g. Python, SQL, React, statistics)")
    say(f"{B}Projects and experience{R} {D}(the more specific, the better the matches; finish with an empty line){R}")
    exp = []
    while True:
        line = input("  - ").strip()
        if not line:
            break
        exp.append("- " + line)
    p["experience"] = "\n".join(exp)
    p["locations"] = ask_list("Where can you work?", "Remote, anywhere in the US")
    p["work_authorization"] = ask("Work authorization (e.g. US citizen, permanent resident, F-1 needs CPT)", required=True)
    p["interests"] = ask_list("Industries or topics you're excited about (optional)")
    p["avoid"] = ask_list("Anything to avoid? (optional, e.g. unpaid roles)", "unpaid roles")
    p["notes"] = ask("Anything else that helps? (optional: GPA, first-generation, programs you already know about...)")
    say(f"{D}Thinking of search angles for you...{R}")
    focus = suggest_focus(block, {k: v for k, v in p.items() if k not in ("name", "share_name_with_ai")})
    if focus:
        say("Suggested focus areas (one is searched per run, in rotation):")
        for f in focus:
            say(f"  - {f}")
        if not yes("Use these?", True):
            focus = []
    if not focus:
        focus = ask_list("Type 3-6 focus areas", ", ".join(p["looking_for"])) or p["looking_for"]
    p["focus_areas"] = focus
    return p


# ---------------------------------------------------------------------------------------------- email
def setup_email():
    say(f"\n{B}Step 3 of 5: email{R}")
    send_to = ask("Where do you want to RECEIVE the briefing? (your main or school email)", required=True)
    say(f"{D}The briefing is sent from an account the sidekick logs into. A separate free Gmail just for it is tidiest;\n"
        f"school and work accounts often block this kind of login.{R}")
    preset = choose("Which kind of account will SEND it?", [("Gmail", "gmail"), ("Outlook / Hotmail", "outlook"),
                                                              ("iCloud", "icloud"), ("Yahoo", "yahoo"), ("Fastmail", "fastmail")])
    send_from = ask("Its address", send_to if preset == "gmail" and send_to.endswith("@gmail.com") else "", required=True)
    pages = {"gmail": "https://myaccount.google.com/apppasswords", "outlook": "https://account.live.com/proofs/AppPassword",
             "icloud": "https://account.apple.com/account/manage", "yahoo": "https://login.yahoo.com/account/security",
             "fastmail": "https://app.fastmail.com/settings/security/integrations"}
    say(f"\nIt needs an {B}app password{R} for that account (a separate password just for this app, not your normal one).")
    if preset == "gmail":
        say("  1. 2-Step Verification must be on (myaccount.google.com > Security).\n"
            "  2. On the page that opens, type the name 'sidekick' and click Create.\n"
            "  3. Copy the 16-letter code from the yellow box.")
    else:
        say(f"  Create one on your provider's security page, then copy it.")
    if yes("Open that page in your browser now?", True):
        webbrowser.open(pages[preset])
    from . import mailer
    while True:
        try:
            pw = mailer.clean_app_password(getpass.getpass("Paste the app password (hidden while you type): "), preset)
            say(f"{D}Testing the login...{R}")
            mailer.save_password(send_from, send_to, preset, pw)
            say("Connected. Password saved in your system keychain.")
            os.environ["SIDEKICK_EMAIL_PASSWORD"] = pw
            return {"preset": preset, "send_from": send_from, "send_to": send_to}, True
        except SystemExit as e:
            say(str(e))
            if not yes("Try again?", True):
                say("Skipping email for now. Run `python -m sidekick setup-email` later.")
                return {"preset": preset, "send_from": send_from, "send_to": send_to}, False


# ---------------------------------------------------------------------------------------------- main
def run():
    say(f"\n{B}internship-sidekick setup{R}\nAbout 10 minutes. You can stop with Ctrl+C and run this again any time.")
    if (core.ROOT / "profile.toml").exists() and not yes("You already have settings. Start over and replace them?", False):
        return say("Kept your settings. Edit profile.toml / config.toml directly, or run setup again to replace them.")
    block, smart = setup_ai()
    prof = setup_profile(block)
    email, email_ok = setup_email()
    say(f"\n{B}Step 4 of 5: the fun parts{R}")
    from . import banner
    while True:
        city = ask("Your city, for the weather in the email banner (Enter for none)")
        if not city:
            weather = {"enabled": False}
            break
        try:
            lat, lon, label = banner.geocode(city)
            if yes(f"Found {label}. Right?", True):
                weather = {"city": label, "lat": lat, "lon": lon, "enabled": True}
                break
        except Exception as e:
            say(f"  {e}")
    name = ask("Name your sidekick", "Bjorn")
    personality = ask("Its personality, in a few words", "Theatrical viking energy, dry humor, very organized.")
    say(f"\n{B}Step 5 of 5: schedule{R}")
    night = yes("Search only overnight (11pm-7am) instead of any time?", False)
    every = ask("Search how often, in hours?", "12")
    write_toml(core.ROOT / "profile.toml", {"": prof})
    ai_section = dict(block)
    sections = {"sidekick": {"name": name, "personality": personality}, "ai": ai_section}
    if smart:
        sections["ai.smart"] = smart
    sections.update({
        "search": {"search_mode": "builtin", "queries": 8, "results_per_query": 8, "max_pages": 25, "keep_per_run": 6},
        "email": email, "weather": weather,
        "schedule": {"scout_every_hours": int(every) if every.isdigit() else 12, "only_between": "23:00-07:00" if night else "",
                     "send_after_hour": 8, "pause_minutes_when_rate_limited": 60}})
    write_toml(core.ROOT / "config.toml", sections)
    core._cache.clear()
    say(f"\nSaved profile.toml and config.toml. {D}(Both stay on this computer.){R}")
    from .__main__ import cmd_preview, cmd_schedule, cmd_scout, cmd_test_email
    if email_ok and yes("Send yourself a sample briefing now, to see how it looks?", True):
        cmd_test_email([])
    else:
        cmd_preview(["--open"])
    if yes("Turn on the automatic schedule (checks every 30 minutes)?", True):
        cmd_schedule(["--yes"])
    if yes("Run the first real search now? (takes a few minutes)", True):
        cmd_scout([])
        from .__main__ import cmd_mail
        cmd_mail(["--now"])
    say(f"\n{B}All set.{R} Reply DONE / DONE except 2 / SKIP 3 to the briefings. Your record: data/reports/applications.md")
