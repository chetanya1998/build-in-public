"""Consent and storage for what Bip keeps from the sites the user allowed.

Layout under ~/.buildinpublic/ideas/:
  consent.json                    per-page and per-site answers, pause state
  chats/<site>/<page id>.json     one kept chat, board or page, redacted
  boards/<site>/<page id>/*.png   board snapshots the user asked for
  notes.jsonl                     thoughts recorded from the dashboard
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from ..core import app_home, load_config, read_json, redact, save_config, write_json

# Chat sites: the extension's manifest runs on the first three without asking the browser.
BUILT_IN = {
    "claude.ai": {"name": "Claude", "kind": "chat"},
    "chatgpt.com": {"name": "ChatGPT", "kind": "chat"},
    "chat.openai.com": {"name": "ChatGPT", "kind": "chat"},
}
# One-click suggestions in the dashboard. Each still needs the user's OK in the browser.
PRESETS = {
    "gemini.google.com": {"name": "Gemini", "kind": "chat"},
    "www.perplexity.ai": {"name": "Perplexity", "kind": "chat"},
    "chat.mistral.ai": {"name": "Le Chat", "kind": "chat"},
    "excalidraw.com": {"name": "Excalidraw", "kind": "board"},
    "www.tldraw.com": {"name": "tldraw", "kind": "board"},
    "miro.com": {"name": "Miro", "kind": "board"},
    "www.figma.com": {"name": "Figma / FigJam", "kind": "board"},
    "whimsical.com": {"name": "Whimsical", "kind": "board"},
    "app.diagrams.net": {"name": "draw.io", "kind": "board"},
    "lucid.app": {"name": "Lucid", "kind": "board"},
    "www.notion.so": {"name": "Notion", "kind": "page"},
}
KINDS = ("chat", "board", "page")
# Never, even if asked: sign-in, mail, money and password managers.
_BLOCKED = re.compile(
    r"(^|\.)(accounts|login|signin|auth|id|sso|secure|mail|webmail|outlook|inbox)\.|"
    r"bank|paypal|stripe\.com$|wise\.com$|venmo|coinbase|binance|kraken|robinhood|revolut|monzo|"
    r"(^|\.)(chase|wellsfargo|citi|citibank|hsbc|barclays|santander|schwab|fidelity|vanguard|etrade|"
    r"ameriprise|americanexpress|discover|capitalone|usbank|hdfcbank|icicibank|onlinesbi|axisbank|"
    r"kotak|zerodha|groww|paytm|phonepe)\.|"
    r"1password|lastpass|bitwarden|dashlane|keeper|"
    r"(^|\.)gov(\.[a-z]{2})?$|(^|\.)mail\.google\.com$|(^|\.)console\.(aws|cloud)")
_HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
# Pages Bip steps away from on any allowed site.
SENSITIVE_PATH = re.compile(r"/(log-?in|sign-?in|sign-?up|auth|oauth|sso|password|reset|verify|"
                            r"checkout|billing|payment|settings/(security|account|billing))(/|$|\?)", re.I)

MAX_MESSAGES = 400
MAX_CHARS = 40_000          # per message
MAX_SNAP_BYTES = 8 * 1024 * 1024
_PAGE_ID = re.compile(r"^[A-Za-z0-9_\-]{6,80}$")

YES, NO = "yes", "no"
SITE_ALWAYS, SITE_NEVER = "always", "never"


def ideas_home() -> Path:
    p = app_home() / "ideas"
    p.mkdir(parents=True, exist_ok=True)
    return p


def settings() -> dict:
    d = {"enabled": False, "sites": ["claude.ai", "chatgpt.com"], "custom_sites": {}, "keep_raw_days": 7}
    d.update(load_config().get("ideas") or {})
    return d

# ---------------------------------------------------------------- sites

def valid_host(host: str) -> bool:
    return bool(host) and bool(_HOST.match(host))


def blocked(host: str) -> bool:
    return bool(_BLOCKED.search(host or ""))


def site_info(site: str) -> dict | None:
    if site in BUILT_IN:
        return BUILT_IN[site]
    if site in PRESETS:
        return PRESETS[site]
    return (settings().get("custom_sites") or {}).get(site)


def site_allowed(site: str) -> bool:
    """Known (built in, preset or added by the user), switched on, and never a blocked host."""
    if not valid_host(site) or blocked(site) or not site_info(site):
        return False
    on = set(settings().get("sites") or [])
    if site == "chat.openai.com":
        return "chatgpt.com" in on
    return site in on


def sites() -> list[dict]:
    """Everything the dashboard lists: built-in, presets and the user's own, with on/off."""
    s = settings()
    on = set(s.get("sites") or [])
    rows = {}
    for host, info in list(BUILT_IN.items()) + list(PRESETS.items()) + list((s.get("custom_sites") or {}).items()):
        if host == "chat.openai.com":
            continue
        rows[host] = {"host": host, "name": info["name"], "kind": info["kind"], "on": host in on,
                      "built_in": host in BUILT_IN, "custom": host not in BUILT_IN and host not in PRESETS}
    return list(rows.values())


def normalize_host(raw: str) -> str:
    raw = (raw or "").strip().lower()
    m = re.match(r"^(?:https?://)?([^/?#:]+)", raw)
    return m.group(1).rstrip(".") if m else ""


def set_site(raw: str, on: bool, kind: str | None = None, name: str | None = None) -> dict:
    """Switch a site on or off. Unknown hosts are added as the user's own (kind board/page/chat)."""
    host = normalize_host(raw)
    if not valid_host(host):
        raise ValueError(f"{raw!r} isn't a website address")
    if blocked(host):
        raise ValueError(f"Bip never works on {host}: sign-in, email, banking and password sites are off limits")
    cfg = load_config()
    ideas = cfg.setdefault("ideas", {})
    on_list = set(ideas.get("sites") or settings()["sites"])
    custom = dict(ideas.get("custom_sites") or {})
    if host not in BUILT_IN and host not in PRESETS:
        if on:
            k = kind if kind in KINDS else "page"
            custom[host] = {"name": (name or host)[:60], "kind": k}
        elif host not in custom:
            raise ValueError(f"{host} isn't in your list")
    elif kind in KINDS and host in custom:
        custom[host]["kind"] = kind
    (on_list.add if on else on_list.discard)(host)
    if not on:
        custom.pop(host, None)
    ideas["sites"] = sorted(on_list)
    ideas["custom_sites"] = custom
    save_config(cfg)
    return {"host": host, "on": on, **(site_info(host) or {})}


def valid_page_id(page_id: str) -> bool:
    return bool(page_id and _PAGE_ID.match(page_id))


valid_chat_id = valid_page_id  # older name


def sensitive_url(url: str) -> bool:
    m = re.match(r"^https?://[^/?#]+([^?#]*)", str(url or ""))
    return bool(m and SENSITIVE_PATH.search(m.group(1) or "/"))

# ---------------------------------------------------------------- consent

def _consent_path() -> Path:
    return ideas_home() / "consent.json"


def consent() -> dict:
    c = read_json(_consent_path(), {})
    c.setdefault("chats", {})
    c.setdefault("sites", {})
    c.setdefault("paused", False)
    return c


def _key(site: str, page_id: str) -> str:
    return f"{site}:{page_id}"


def decide(site: str, page_id: str, temporary: bool = False, url: str = "") -> str:
    """What to do with this page: 'capture', 'ask' or 'skip'."""
    if not settings().get("enabled") or not site_allowed(site) or not valid_page_id(page_id):
        return "skip"
    if temporary or sensitive_url(url):
        return "skip"
    c = consent()
    if c["paused"]:
        return "skip"
    answer = c["chats"].get(_key(site, page_id))
    if answer == YES:
        return "capture"
    if answer == NO:
        return "skip"
    site_answer = c["sites"].get(site)
    if site_answer == SITE_ALWAYS:
        return "capture"
    if site_answer == SITE_NEVER:
        return "skip"
    return "ask"


def answer(site: str, page_id: str, choice: str) -> str:
    """Record the user's answer. choice: yes | no | always | never."""
    if not site_allowed(site) or not valid_page_id(page_id):
        raise ValueError("not an allowed page")
    c = consent()
    if choice in (YES, NO):
        c["chats"][_key(site, page_id)] = choice
    elif choice in (SITE_ALWAYS, SITE_NEVER):
        c["sites"][site] = choice
        c["chats"].pop(_key(site, page_id), None)
    else:
        raise ValueError(f"unknown choice: {choice}")
    write_json(_consent_path(), c)
    if decide(site, page_id) == "skip":
        forget(site, page_id)
    return decide(site, page_id)


def set_paused(paused: bool) -> None:
    c = consent()
    c["paused"] = bool(paused)
    write_json(_consent_path(), c)


def reset_site(site: str) -> None:
    c = consent()
    c["sites"].pop(site, None)
    write_json(_consent_path(), c)

# ---------------------------------------------------------------- pages

def chat_path(site: str, page_id: str) -> Path:
    return ideas_home() / "chats" / site / f"{page_id}.json"


def _clean_messages(messages, kind: str) -> list[dict]:
    # Chats without their own reader (a chat site the user added) come in as one block of page text.
    roles = ("user", "assistant", "page") if kind == "chat" else ("page",)
    out = []
    for m in (messages or [])[:MAX_MESSAGES]:
        if not isinstance(m, dict) or m.get("role") not in roles:
            continue
        text = str(m.get("text") or "")[:MAX_CHARS].strip()
        if text:
            out.append({"role": m["role"], "text": redact(text)})
    return out


def _record(site: str, page_id: str, title: str, url: str) -> tuple[Path, dict, str]:
    p = chat_path(site, page_id)
    old = read_json(p, {})
    now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    info = site_info(site) or {"name": site, "kind": "page"}
    rec = {**old, "site": site, "app": info["name"], "kind": info["kind"], "id": page_id,
           "title": redact(str(title or "").strip())[:200] or old.get("title") or f"Untitled {info['kind']}",
           "url": _safe_url(site, url, page_id) if url else old.get("url", f"https://{site}/"),
           "first_seen": old.get("first_seen", now), "updated": now}
    rec.setdefault("messages", [])
    rec.setdefault("images", [])
    rec.setdefault("distilled", False)
    return p, rec, old.get("digest", "")


def save_chat(site: str, page_id: str, title: str, url: str, messages, temporary: bool = False) -> dict:
    """Store a snapshot of a page the user agreed to. Returns {'saved': bool, ...}."""
    if decide(site, page_id, temporary, url) != "capture":
        return {"saved": False, "reason": "not allowed"}
    kind = (site_info(site) or {}).get("kind", "page")
    msgs = _clean_messages(messages, kind)
    if not msgs:
        return {"saved": False, "reason": "empty"}
    digest = hashlib.sha256(repr(msgs).encode("utf-8")).hexdigest()[:16]
    p, rec, old_digest = _record(site, page_id, title, url)
    if old_digest == digest:
        return {"saved": False, "reason": "unchanged", "messages": len(msgs)}
    rec.update(messages=msgs, digest=digest, distilled=False)
    write_json(p, rec)
    return {"saved": True, "messages": len(msgs)}


def save_snapshot(site: str, page_id: str, title: str, url: str, png_data_url: str) -> dict:
    """A picture of a board, taken because the user pressed Snap. Counts as their yes for that page."""
    if not site_allowed(site) or not valid_page_id(page_id) or sensitive_url(url):
        return {"saved": False, "reason": "not allowed"}
    if not settings().get("enabled") or consent()["paused"]:
        return {"saved": False, "reason": "off"}
    m = re.match(r"^data:image/png;base64,([A-Za-z0-9+/=]+)$", str(png_data_url or ""))
    if not m or len(m.group(1)) > MAX_SNAP_BYTES * 4 // 3 + 4:
        return {"saved": False, "reason": "not a png"}
    data = base64.b64decode(m.group(1))
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return {"saved": False, "reason": "not a png"}
    c = consent()
    c["chats"][_key(site, page_id)] = YES
    write_json(_consent_path(), c)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    img = ideas_home() / "boards" / site / page_id / f"{stamp}.png"
    img.parent.mkdir(parents=True, exist_ok=True)
    img.write_bytes(data)
    p, rec, _ = _record(site, page_id, title, url)
    rec["images"] = (rec.get("images") or []) + [str(img.relative_to(ideas_home())).replace("\\", "/")]
    rec["distilled"] = False
    write_json(p, rec)
    return {"saved": True, "image": rec["images"][-1]}


def _safe_url(site: str, url: str, page_id: str) -> str:
    """Keep only the page's own address on the allowed host: no query, no fragment
    (Excalidraw keeps a room's encryption key in the fragment)."""
    m = re.match(r"^https://([^/?#]+)(/[^?#]*)?", str(url or ""))
    if m and m.group(1) == site:
        return f"https://{site}{m.group(2) or '/'}"
    return f"https://{site}/"


def forget(site: str, page_id: str) -> bool:
    gone = False
    p = chat_path(site, page_id)
    if p.exists():
        p.unlink()
        gone = True
    boards = ideas_home() / "boards" / site / page_id
    if boards.is_dir():
        for f in boards.glob("*.png"):
            f.unlink()
        boards.rmdir()
        gone = True
    return gone


def chats(since: dt.date | None = None) -> list[dict]:
    out = []
    root = ideas_home() / "chats"
    if not root.exists():
        return out
    for f in root.glob("*/*.json"):
        rec = read_json(f, None)
        if not rec:
            continue
        rec.setdefault("kind", "chat")
        rec.setdefault("images", [])
        if since and rec.get("updated", "")[:10] < since.isoformat():
            continue
        out.append(rec)
    return sorted(out, key=lambda r: r.get("updated", ""), reverse=True)


def find_chat(part: str) -> dict | None:
    for rec in chats():
        if part in (rec["id"], "latest") or rec["id"].startswith(part):
            return rec
    return None


def prune(now: dt.datetime | None = None) -> int:
    """Delete raw pages that have already been distilled and are older than keep_raw_days.
    Pages not yet distilled are kept, so nothing is lost before it's used."""
    days = int(settings().get("keep_raw_days") or 0)
    if days <= 0:
        return 0
    now = now or dt.datetime.now().astimezone()
    cutoff = (now - dt.timedelta(days=days)).isoformat()
    n = 0
    for rec in chats():
        if rec.get("distilled") and rec.get("updated", "") < cutoff:
            n += forget(rec["site"], rec["id"])
    return n

# ---------------------------------------------------------------- notes

def add_note(text: str, source: str = "dashboard") -> dict:
    text = redact(str(text or "").strip())[:MAX_CHARS]
    if not text:
        raise ValueError("empty note")
    note = {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "source": source, "text": text}
    with (ideas_home() / "notes.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(note, ensure_ascii=False) + "\n")
    return note


def notes(limit: int = 50) -> list[dict]:
    p = ideas_home() / "notes.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return list(reversed(out))[:limit]


def stats() -> dict:
    today = dt.date.today().isoformat()
    all_ = chats()
    return {
        "chats": len(all_),
        "today": sum(1 for r in all_ if r.get("updated", "")[:10] == today),
        "notes_today": sum(1 for n in notes(500) if n["at"][:10] == today),
    }


def last_activity() -> dt.datetime | None:
    """When Bip last kept anything: a page, a snapshot or a note."""
    stamps = [r.get("updated", "") for r in chats()[:1]] + [n["at"] for n in notes(1)]
    stamps = [s for s in stamps if s]
    return dt.datetime.fromisoformat(max(stamps)) if stamps else None
