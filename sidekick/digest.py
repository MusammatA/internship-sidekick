"""The briefing email: weather banner, a funny headline, this week's mission, and one card per posting.

The AI writes the words (in the sidekick's voice). The facts (links, deadlines, eligibility) come from the
checked postings and are never rewritten by it.
"""
import datetime as dt
import html as _html
import json
import random
import re

from .ai import AIError, ask, describe
from .core import SetupError, config, first_name, log, parse_deadline, profile_for_ai, sidekick_name, STATE, today
from .tracker import days_left, deadline_str, load_apps, sort_key

SANS = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica Neue,Helvetica,Arial,sans-serif"
MONO = "SF Mono,Menlo,Consolas,monospace"
_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]")
FIT = {"strong": ("STRONG FIT", "practically has your name on it", "#2b8a3e", "#ebfbee"),
       "good": ("SOLID FIT", "very doable", "#1971c2", "#e7f5ff"),
       "stretch": ("STRETCH", "worth a swing anyway", "#9c36b5", "#f8f0fc")}
SIGNOFFS = ["Rejection is just a company admitting it can't handle you. Statistically.",
            "Every recruiter was once a confused student too. Probably.",
            "Apply now, panic later. It's tradition.",
            "One application a day keeps the 'so what are you doing this summer?' question away.",
            "The internship market is a dragon. Luckily, you brought a spreadsheet."]
CHEERS = ["A mug of hot cocoa is raised in your honor.", "The crowd erupts in polite but sincere applause.",
          "A small, dignified victory dance has been performed."]
MILESTONES = {1: "FIRST BLOOD. Your first application is in the books, and the hardest one is behind you.",
              5: "Five in. The bards are starting to write songs about you.",
              10: "Ten applications. That's a whole crew.",
              25: "Twenty-five. Recruiters now whisper your name in fear and respect.",
              50: "Fifty. You are officially a legend.",
              100: "One hundred. Speechless. And that never happens."}
BRIEF_KEYS = ("subject", "headline", "mission", "briefing", "weather_line", "signoff")


def scene():
    """Today's weather + season, the animated banner for it, and matching colors."""
    try:
        w_cfg = config().get("weather", {})
    except SetupError:
        w_cfg = {}
    fallback = {"accent": "#1c7ed6", "soft": "#e7f5ff", "ink": "#1864ab", "weather_tint": "#eef2f5"}
    empty = {"weather": {"cond": "clear"}, "season": "", "gif": None, "theme": fallback, "words": ""}
    if w_cfg.get("enabled", True) is False:
        return empty
    try:
        from . import banner
    except Exception as e:
        log(f"banner unavailable ({e}); install Pillow for the picture")
        return empty
    lat, lon, place = w_cfg.get("lat"), w_cfg.get("lon"), w_cfg.get("city", "")
    if "REPLACE" in place:
        place = ""
    if (lat is None or lon is None) and place:
        try:
            lat, lon, place = banner.geocode(place)
        except Exception as e:
            log(f"weather: {e}")
    if lat is None or lon is None:
        return empty
    w = banner.get_weather(lat, lon, STATE / "weather.json")
    season = banner.season_for(today().month, southern=lat < 0)
    try:
        gif, th = banner.render(w, season)
    except Exception as e:
        log(f"banner failed ({e}); sending without it")
        gif, th = None, banner.theme(w, season)
    words = f"{place} · {w['temp']}°F · {banner.WORDS[w['cond']]}" if w.get("temp") is not None else place
    return {"weather": w, "season": season, "gif": gif, "theme": th, "words": words}


def _due(p):
    d, n = parse_deadline(p.get("deadline")), days_left(p)
    if not d:
        return "Rolling / no deadline listed", "#495057", "#f1f3f5"
    label = f"Due {d:%a %b} {d.day} · {n} day{'s' if n != 1 else ''} left"
    if n <= 3:
        return label + " · drop everything", "#c92a2a", "#fff5f5"
    if n <= 10:
        return label + " · sharpen your pencil", "#d9480f", "#fff4e6"
    return label, "#2b8a3e", "#ebfbee"


def write_briefing(new, waiting, applied_total, sc):
    name, tone = sidekick_name(), config().get("sidekick", {}).get("personality", "")
    facts = [{"n": i, "company": p["company"], "program": p["program"], "deadline": deadline_str(p), "days_left": days_left(p),
              "fit": p.get("fit"), "next_step": p.get("next_step"), "keep_in_mind": p.get("keep_in_mind", [])}
             for i, p in enumerate(new, 1)]
    student = {k: profile_for_ai().get(k) for k in ("school", "year", "majors", "target_season")}
    prompt = f"""You are {name}, a funny, warm, extremely competent career sidekick. {tone}
You write today's internship briefing email to a student (never use or invent their name). Student: {json.dumps(student)}.
Today: {today():%A %B %d, %Y}. Weather outside: {sc.get('words') or 'unknown'} ({sc.get('season') or ''}).
Job hunting is depressing, so make it fun to read: 2-3 real jokes (dry, self-aware, playful; nothing mean or cringe), but every
fact stays exact. Never use emoji or emoticons. Keep it easy to skim.
New postings (checked open today), numbered as in the email: {json.dumps(facts, ensure_ascii=False)}
Older postings still not applied to: {len(waiting)}. Applications sent so far: {applied_total}.
Return JSON with:
- subject: under 65 characters, funny but specific (count + the most urgent deadline or company)
- headline: 3-8 words, a punchy funny title
- mission: exactly 3 short action items for this week, most urgent first, each under 16 words, with dates and "#n" refs
- briefing: 35-70 words, the overall read on this batch, one or two jokes, no lists
- weather_line: one funny sentence linking today's weather to applying
- signoff: one short funny, encouraging line, max 16 words. Do not sign your name (the email adds it)"""
    try:
        out = ask(prompt, "smart")
        if isinstance(out, dict) and out.get("briefing"):
            clean = lambda v: _EMOJI.sub("", str(v)).strip()
            brief = {k: clean(out.get(k, "")) for k in BRIEF_KEYS if k != "mission"}
            brief["mission"] = [clean(m) for m in (out.get("mission") or [])][:3]
            if all(brief.values()):
                return brief
    except AIError as e:
        log(f"briefing writer unavailable ({e}); using the template")
    urgent = sorted(new, key=sort_key)
    first = parse_deadline(urgent[0].get("deadline")) if urgent else None
    return {"subject": f"{len(new)} new quests" + (f", first deadline {first:%b} {first.day}" if first else ""),
            "headline": "Fresh loot from the internet",
            "mission": [f"Apply to #{new.index(p) + 1} {p['company']} by {deadline_str(p)}" for p in urgent[:3]],
            "briefing": "Everything below was opened and checked today and fits your profile. Sorted by deadline: start at the top.",
            "weather_line": "Whatever the sky is doing, applications can be done indoors.",
            "signoff": random.choice(SIGNOFFS)}


def subject(brief, bid):
    return f"{sidekick_name()} | {brief['subject']} #{bid}"


def build(new, waiting, bid, brief, sc):
    """Returns (plain_text, html). The banner image is referenced as cid:sidekick-banner."""
    e = _html.escape
    new = sorted(new, key=sort_key)
    sk = sidekick_name()
    applied_total = sum(p["status"] == "applied" for p in load_apps()["postings"].values())
    th = sc["theme"]
    acc, soft, ink = th["accent"], th["soft"], th["ink"]
    soon = sum(1 for p in new + waiting if days_left(p) is not None and days_left(p) <= 14)
    greet = first_name()
    today_s = f"{today():%A, %B} {today().day}"
    # plain text
    t = [f"{sk.upper()} | {brief['headline']}", sc.get("words", ""), "", f"{greet}," if greet else "", brief["briefing"], "",
         "THIS WEEK'S MISSION"] + [f"  {i}. {m}" for i, m in enumerate(brief["mission"], 1)] + [
        "", f"{len(new)} new · {soon} due within 14 days · {applied_total} applied so far", "",
        "REPLY:  DONE = applied to all  |  DONE except 2, 5 = all but those  |  SKIP 3 = drop #3", ""]
    for i, p in enumerate(new, 1):
        fit = FIT.get(p.get("fit"), FIT["good"])
        t += [f"{i}. {p['company']} — {p['program']}", f"   {_due(p)[0]} | {fit[0]}: {fit[1]} | {p.get('location', '')}",
              f"   Apply: {p['url']}", f"   Why you'd crush it: {p.get('why', '')}", f"   Your next move: {p.get('next_step', '')}"]
        t += [f"   - {k}" for k in p.get("keep_in_mind", [])] + [""]
    if waiting:
        t += ["STILL OPEN FROM EARLIER BRIEFINGS (reply DONE to that email once applied):"]
        t += [f"   {p['company']} — {p['program']} — {_due(p)[0]} — #{p.get('batch')}" for p in sorted(waiting, key=sort_key)] + [""]
    t += [brief["weather_line"], "", brief["signoff"], f"— {sk}"]
    # html
    chip = lambda txt, fg, bg: (f"<span style='display:inline-block;font:600 12px/1 {SANS};color:{fg};background:{bg};"
                                f"padding:6px 10px;border-radius:999px;margin:0 6px 6px 0'>{e(txt)}</span>")
    row = lambda inner, pad="8px 28px": f"<tr><td style='background:#ffffff;padding:{pad}'>{inner}</td></tr>"
    h = [f"<div style='background:{th['weather_tint']};padding:24px 10px;font-family:{SANS};color:#212529'>"
         f"<table role='presentation' align='center' width='640' cellpadding='0' cellspacing='0' style='max-width:640px;width:100%'>"]
    if sc.get("gif"):
        h.append(f"<tr><td><img src='cid:sidekick-banner' width='640' alt='{e(sk)} in today&#39;s weather' "
                 "style='display:block;width:100%;max-width:640px;height:auto;border-radius:14px 14px 0 0'></td></tr>")
    h.append(f"<tr><td style='background:#ffffff;padding:26px 28px 8px;border-radius:{'0 0 0 0' if sc.get('gif') else '14px 14px 0 0'}'>"
             f"<div style='font:700 12px/1 {MONO};letter-spacing:3px;color:{acc}'>{e(sk.upper())} · BRIEFING #{bid}</div>"
             f"<div style='font:800 28px/1.2 {SANS};margin:10px 0 6px;color:#212529'>{e(brief['headline'])}</div>"
             f"<div style='font:500 14px/1.4 {SANS};color:#868e96'>{e(' · '.join(x for x in (sc.get('words'), today_s) if x))}</div>"
             + (f"<p style='font:700 16px/1.6 {SANS};margin:16px 0 0'>{e(greet)},</p>" if greet else "")
             + f"<p style='font:400 16px/1.6 {SANS};margin:6px 0 0'>{e(brief['briefing'])}</p></td></tr>")
    h.append(row(f"<div style='background:{soft};border-radius:12px;padding:16px 18px'>"
                 f"<div style='font:800 13px/1 {SANS};letter-spacing:1.5px;color:{ink};margin-bottom:10px'>THIS WEEK'S MISSION</div>"
                 + "".join(f"<table role='presentation' cellpadding='0' cellspacing='0' style='margin:8px 0'><tr>"
                           f"<td valign='top' style='width:30px'><div style='width:22px;height:22px;border-radius:11px;background:{acc};"
                           f"color:#fff;font:700 13px/22px {SANS};text-align:center'>{i}</div></td>"
                           f"<td style='font:500 15px/1.5 {SANS};color:#212529'>{e(m)}</td></tr></table>"
                           for i, m in enumerate(brief["mission"], 1)) + "</div>", "16px 28px"))
    tiles = ((len(new), "new quests", acc), (soon, "due in 14 days", "#e8590c" if soon else "#868e96"), (applied_total, "applied so far", "#2b8a3e"))
    h.append(row("<table role='presentation' width='100%' cellpadding='0' cellspacing='0'><tr>"
                 + "".join(f"<td width='33%' style='padding:4px'><div style='border:2px solid {c};border-radius:12px;padding:12px;text-align:center'>"
                           f"<div style='font:800 28px/1 {SANS};color:{c}'>{v}</div><div style='font:600 12px/1.6 {SANS};color:#495057'>{k}</div></div></td>"
                           for v, k, c in tiles) + "</tr></table>", "4px 28px 10px"))
    h.append(row(f"<div style='border:2px dashed {acc};border-radius:12px;padding:12px 16px;font:500 14px/1.7 {SANS}'>"
                 f"<b style='color:{ink}'>Applied? Just reply to this email:</b><br>"
                 f"<b style='font-family:{MONO};color:{acc}'>DONE</b> &nbsp;applied to all of them<br>"
                 f"<b style='font-family:{MONO};color:{acc}'>DONE except 2, 5</b> &nbsp;applied to all but #2 and #5<br>"
                 f"<b style='font-family:{MONO};color:{acc}'>SKIP 3</b> &nbsp;#3 is not worthy, never show it again</div>", "6px 28px 14px"))
    for i, p in enumerate(new, 1):
        due_txt, due_fg, due_bg = _due(p)
        fit = FIT.get(p.get("fit"), FIT["good"])
        notes = "".join(f"<li style='margin:4px 0'>{e(str(k))}</li>" for k in p.get("keep_in_mind", []))
        h.append(row(
            f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='border:1px solid #e9ecef;"
            f"border-radius:14px;border-top:5px solid {due_fg}'><tr><td style='padding:18px 20px'>"
            f"<div style='font:800 13px/1 {MONO};color:{acc}'>#{i}</div>"
            f"<div style='font:800 20px/1.25 {SANS};margin:6px 0 2px'>{e(p['company'])}</div>"
            f"<div style='font:500 15px/1.4 {SANS};color:#495057;margin-bottom:12px'>{e(p['program'])}</div>"
            f"<div>{chip(due_txt, due_fg, due_bg)}{chip(fit[0] + ' · ' + fit[1], fit[2], fit[3])}"
            f"{chip(str(p.get('location', ''))[:70], '#495057', '#f1f3f5') if p.get('location') else ''}</div>"
            f"<p style='font:400 15px/1.6 {SANS};margin:10px 0 0'><b>Why you'd crush it.</b> {e(p.get('why', ''))}</p>"
            f"<p style='font:400 15px/1.6 {SANS};margin:8px 0 0'><b>Your next move.</b> {e(p.get('next_step', ''))}</p>"
            + (f"<div style='background:#f8f9fa;border-radius:10px;padding:10px 14px;margin-top:12px'>"
               f"<div style='font:800 12px/1 {SANS};letter-spacing:1px;color:#868e96'>FINE PRINT WORTH KNOWING</div>"
               f"<ul style='font:400 14px/1.5 {SANS};margin:8px 0 0;padding-left:18px'>{notes}</ul></div>" if notes else "")
            + f"<div style='margin-top:16px'><a href='{e(p['url'])}' style='display:inline-block;background:{acc};color:#ffffff;"
              f"font:700 15px/1 {SANS};padding:12px 20px;border-radius:10px;text-decoration:none'>Open the application</a></div>"
              f"</td></tr></table>"))
    if waiting:
        rows = "".join(f"<tr><td style='padding:6px 0;font:500 14px/1.4 {SANS}'><b>{e(p['company'])}</b> — {e(p['program'])}<br>"
                       f"{chip(*_due(p))}<a href='{e(p['url'])}' style='color:{acc};font-weight:700'>open</a>"
                       f" <span style='color:#adb5bd'>· email #{p.get('batch')}</span></td></tr>" for p in sorted(waiting, key=sort_key))
        h.append(row(f"<div style='font:800 13px/1 {SANS};letter-spacing:1.5px;color:#868e96;margin-bottom:6px'>"
                     f"STILL OPEN FROM EARLIER BRIEFINGS</div><table role='presentation' cellpadding='0' cellspacing='0'>{rows}</table>", "14px 28px"))
    try:
        credits = f"Pages read and checked by {describe('fast')} · ranked and written by {describe('smart')}"
    except (Exception, SystemExit):
        credits = ""
    h.append(f"<tr><td style='background:#ffffff;padding:18px 28px 26px;border-radius:0 0 14px 14px'>"
             f"<div style='background:{soft};border-radius:12px;padding:14px 16px;font:500 15px/1.5 {SANS}'>"
             f"<i style='color:{ink}'>{e(brief['weather_line'])}</i><br><br>{e(brief['signoff'])}<br>"
             f"<b style='font-family:{MONO};letter-spacing:2px;color:{acc}'>— {e(sk.upper())}</b></div>"
             f"<div style='font:500 11px/1.5 {SANS};color:#adb5bd;margin-top:14px;text-align:center'>{e(credits)}"
             f"{' · ' if credits else ''}weather by Open-Meteo · made with internship-sidekick</div></td></tr></table></div>")
    return "\n".join(x for x in t if x is not None), "".join(h)


def confirmation(applied, skipped, total):
    lines = ["Logged. " + random.choice(CHEERS), ""]
    lines += (["Applied:"] + [f"  {p['company']} — {p['program']}" for p in applied]) if applied else ["No new applications recorded."]
    if skipped:
        lines += ["", "Banished, never to be seen again:"] + [f"  {p['company']} — {p['program']}" for p in skipped]
    lines += ["", f"Running total: {total}."]
    hit = [m for m in sorted(MILESTONES) if total - len(applied) < m <= total]
    if hit:
        lines += ["", MILESTONES[hit[-1]]]
    return "\n".join(lines + ["", f"— {sidekick_name()}"])
