"""Paths, settings, small helpers shared by every module."""
import datetime as dt
import hashlib
import json
import re
import sys

try:
    import tomllib                      # Python 3.11+
except ModuleNotFoundError:            # Python 3.9 / 3.10
    import tomli as tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STATE = DATA / "state"
REPORTS = DATA / "reports"
for _d in (STATE, REPORTS):
    _d.mkdir(parents=True, exist_ok=True)


class SetupError(SystemExit):
    pass


def _load_toml(name):
    path = ROOT / name
    if not path.exists():
        raise SetupError(f"{name} is missing. Run:  python -m sidekick init   (then fill it in)")
    with open(path, "rb") as f:
        return tomllib.load(f)


_cache = {}


def config():
    if "config" not in _cache:
        _cache["config"] = _load_toml("config.toml")
    return _cache["config"]


def profile():
    if "profile" not in _cache:
        p = _load_toml("profile.toml")
        if "REPLACE" in json.dumps(p):
            raise SetupError("profile.toml still has REPLACE placeholders. Fill them in (or ask your AI to, see SETUP_WITH_AI.md).")
        _cache["profile"] = p
    return _cache["profile"]


def profile_for_ai():
    """The profile as the AI sees it. The name and email are left out unless share_name_with_ai = true."""
    p = dict(profile())
    if not p.get("share_name_with_ai"):
        p.pop("name", None)
    p.pop("share_name_with_ai", None)
    return p


def sidekick_name():
    try:
        return config().get("sidekick", {}).get("name", "Bjorn")
    except SetupError:
        return "Bjorn"


def first_name():
    """For the greeting only. Never sent to the AI."""
    try:
        return (profile().get("name") or "").strip().split(" ")[0]
    except SetupError:
        return ""


def log(msg):
    line = f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(DATA / "sidekick.log", "a") as f:
        f.write(line + "\n")


def load(name, default):
    p = STATE / name
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def save(name, obj):
    p = STATE / name
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=str))
    tmp.replace(p)


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def extract_json(text):
    """Pull the first JSON object/array out of a model reply (handles ```json fences and chatter)."""
    if text is None:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        while start != -1:
            depth, in_str, esc = 0, False, False
            for i in range(start, len(text)):
                c = text[i]
                if in_str:
                    esc = (c == "\\") and not esc
                    if c == '"' and not esc:
                        in_str = False
                    continue
                if c == '"':
                    in_str = True
                elif c == opener:
                    depth += 1
                elif c == closer:
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(text[start:i + 1])
                        except json.JSONDecodeError:
                            break
            start = text.find(opener, start + 1)
    return None


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_deadline(text):
    """'2027-02-01', 'January 11, 2027' -> date. Rolling/unknown -> None."""
    t = (text or "").lower()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            return dt.date(*map(int, m.groups()))
        except ValueError:
            return None
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", t)
    if m:
        try:
            return dt.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
        except ValueError:
            return None
    return None


def norm_url(u):
    u = re.sub(r"[?#].*$", "", (u or "").strip())
    return u.rstrip("/").lower().replace("http://", "https://")


def today():
    return dt.date.today()


def stderr(msg):
    print(msg, file=sys.stderr)
