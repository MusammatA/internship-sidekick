"""Web search through the free `ddgs` package (no API key: it asks DuckDuckGo, Bing, Google, Yahoo... in turn)
and page reading."""
import html
import re
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
SKIP_DOMAINS = ("youtube.com", "reddit.com", "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com",
                "pinterest.", "quora.com", "medium.com")


def search(query, max_results=10):
    try:
        from ddgs import DDGS
    except ImportError:
        raise SystemExit("Missing package: pip install -r requirements.txt")
    rows = []
    for backend in ("auto", "bing", "google", "yahoo", "duckduckgo"):
        try:
            rows = DDGS().text(query, max_results=max_results, backend=backend) or []
        except Exception:
            rows = []
        if rows:
            break
    out = []
    for r in rows:
        url = r.get("href") or r.get("url") or ""
        if url.startswith("http") and not any(d in url for d in SKIP_DOMAINS):
            out.append({"title": r.get("title", ""), "url": url, "snippet": r.get("body", "")})
    return out


def read_page(url, max_chars=7000):
    """Returns (status, text). status is the HTTP code, or 0 when the page could not be reached."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read(1_500_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""
    title = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    raw = re.sub(r"<(script|style|noscript|svg|nav|footer)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", raw, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    if title:
        text = "PAGE TITLE: " + html.unescape(title.group(1).strip()) + "\n" + text
    return status, text[:max_chars]
