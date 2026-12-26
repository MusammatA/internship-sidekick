"""The job search: find, read and verify postings that fit the profile, then rank them.

  1. AI ("fast") writes search queries from your profile, rotating through your focus areas.
  2. DuckDuckGo search; links already seen in earlier runs are skipped.
  3. Every candidate page is opened right now (so dead links and closed postings are caught) and the AI
     reads it against your profile: open? eligible for your year? right season? real fit?
  4. AI ("smart") ranks the survivors and writes why each one fits you and what to do next.

Optional: search_mode = "agent" hands steps 1-2 to a command-line AI that can browse by itself
(claude -p, codex exec, gemini -p ...). Steps 3-4 still run, so every link is still opened and checked.
"""
import json
import random

from . import web
from .ai import AIError, ask, describe, finish_run, start_run
from .core import config, load, log, norm_url, profile_for_ai, save, today
from .tracker import track_posting


def _p():
    return json.dumps(profile_for_ai(), indent=1, ensure_ascii=False)


def _focus(run):
    areas = profile_for_ai().get("focus_areas") or ["internships and programs that fit my profile"]
    if "focus" not in run:
        rot = load("rotation.json", {"i": 0})
        run["focus"] = areas[rot["i"] % len(areas)]
        save("rotation.json", {"i": rot["i"] + 1})
    return run["focus"]


def write_queries(run, n):
    focus = _focus(run)
    prompt = f"""You help a student find internships and programs to apply to. Today is {today():%B %d, %Y}.
Student profile (JSON): {_p()}
This run focuses on: {focus}
Write {n} different web search queries that will surface CURRENTLY OPEN application pages (company career pages,
Greenhouse/Lever/Ashby/Workday postings, official program pages) that fit this student. Mix big companies, smaller
companies and research/fellowship programs. Plain keywords, include the target season/year, no quotes, no site: operators.
Return JSON: {{"queries": ["...", "..."]}}"""
    out = ask(prompt, "fast", run=run)
    qs = [q for q in (out or {}).get("queries", []) if isinstance(q, str) and 3 < len(q) < 160][:n]
    if not qs:
        season = profile_for_ai().get("target_season", "summer internship")
        qs = [f"{season} {focus} internship apply", f"{season} undergraduate {focus} program application"]
    return qs


def agent_search(run, n):
    """search_mode = "agent": a browsing AI finds the candidate links itself."""
    focus = _focus(run)
    prompt = f"""Search the web for internships or programs this student should apply to. Today is {today():%B %d, %Y}.
Student profile (JSON): {_p()}
Focus for this search: {focus}
Find up to {n} postings that are open right now and that this student is eligible for. Give the direct application
or posting page, not a job board search page. Return JSON:
{{"candidates": [{{"title": "...", "url": "https://...", "snippet": "one line on what it is"}}]}}"""
    out = ask(prompt, "smart", run=run)
    return [c for c in (out or {}).get("candidates", []) if isinstance(c, dict) and str(c.get("url", "")).startswith("http")]


CHECK_PROMPT = """You check one web page for a student looking for internships/programs. Today is {date}.
Student profile (JSON): {profile}
Page URL: {url}
Page text (may be cut off):
<<<
{text}
>>>
Decide if this page is a SPECIFIC internship or program that is OPEN NOW (or opening soon with a known date), that
this student is eligible for (year in school, graduation year, work authorization, location), for the season they want.
Reject: job board search/listing pages, articles and blog posts, closed or past-deadline postings, full-time roles
requiring a degree, roles for PhD/MBA only, wrong year, anything the profile says to avoid.
Return JSON:
{{"match": true/false, "reason": "short reason",
  "posting": {{"company": "...", "program": "exact title", "url": "{url}", "deadline": "YYYY-MM-DD or 'rolling' or 'not stated'",
    "location": "...", "fit": "strong|good|stretch", "why": "one sentence: why this student specifically",
    "next_step": "one concrete action with a date", "keep_in_mind": ["eligibility rules, required materials, pay, dates"]}}}}
Only fill posting when match is true. Never invent a deadline: use 'not stated' if the page does not say."""


def check_page(run, cand):
    status, text = web.read_page(cand["url"])
    if status >= 400 or status == 0 or len(text) < 200:
        return None, f"page did not load ({status})"
    out = ask(CHECK_PROMPT.format(date=f"{today():%B %d, %Y}", profile=_p(), url=cand["url"], text=text), "fast", run=run)
    if not out or not out.get("match") or not isinstance(out.get("posting"), dict):
        return None, (out or {}).get("reason", "no answer")
    post = out["posting"]
    post["url"] = cand["url"]
    if not post.get("company") or not post.get("program"):
        return None, "missing company/program"
    return post, "ok"


def rank(run, posts, keep):
    if not posts:
        return []
    slim = [{"n": i, **{k: p.get(k) for k in ("company", "program", "deadline", "location", "fit", "why", "next_step", "keep_in_mind")}}
            for i, p in enumerate(posts)]
    prompt = f"""You are a sharp career advisor. Today is {today():%B %d, %Y}.
Student profile (JSON): {_p()}
These postings were each opened today and checked as open and eligible:
{json.dumps(slim, ensure_ascii=False)}
Pick the best {keep} for THIS student (fit, chance of getting in, deadline urgency, variety). Drop duplicates (the same
program found twice). For each pick, tighten "why" (specific to the student's skills/experience, one sentence),
"next_step" (one concrete action with a date), "fit" (strong/good/stretch) and "keep_in_mind" (max 3 short items).
Return JSON: {{"picks": [{{"n": 0, "fit": "...", "why": "...", "next_step": "...", "keep_in_mind": ["..."]}}]}}"""
    out = ask(prompt, "smart", run=run)
    picked = []
    for pick in (out or {}).get("picks", [])[:keep]:
        try:
            p = dict(posts[int(pick["n"])])
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        for k in ("fit", "why", "next_step", "keep_in_mind"):
            if pick.get(k):
                p[k] = pick[k]
        picked.append(p)
    return picked or posts[:keep]


def scout():
    s = config().get("search", {})
    run = start_run("scout")
    seen = set(load("seen.json", []))
    mode = s.get("search_mode", "builtin")
    log(f"scout: focus = {_focus(run)}; mode = {mode}; fast AI = {describe('fast')}; smart AI = {describe('smart')}")
    if "candidates" not in run:
        cands = []
        if mode == "agent":
            cands = agent_search(run, s.get("max_pages", 25))
        else:
            for q in write_queries(run, s.get("queries", 8)):
                rows = web.search(q, s.get("results_per_query", 8))
                log(f"  search: {q!r} -> {len(rows)} results")
                cands += rows
        uniq, keys = [], set()
        for c in cands:
            k = norm_url(c["url"])
            if k not in seen and k not in keys:
                keys.add(k)
                uniq.append(c)
        random.Random(run["started"]).shuffle(uniq)
        run["candidates"] = uniq[: s.get("max_pages", 25)]
        run["checked"] = {}
        save("run.json", run)
    accepted = []
    for c in run["candidates"]:
        k = norm_url(c["url"])
        if k in run["checked"]:
            r = run["checked"][k]
        else:
            try:
                post, why = check_page(run, c)
            except AIError as e:
                log(f"  check failed for {c['url']}: {e}")
                continue
            r = run["checked"][k] = {"post": post, "why": why}
            save("run.json", run)
            log(f"  {'KEEP' if post else 'skip'}  {c['url'][:90]}  ({why[:80]})")
        if r["post"]:
            accepted.append(r["post"])
    picks = rank(run, accepted, s.get("keep_per_run", 6))
    added = sum(track_posting(p) for p in picks)
    seen |= set(run["checked"])
    save("seen.json", sorted(seen))
    finish_run(run)
    log(f"scout done: {len(run['candidates'])} pages read, {len(accepted)} matched, {added} new added to your list")
    return added
