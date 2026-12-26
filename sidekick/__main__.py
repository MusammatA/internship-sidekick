"""internship-sidekick commands.   python -m sidekick <command>

  setup         guided setup: answers a few questions, finds your AI, connects email, turns on the schedule
  init          (manual alternative) create profile.toml and config.toml from the examples to edit by hand
  check         test your AI, the web search, the weather and your email login
  save-key NAME store an API key in the system keychain (e.g. save-key OPENAI_API_KEY), asked hidden
  setup-email   store your email app password in the system keychain (asked in the terminal, never shown)
  test-email    send yourself a sample briefing (sample postings, nothing is tracked)
  preview       build a sample email (sample postings) at data/reports/preview.html
  scout         search for postings now
  mail          read your DONE/SKIP replies and send the briefing if one is due
  tick          what the scheduler runs every 30 minutes: mail, and a scout when one is due
  schedule      set up the every-30-minutes schedule for this computer
"""
import datetime as dt
import os
import platform
import random
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path

from .core import DATA, REPORTS, ROOT, STATE, SetupError, config, load, log, norm_url, save, today


def cmd_init(_):
    for name in ("profile", "config"):
        dst, src = ROOT / f"{name}.toml", ROOT / f"{name}.example.toml"
        if dst.exists():
            print(f"{dst.name} already exists, leaving it alone")
        else:
            shutil.copy(src, dst)
            print(f"created {dst.name}  <- fill this in")
    print("\nNext: fill in profile.toml and config.toml (or ask your AI to: see SETUP_WITH_AI.md), then run:  python -m sidekick check")


def cmd_check(_):
    from . import ai, web, mailer, digest
    from .core import profile_for_ai
    ok = True
    print("profile ............", "ok" if profile_for_ai() else "missing")
    for role in ("fast", "smart"):
        try:
            out = ai.ask('Reply with JSON {"ok": true, "model": "<your model name>"}', role)
            print(f"AI ({role}) ..........", "ok ->", ai.describe(role), out.get("model", "") if isinstance(out, dict) else "")
        except Exception as e:
            ok = False
            print(f"AI ({role}) .......... FAILED: {e}")
    rows = web.search("summer internship software engineering apply", 3)
    print("web search .........", f"ok ({len(rows)} results)" if rows else "no results (DuckDuckGo may be rate limiting; try again later)")
    sc = digest.scene()
    print("weather ............", sc["words"] or "off (set [weather] city in config.toml)")
    e = mailer.settings()
    if not e:
        print("email .............. not set up (fill [email] in config.toml, then: python -m sidekick setup-email)")
    else:
        try:
            with mailer._smtp(e):
                pass
            print("email .............. ok, sends from", e["send_from"], "to", e["send_to"])
        except Exception as ex:
            ok = False
            print("email .............. FAILED:", ex)
    print("\nAll good." if ok else "\nFix the FAILED lines above, then run check again.")


def cmd_setup_email(_):
    from . import mailer
    mailer.setup_interactive()


SAMPLE = [
    {"company": "Example Robotics", "program": "Software Engineering Intern, Summer", "deadline": "", "location": "Remote (US)",
     "fit": "strong", "why": "Your Python and data projects match the team's test-automation work.",
     "next_step": "Update your resume's project section, then apply this week.",
     "keep_in_mind": ["Paid, 12 weeks", "Resume + short questions, no cover letter"], "url": "https://example.com/careers/1"},
    {"company": "City Science Lab", "program": "Undergraduate Research Fellowship", "deadline": "", "location": "On site",
     "fit": "good", "why": "Open to first- and second-year students with coding experience.",
     "next_step": "Ask a professor for a recommendation today.", "keep_in_mind": ["One recommendation letter", "Stipend + housing"],
     "url": "https://example.org/fellowship"},
    {"company": "Bright Analytics", "program": "Data Science Intern", "deadline": "", "location": "Hybrid",
     "fit": "stretch", "why": "Asks for SQL and statistics, which you have, and prefers juniors.",
     "next_step": "Apply anyway; mention your statistics coursework.", "keep_in_mind": [], "url": "https://example.net/jobs/ds"},
]


def cmd_preview(args):
    from . import digest
    from .tracker import load_apps
    posts = [dict(p, status="new") for p in SAMPLE]
    for p, days in zip(posts, (2, 9, 30)):
        p["deadline"] = str(today() + dt.timedelta(days=days))
    sc = digest.scene()
    if "--ai" in args:
        brief = digest.write_briefing(posts, [], 0, sc)
    else:
        brief = {"subject": "3 new quests, first deadline in 2 days", "headline": "Fresh loot from the internet",
                 "mission": ["Apply to #1 Example Robotics in the next 2 days", "Ask for a recommendation for #2 today",
                             "Take a swing at #3 before the month is out"],
                 "briefing": "This is a preview with sample postings. Run with --ai to have your AI write this part in the sidekick's voice.",
                 "weather_line": "Whatever the sky is doing, applications can be done indoors.", "signoff": random.choice(digest.SIGNOFFS)}
    text, html = digest.build(posts, [], "DEMO", brief, sc)
    if sc.get("gif"):
        (REPORTS / "banner.gif").write_bytes(sc["gif"])
        html = html.replace("cid:sidekick-banner", "banner.gif")
    out = REPORTS / "preview.html"
    out.write_text(f"<html><head><meta charset='utf-8'><title>Preview</title></head><body style='margin:0'>"
                   f"<div style='font:13px -apple-system,Arial;color:#555;padding:12px 20px;border-bottom:1px solid #ddd'>"
                   f"Subject: <b>{digest.subject(brief, 'DEMO')}</b></div>{html}</body></html>")
    print(f"wrote {out}")
    if "--open" in args:
        import webbrowser
        webbrowser.open(out.as_uri())


def cmd_setup(_):
    from .setup_wizard import run
    run()


def cmd_save_key(args):
    import getpass
    import keyring
    if not args:
        return print("Usage: python -m sidekick save-key OPENAI_API_KEY   (use the api_key_env name from config.toml)")
    key = getpass.getpass(f"Paste the value for {args[0]} (hidden while you type): ").strip()
    keyring.set_password("internship-sidekick", args[0], key)
    print("Saved in your system keychain. The sidekick (and its scheduler) will find it there.")


def cmd_test_email(args):
    from . import digest, mailer
    e = mailer.settings()
    if not e:
        return print("Email is not set up yet: python -m sidekick setup-email")
    posts = [dict(p, status="new") for p in SAMPLE]
    for p, days in zip(posts, (2, 9, 30)):
        p["deadline"] = str(today() + dt.timedelta(days=days))
    sc = digest.scene()
    brief = digest.write_briefing(posts, [], 0, sc)
    brief["subject"] = "Sample briefing: this is how they will look"
    text, html = digest.build(posts, [], "TEST", brief, sc)
    mailer.send(e, digest.subject(brief, "TEST"), text, html, banner_gif=sc.get("gif"))
    print(f"Sent a sample to {e['send_to']}. Not there in a minute? Check spam and mark it 'Not spam'.")


def cmd_scout(_):
    from .scout import scout
    return scout()


def cmd_mail(args):
    from . import digest, mailer
    from .tracker import apply_reply, days_left, expire_old, load_apps, parse_reply, sort_key, write_tracker
    apps = load_apps()
    expire_old(apps)
    e = mailer.settings()
    if not e:
        save("applications.json", apps)
        write_tracker(apps)
        return log("email is not set up yet: python -m sidekick setup-email")
    for bid, body, mid in mailer.fetch_replies(e, set(apps["batches"])):
        r = parse_reply(body)
        if not (r["done"] or r["skip"]):
            continue
        applied, skipped = apply_reply(apps, bid, r)
        total = sum(p["status"] == "applied" for p in apps["postings"].values())
        log(f"reply to #{bid}: {len(applied)} applied, {len(skipped)} skipped")
        mailer.send(e, f"Re: {config().get('sidekick', {}).get('name', 'Bjorn')} | logged #{bid}",
                    digest.confirmation(applied, skipped, total), reply_to_id=mid)
        save("applications.json", apps)
    new = [p for p in apps["postings"].values() if p["status"] == "new"]
    sched = config().get("schedule", {})
    last = max([b["sent_at"] for b in apps["batches"].values()] or [0])
    urgent = any(days_left(p) is not None and days_left(p) <= 5 for p in new)
    daily_due = dt.datetime.now().hour >= sched.get("send_after_hour", 8) and dt.date.fromtimestamp(last) < today()
    if new and (daily_due or urgent or "--now" in args):
        bid = "".join(random.choices(string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789", k=4))
        new = sorted(new, key=sort_key)
        waiting = [p for p in apps["postings"].values() if p["status"] == "emailed"]
        sc = digest.scene()
        brief = digest.write_briefing(new, waiting, sum(p["status"] == "applied" for p in apps["postings"].values()), sc)
        text, html = digest.build(new, waiting, bid, brief, sc)
        mid = mailer.send(e, digest.subject(brief, bid), text, html, banner_gif=sc.get("gif"))
        for p in new:
            p["status"], p["batch"] = "emailed", bid
        apps["batches"][bid] = {"sent_at": time.time(), "message_id": mid, "urls": [norm_url(p["url"]) for p in new]}
        log(f"emailed {len(new)} postings as #{bid}")
    save("applications.json", apps)
    write_tracker(apps)


def _in_window(spec, now):
    """'23:00-07:00' -> is now inside it? Empty spec = always."""
    if not spec:
        return True
    a, b = [dt.time(*map(int, x.split(":"))) for x in spec.split("-")]
    t = now.time()
    return a <= t < b if a < b else (t >= a or t < b)


def cmd_tick(args):
    lock = STATE / "tick.lock"
    if lock.exists() and time.time() - lock.stat().st_mtime < 3 * 3600:
        return log("previous tick still running; skipping")
    lock.write_text(str(os.getpid()))
    try:
        from .ai import RateLimited
        sched = config().get("schedule", {})
        try:
            cmd_mail([])
        except Exception as e:
            log(f"mail step failed: {e}")
        st = load("schedule.json", {"last_scout": 0, "paused_until": 0})
        due = time.time() - st["last_scout"] >= sched.get("scout_every_hours", 12) * 3600
        unfinished = (load("run.json", {}) or {}).get("done") is False
        if (due or unfinished) and time.time() >= st["paused_until"] and _in_window(sched.get("only_between", ""), dt.datetime.now()):
            try:
                cmd_scout([])
                st["last_scout"] = time.time()
                cmd_mail([])
            except RateLimited as e:
                st["paused_until"] = time.time() + sched.get("pause_minutes_when_rate_limited", 60) * 60
                log(f"AI rate limit / quota reached; pausing and resuming where it stopped later. ({str(e)[:120]})")
            save("schedule.json", st)
    finally:
        lock.unlink(missing_ok=True)


def cmd_schedule(args):
    py = sys.executable
    system = platform.system()
    if system == "Darwin":
        plist = Path.home() / "Library/LaunchAgents/dev.internship-sidekick.plist"
        body = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>dev.internship-sidekick</string>
<key>ProgramArguments</key><array><string>{py}</string><string>-m</string><string>sidekick</string><string>tick</string></array>
<key>WorkingDirectory</key><string>{ROOT}</string>
<key>StartInterval</key><integer>1800</integer><key>RunAtLoad</key><true/>
<key>StandardOutPath</key><string>{DATA}/launchd.log</string><key>StandardErrorPath</key><string>{DATA}/launchd.log</string>
</dict></plist>"""
        if "--remove" in args:
            subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
            plist.unlink(missing_ok=True)
            return print("schedule removed")
        plist.write_text(body)
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        subprocess.run(["launchctl", "load", str(plist)], check=True)
        print(f"Scheduled every 30 minutes (and at login): {plist}\nRemove with: python -m sidekick schedule --remove")
    elif system == "Windows":
        if "--remove" in args:
            subprocess.run(["schtasks", "/Delete", "/TN", "internship-sidekick", "/F"])
            return
        tr = f'cmd /c cd /d "{ROOT}" && "{py}" -m sidekick tick'
        r = subprocess.run(["schtasks", "/Create", "/SC", "MINUTE", "/MO", "30", "/TN", "internship-sidekick", "/TR", tr, "/F"],
                           capture_output=True, text=True)
        print("Scheduled every 30 minutes (Task Scheduler: internship-sidekick).\nRemove with: python -m sidekick schedule --remove"
              if r.returncode == 0 else f"Could not create the task: {r.stderr or r.stdout}")
    else:
        line = f"*/30 * * * * cd '{ROOT}' && '{py}' -m sidekick tick >> '{DATA}/cron.log' 2>&1"
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        kept = "".join(l + "\n" for l in cur.splitlines() if "sidekick tick" not in l)
        if "--remove" in args:
            subprocess.run(["crontab", "-"], input=kept, text=True)
            return print("schedule removed")
        r = subprocess.run(["crontab", "-"], input=kept + line + "\n", text=True)
        print("Scheduled every 30 minutes (crontab).\nRemove with: python -m sidekick schedule --remove"
              if r.returncode == 0 else "Could not edit crontab. Add this line with `crontab -e`:\n" + line)


COMMANDS = {"setup": cmd_setup, "save-key": cmd_save_key, "test-email": cmd_test_email, "init": cmd_init, "check": cmd_check, "setup-email": cmd_setup_email, "preview": cmd_preview,
            "scout": cmd_scout, "mail": cmd_mail, "tick": cmd_tick, "schedule": cmd_schedule}


def main():
    args = sys.argv[1:]
    if not args or args[0] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if not args else 2)
    try:
        COMMANDS[args[0]](args[1:])
    except SetupError as e:
        print(e.code if isinstance(e.code, str) else e, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
