"""Your list of postings and what you did with them: new -> emailed -> applied / skipped / expired."""
import datetime as dt
import re

from .core import REPORTS, load, norm_url, parse_deadline, save, today

ORDER = {"strong": 0, "good": 1, "stretch": 2}


def load_apps():
    return load("applications.json", {"postings": {}, "batches": {}})


def track_posting(p):
    """Add a posting found by the scout. Returns True if it was new."""
    apps = load_apps()
    key = norm_url(p["url"])
    if key in apps["postings"]:
        return False
    apps["postings"][key] = {**p, "status": "new", "found": str(today())}
    save("applications.json", apps)
    return True


def sort_key(p):
    return (parse_deadline(p.get("deadline")) or dt.date(2100, 1, 1), ORDER.get(p.get("fit"), 3))


def deadline_str(p):
    d = parse_deadline(p.get("deadline"))
    return f"{d:%a %b} {d.day}, {d.year}" if d else (p.get("deadline") or "rolling / not stated")


def days_left(p):
    d = parse_deadline(p.get("deadline"))
    return (d - today()).days if d else None


def expire_old(apps):
    for p in apps["postings"].values():
        d = parse_deadline(p.get("deadline"))
        if p["status"] in ("new", "emailed") and d and d < today():
            p["status"] = "expired"


def parse_reply(body):
    """Only your new text counts (the quoted email below it is ignored).
    DONE -> applied to all; DONE except 2, 5 -> all but those; SKIP 3 -> not interested."""
    lines = []
    for line in body.splitlines():
        if line.startswith(">") or re.match(r"\s*On .+wrote:\s*$", line) or line.strip().startswith(("From:", "-----Original")):
            break
        lines.append(line)
    text = " ".join(lines).strip()
    nums = lambda s: {int(n) for n in re.findall(r"\d+", s)}
    out = {"done": False, "except": set(), "skip": set()}
    m = re.search(r"\bdone\b(.*?)(?:\bskip\b|$)", text, re.I)
    if m:
        out["done"] = True
        e = re.search(r"\b(except|but not|not)\b(.*)", m.group(1), re.I)
        if e:
            out["except"] = nums(e.group(2))
    k = re.search(r"\bskip\b(.*)", text, re.I)
    if k:
        out["skip"] = nums(k.group(1))
    return out


def apply_reply(apps, batch_id, reply):
    """Mark postings of one emailed batch as applied/skipped. Returns (applied, skipped)."""
    b = apps["batches"][batch_id]
    applied, skipped = [], []
    for i, key in enumerate(b["urls"], 1):
        p = apps["postings"].get(key)
        if not p or p["status"] in ("applied", "skipped"):
            continue
        if i in reply["skip"]:
            p["status"], p["skipped_on"] = "skipped", str(today())
            skipped.append(p)
        elif reply["done"] and i not in reply["except"]:
            p["status"], p["applied_on"] = "applied", str(today())
            applied.append(p)
    b["answered"] = str(today())
    return applied, skipped


def write_tracker(apps):
    ps = list(apps["postings"].values())
    applied = sorted([p for p in ps if p["status"] == "applied"], key=lambda p: p.get("applied_on", ""), reverse=True)
    pending = sorted([p for p in ps if p["status"] in ("new", "emailed")], key=sort_key)
    lines = ["# My applications", "", f"Updated {dt.datetime.now():%Y-%m-%d %H:%M}. **Applied: {len(applied)}** · waiting: "
             f"{len(pending)} · skipped: {sum(p['status'] == 'skipped' for p in ps)} · expired: {sum(p['status'] == 'expired' for p in ps)}",
             "", "## Applied", "", "| Applied on | Company | Program | Deadline | Link |", "|---|---|---|---|---|"]
    lines += [f"| {p.get('applied_on', '')} | {p['company']} | {p['program']} | {deadline_str(p)} | [link]({p['url']}) |" for p in applied]
    lines += ["", "## Not applied yet", "", "| Deadline | Company | Program | Emailed | Link |", "|---|---|---|---|---|"]
    lines += [f"| {deadline_str(p)} | {p['company']} | {p['program']} | {('#' + p['batch']) if p.get('batch') else 'not yet'} | [link]({p['url']}) |"
              for p in pending]
    (REPORTS / "applications.md").write_text("\n".join(lines) + "\n")
    cols = ("status", "applied_on", "company", "program", "deadline", "location", "url", "found")
    with open(REPORTS / "applications.csv", "w") as f:
        f.write(",".join(cols) + "\n")
        for p in ps:
            f.write(",".join('"' + str(p.get(k, "")).replace('"', "'") + '"' for k in cols) + "\n")
