"""Sending the briefing and reading your DONE / SKIP replies, over plain SMTP + IMAP.

The password is an *app password* (not your normal one). It is kept in your system keychain through `keyring`
(macOS Keychain, Windows Credential Manager, Linux Secret Service), or in the SIDEKICK_EMAIL_PASSWORD
environment variable if you prefer. It is never written to the repo.
"""
import datetime as dt
import email
import email.header
import getpass
import imaplib
import os
import re
import smtplib
from email.message import EmailMessage
from email.utils import make_msgid

from .core import config, log, sidekick_name

KEYRING_SERVICE = "internship-sidekick"
PRESETS = {
    "gmail": ("smtp.gmail.com", "imap.gmail.com"),
    "outlook": ("smtp-mail.outlook.com", "outlook.office365.com"),
    "icloud": ("smtp.mail.me.com", "imap.mail.me.com"),
    "yahoo": ("smtp.mail.yahoo.com", "imap.mail.yahoo.com"),
    "fastmail": ("smtp.fastmail.com", "imap.fastmail.com"),
}


def settings():
    e = dict(config().get("email", {}))
    if not e.get("send_from") or not e.get("send_to") or "REPLACE" in e["send_from"] + e["send_to"]:
        return None
    smtp, imap = PRESETS.get(e.get("preset", "gmail"), (None, None))
    e.setdefault("smtp_host", smtp)
    e.setdefault("imap_host", imap)
    e.setdefault("smtp_port", 587 if e.get("preset") == "outlook" else 465)
    e.setdefault("imap_port", 993)
    e["password"] = _password(e["send_from"])
    return e if e["password"] else None


def _password(account):
    if os.environ.get("SIDEKICK_EMAIL_PASSWORD"):
        return os.environ["SIDEKICK_EMAIL_PASSWORD"]
    try:
        import keyring
        return keyring.get_password(KEYRING_SERVICE, account) or ""
    except Exception:
        return ""


def _smtp(e):
    if int(e["smtp_port"]) == 465:
        s = smtplib.SMTP_SSL(e["smtp_host"], 465, timeout=60)
    else:
        s = smtplib.SMTP(e["smtp_host"], int(e["smtp_port"]), timeout=60)
        s.starttls()
    s.login(e["send_from"], e["password"])
    return s


def send(e, subject, text, html_body=None, reply_to_id=None, banner_gif=None):
    msg = EmailMessage()
    msg["From"] = f"{sidekick_name()} <{e['send_from']}>"
    msg["To"], msg["Subject"] = e["send_to"], subject
    msg["Message-ID"] = make_msgid(domain="internship-sidekick.local")
    if reply_to_id:
        msg["In-Reply-To"] = msg["References"] = reply_to_id
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
        if banner_gif:
            msg.get_payload()[1].add_related(banner_gif, "image", "gif", cid="<sidekick-banner>", filename="banner.gif")
    with _smtp(e) as s:
        s.send_message(msg)
    return msg["Message-ID"]


def _body_text(m):
    parts = m.walk() if m.is_multipart() else [m]
    html = None
    for part in parts:
        if part.get_filename():
            continue
        if part.get_content_type() == "text/plain":
            return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
        if part.get_content_type() == "text/html" and html is None:
            html = re.sub(r"<[^>]+>", " ", part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace"))
    return html or ""


def fetch_replies(e, batch_ids):
    """Unread emails from your address whose subject carries a batch id like #HX4Q. Yields (batch_id, body, message_id)."""
    out = []
    with imaplib.IMAP4_SSL(e["imap_host"], int(e["imap_port"]), timeout=60) as im:
        im.login(e["send_from"], e["password"])
        im.select("INBOX")
        since = (dt.date.today() - dt.timedelta(days=30)).strftime("%d-%b-%Y")
        typ, data = im.search(None, f'(UNSEEN FROM "{e["send_to"]}" SINCE {since})')
        for num in (data[0].split() if typ == "OK" else []):
            typ, raw = im.fetch(num, "(BODY.PEEK[])")
            m = email.message_from_bytes(raw[0][1])
            subj = str(email.header.make_header(email.header.decode_header(m.get("Subject", ""))))
            bid = re.search(r"#([A-Z0-9]{4})\b", subj)
            if bid and bid.group(1) in batch_ids:
                out.append((bid.group(1), _body_text(m), m.get("Message-ID"), num))
        for *_, num in out:
            im.store(num, "+FLAGS", "\\Seen")
    return [(b, body, mid) for b, body, mid, _ in out]


def save_password(send_from, send_to, preset, pw, smtp_host=None, imap_host=None):
    """Test the login on both servers, then keep the password in the system keychain. Raises SystemExit on failure."""
    e = {"send_from": send_from, "send_to": send_to, "preset": preset, "password": pw}
    smtp, imap = PRESETS.get(preset, (smtp_host, imap_host))
    e.update(smtp_host=smtp_host or smtp, imap_host=imap_host or imap, smtp_port=587 if preset == "outlook" else 465, imap_port=993)
    try:
        with _smtp(e):
            pass
        with imaplib.IMAP4_SSL(e["imap_host"], 993, timeout=60) as im:
            im.login(send_from, pw)
    except Exception as ex:
        raise SystemExit(f"Login failed: {ex}\nCheck the address, that 2-Step Verification is on, and that you used the app password.")
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, send_from, pw)
        return True
    except Exception as ex:
        print(f"Login works, but the system keychain is not available ({ex}).\n"
              "Set the environment variable SIDEKICK_EMAIL_PASSWORD to the app password wherever the scheduler runs.")
        return False


def clean_app_password(pw, preset):
    if preset == "gmail":
        pw = re.sub(r"[^A-Za-z]", "", pw).lower()
        if len(pw) != 16:
            raise SystemExit(f"That was {len(pw)} letters. A Gmail app password is exactly 16 letters (from the yellow box).")
    return pw.strip()


def setup_interactive():
    """Ask for the app password in the terminal (hidden), test it, store it."""
    e = dict(config().get("email", {}))
    if not e.get("send_from") or not e.get("send_to") or "REPLACE" in e["send_from"] + e["send_to"]:
        raise SystemExit("Fill in [email] send_from and send_to in config.toml first (or run: python -m sidekick setup).")
    print(f"Sending from: {e['send_from']}  ->  to: {e['send_to']}")
    print("Paste the APP PASSWORD (hidden while you type):")
    pw = clean_app_password(getpass.getpass("> "), e.get("preset", "gmail"))
    if save_password(e["send_from"], e["send_to"], e.get("preset", "gmail"), pw, e.get("smtp_host"), e.get("imap_host")):
        print("Works. Password saved in your system keychain.")
    log("email set up")
