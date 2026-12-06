"""Viral trends: record posts that took off, learn their patterns, and watch trending topics.

Three ways in, all chosen by you:
  - Save posts you see: the Bip extension's right-click "Save this post as a trend" on X,
    LinkedIn, Reddit, Threads or Bluesky (one click per post, never automatic scraping);
  - Paste a post into the dashboard's Trends tab, or `buildinpublic trend add`;
  - A daily look at public sources (Hacker News, Reddit, GitHub, dev.to, Product Hunt)
    for what's taking off in your topics.

How they shape posts:
  - Borrow the pattern: why a post worked (hook, length, structure, ending), as an
    outline for *your* story. A saved post's words are never put into your drafts.
  - Ride the topic: today's trending topics in your space, to tie your work to.

Stored in ~/.buildinpublic/trends/: items/<id>.json (saved posts) and topics/<date>.json.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import urllib.request
from pathlib import Path

from .core import app_home, load_config, read_json, redact, write_json

PLATFORMS = {"x": "X", "linkedin": "LinkedIn", "reddit": "Reddit", "threads": "Threads", "bluesky": "Bluesky", "other": "Other"}
HOSTS = {"x.com": "x", "twitter.com": "x", "mobile.twitter.com": "x", "www.linkedin.com": "linkedin", "linkedin.com": "linkedin",
         "www.reddit.com": "reddit", "reddit.com": "reddit", "old.reddit.com": "reddit", "www.threads.net": "threads",
         "threads.net": "threads", "www.threads.com": "threads", "bsky.app": "bluesky"}
METRICS = ("views", "likes", "reposts", "replies", "comments", "upvotes")
MAX_TEXT = 12000
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅❌‼⁉]")
_URL = re.compile(r"https?://\S+")


def home() -> Path:
    p = app_home() / "trends"
    p.mkdir(parents=True, exist_ok=True)
    return p


def platform_for(url: str = "", hint: str = "") -> str:
    if hint in PLATFORMS:
        return hint
    m = re.match(r"^https?://([^/?#]+)", url or "")
    return HOSTS.get(m.group(1).lower(), "other") if m else "other"


def parse_count(v) -> int:
    """'1.2K' / '3,400' / '2M' / 57 → int."""
    if isinstance(v, (int, float)):
        return max(0, int(v))
    s = str(v or "").strip().lower().replace(",", "")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([km]?)", s)
    if not m:
        return 0
    n = float(m.group(1)) * {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2)]
    return int(n)

# ---------------------------------------------------------------- pattern

HOOKS = [
    ("number", r"^\W*(\$?\d[\d,.]*\s?(%|k|x|m|ms|users|days|hours|weeks|months|years)?\b)", "Opens with a hard number"),
    ("question", r"\?\s*$", "Opens with a question"),
    ("contrarian", r"^\W*(unpopular opinion|hot take|stop |don'?t |nobody |everyone is wrong|most people|you don'?t need|the truth)",
     "Opens against the grain"),
    ("confession", r"^\W*(i (was|got|almost|failed|lost|quit|made a|messed|spent|wasted|broke)|we (lost|failed|almost|broke))",
     "Opens with a confession or a mistake"),
    ("announcement", r"^\W*(today|we just|i just|just (shipped|launched|hit)|introducing|after \d+)", "Opens with news"),
    ("howto", r"^\W*(how (i|we|to)|here'?s how|the (exact|simple) )", "Opens with a promise of how"),
    ("list", r"^\W*(\d+|three|five|seven|ten) (things|lessons|mistakes|ways|tools|tips|rules|reasons)", "Opens with a numbered list"),
    ("story", r"^\W*(\d+ (days|weeks|months|years) ago|last (week|month|year)|when i|in 20\d\d|yesterday)", "Opens a story in time"),
]


def analyze(text: str, platform: str = "x") -> dict:
    """Why it worked, in measurable parts. No words from the post are kept in the pattern."""
    text = (text or "").strip()
    lines = [l for l in text.splitlines()]
    nonblank = [l.strip() for l in lines if l.strip()]
    first = nonblank[0] if nonblank else ""
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    hook = next(((k, why) for k, rx, why in HOOKS if re.search(rx, first, re.I)), ("statement", "Opens with a plain, bold statement"))
    list_items = sum(1 for l in nonblank if re.match(r"^(\d+[.)]|[-•→✅❌▪︎*]|•)\s*", l))
    # the closing line, skipping a trailing line of only hashtags
    body_lines = [l for l in nonblank if not re.fullmatch(r"(#\w+\s*)+", l)]
    last = body_lines[-1] if body_lines else ""
    ending = ("question" if last.endswith("?") else
              "cta" if re.search(r"\b(follow|repost|share|comment|subscribe|dm me|link in|sign up|try it)\b", last, re.I) else
              "lesson" if re.search(r"\b(lesson|takeaway|learned|moral|remember)\b", last, re.I) else "statement")
    words = len(re.findall(r"\S+", text))
    short_lines = sum(1 for l in nonblank if len(l) <= 60)
    is_thread = bool(re.search(r"(^|\n)\s*(1/|🧵|thread)", text, re.I)) or (platform == "x" and len(paras) >= 4 and len(text) > 280)
    return {
        "hook": hook[0], "hook_why": hook[1], "first_line_chars": len(first),
        "chars": len(text), "words": words, "lines": len(nonblank), "paragraphs": len(paras),
        "one_line_paragraphs": sum(1 for p in paras if len([l for l in p.splitlines() if l.strip()]) == 1),
        "short_line_ratio": round(short_lines / max(1, len(nonblank)), 2), "list_items": list_items,
        "thread": is_thread, "emoji": len(_EMOJI.findall(text)), "hashtags": len(re.findall(r"(^|\s)#\w+", text)),
        "links": len(_URL.findall(text)), "ending": ending,
    }


def pattern_name(p: dict) -> str:
    shape = ("thread" if p["thread"] else "list" if p["list_items"] >= 3 else
             "one-liners" if p["short_line_ratio"] >= .7 and p["lines"] >= 4 else
             "short post" if p["chars"] <= 280 else "story")
    hook = {"howto": "How-to", "cta": "Call-to-action"}.get(p["hook"], p["hook"].capitalize())
    return f"{hook} hook · {shape} · ends with a {p['ending']}"


def outline(p: dict, platform: str = "x") -> str:
    """A fill-in-the-blanks outline with this pattern, for your own story. Never the source text."""
    open_ = {
        "number": "[One hard number from your work: time, users, money, speed]",
        "question": "[A question your reader is asking themselves right now?]",
        "contrarian": "[The thing everyone says that your experience proved wrong]",
        "confession": "[The mistake you made, said plainly]",
        "announcement": "[What you shipped or reached, today]",
        "howto": "[How you got a result, in one line]",
        "list": "[N] [lessons / mistakes / tools] from [what you built]:",
        "story": "[When it started: a day, a moment, a place]",
        "statement": "[Your boldest true sentence about what you built]",
    }[p["hook"]]
    body: list[str]
    if p["thread"]:
        body = ["", "[Post 2: the problem, with a detail only you'd know]", "", "[Post 3: what you tried that failed]",
                "", "[Post 4: what worked, with the number]", "", "[Post 5: the lesson for the reader]"]
    elif p["list_items"] >= 3:
        n = min(7, max(3, p["list_items"]))
        body = [""] + [f"{i}. [Point {i}: short, concrete]" for i in range(1, n + 1)]
    elif p["short_line_ratio"] >= .7:
        body = ["", "[Short line: the problem]", "[Short line: what you did]", "[Short line: what happened]", "",
                "[One line: the twist or the number]"]
    else:
        body = ["", "[The problem, with one specific detail]", "", "[What you built or changed]", "", "[The result or the lesson]"]
    end = {"question": "[A question that invites their story?]", "cta": "[One clear ask: follow along, try it, or reply]",
           "lesson": "[The lesson in one sentence]", "statement": "[A closing line that sticks]"}[p["ending"]]
    tags = " ".join(f"#[tag{i}]" for i in range(1, min(p["hashtags"], 5) + 1)) if p["hashtags"] else ""
    return "\n".join([open_] + body + ["", end] + ([tags] if tags else []))

# ---------------------------------------------------------------- saved posts

def _items() -> Path:
    p = home() / "items"
    p.mkdir(parents=True, exist_ok=True)
    return p


def engagement(m: dict) -> int:
    m = m or {}
    return int(m.get("likes", 0) + 2 * m.get("reposts", 0) + 2 * m.get("replies", 0) + m.get("comments", 0) * 2
               + m.get("upvotes", 0) + m.get("views", 0) // 100)


def add(text: str, platform: str = "", url: str = "", metrics: dict | None = None, source: str = "pasted",
        note: str = "", media: bool = False) -> dict:
    """Record a post as a trend. Returns the record (an existing one if it was saved before)."""
    text = redact((text or "").strip())[:MAX_TEXT]
    if len(text) < 15:
        raise ValueError("That's too short to learn from. Paste the whole post.")
    platform = platform_for(url, platform)
    url = url if re.match(r"^https://[^\s]+$", url or "") else ""
    tid = hashlib.sha1(re.sub(r"\s+", " ", text.lower()).encode()).hexdigest()[:12]
    f = _items() / f"{tid}.json"
    if f.exists():
        return read_json(f, {})
    clean = {k: parse_count((metrics or {}).get(k)) for k in METRICS if (metrics or {}).get(k) not in (None, "")}
    pat = analyze(text, platform)
    rec = {"id": tid, "platform": platform, "platform_name": PLATFORMS.get(platform, platform), "url": url, "text": text,
           "metrics": clean, "engagement": engagement(clean), "source": source, "note": note[:300], "media": bool(media),
           "pattern": pat, "pattern_name": pattern_name(pat), "outline": outline(pat, platform),
           "topics": keywords(text), "saved_at": dt.datetime.now().isoformat(timespec="seconds")}
    write_json(f, rec)
    return rec


def update_metrics(tid: str, metrics: dict) -> dict:
    f = _items() / f"{tid}.json"
    rec = read_json(f, None)
    if not rec:
        raise KeyError(tid)
    rec["metrics"].update({k: parse_count(v) for k, v in metrics.items() if k in METRICS and v not in (None, "")})
    rec["engagement"] = engagement(rec["metrics"])
    write_json(f, rec)
    return rec


def remove(tid: str) -> bool:
    f = _items() / f"{tid}.json"
    if re.match(r"^[0-9a-f]{12}$", tid or "") and f.exists():
        f.unlink()
        return True
    return False


def saved(platform: str = "") -> list[dict]:
    out = [r for r in (read_json(f, None) for f in _items().glob("*.json")) if r]
    if platform:
        out = [r for r in out if r["platform"] == platform]
    return sorted(out, key=lambda r: (r.get("engagement", 0), r.get("saved_at", "")), reverse=True)


def top_patterns(platform: str = "", n: int = 3) -> list[dict]:
    """The best-performing patterns you've saved, one per pattern name."""
    seen, out = set(), []
    for r in saved(platform):
        if r["pattern_name"] in seen:
            continue
        seen.add(r["pattern_name"])
        out.append({"id": r["id"], "platform": r["platform"], "pattern_name": r["pattern_name"],
                    "why": r["pattern"]["hook_why"], "outline": r["outline"], "engagement": r["engagement"]})
        if len(out) >= n:
            break
    return out

# ---------------------------------------------------------------- topics

STOP = set("""a an and are as at be by for from in into is it its of on or that the this to with your you i we my our
how what why when who new just now not no all can will more most get got make made use using vs via about than then
they them their there here was were been being has have had do does did so if but out up one two show ask tell""".split())


def keywords(text: str, n: int = 5) -> list[str]:
    words = re.findall(r"[a-z][a-z0-9+#.-]{2,}", _URL.sub(" ", (text or "").lower()))
    counts: dict = {}
    for w in words:
        w = w.strip(".-")
        if w not in STOP and len(w) > 2:
            counts[w] = counts.get(w, 0) + 1
    return [w for w, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]


def my_topics() -> list[str]:
    cfg = load_config()
    t = [str(x).strip() for x in (cfg.get("topics") or cfg.get("trend_topics") or []) if str(x).strip() and "<" not in str(x)]
    if not t:
        for r in saved()[:20]:
            t += r.get("topics", [])[:2]
    if not t:
        t = ["build in public", "indie hackers", "saas", "ai agents"]
    seen, out = set(), []
    for x in t:
        if x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:5]


def _product_hunt(q: str, days: int = 2) -> list[dict]:
    try:
        with urllib.request.urlopen(urllib.request.Request("https://www.producthunt.com/feed",
                                                           headers={"User-Agent": "build-in-public"}), timeout=12) as r:
            xml = r.read().decode("utf-8", "ignore")
    except Exception:
        return []
    out = []
    for title, link in re.findall(r"<entry>.*?<title>(.*?)</title>.*?<link[^>]*href=\"([^\"]+)\"", xml, re.S)[:30]:
        if not q or any(w in title.lower() for w in q.lower().split()):
            out.append({"title": title.strip(), "url": link, "source": "Product Hunt", "meta": "launched today", "engagement": 0})
    return out[:5]


def refresh_topics(fetchers: dict | None = None, day: dt.date | None = None) -> dict:
    """Today's trending topics in your space, from public sources. Network errors are kept, never fatal."""
    from . import research
    fetchers = fetchers or {"Hacker News": lambda q: research.hn(q, 3), "Reddit": lambda q: research.reddit(q, 3),
                            "GitHub": lambda q: research.github(q, 14), "dev.to": lambda q: research.devto(q, 3),
                            "Product Hunt": _product_hunt}
    day = day or dt.date.today()
    items, errors = [], []
    for topic in my_topics():
        for name, fn in fetchers.items():
            try:
                for it in fn(topic) or []:
                    if it.get("title") and it.get("url"):
                        items.append({**it, "topic": topic})
            except Exception as e:
                errors.append(f"{name}: {e}")
    seen, uniq = set(), []
    for it in sorted(items, key=lambda i: -(i.get("engagement") or 0)):
        if it["url"] not in seen:
            seen.add(it["url"])
            uniq.append(it)
    rec = {"day": day.isoformat(), "topics": my_topics(), "items": uniq[:40], "errors": errors[:10],
           "checked_at": dt.datetime.now().isoformat(timespec="seconds")}
    write_json(home() / "topics" / f"{day}.json", rec)
    return rec


def topics_today() -> dict:
    files = sorted((home() / "topics").glob("*.json")) if (home() / "topics").exists() else []
    return read_json(files[-1], {}) if files else {}


def maybe_refresh() -> dict | None:
    """Once a day, from the app and the daily summary job."""
    if topics_today().get("day") == dt.date.today().isoformat():
        return None
    return refresh_topics()


def gist_section() -> list[str]:
    """Lines for the daily summary: patterns to borrow and topics to ride."""
    L = []
    pats = top_patterns(n=2)
    if pats:
        L += ["## Patterns that went viral (from posts you saved)"]
        for p in pats:
            L.append(f"- **{p['pattern_name']}** ({PLATFORMS.get(p['platform'], p['platform'])}): {p['why'].lower()}.")
        L += ["_Open Trends in the app and press Use this pattern to get the outline for your story._", ""]
    t = topics_today()
    if t.get("items"):
        L += ["## Trending in your topics today"]
        L += [f"- [{i['title']}]({i['url']}) · {i['source']}{' · ' + i['meta'] if i.get('meta') else ''}" for i in t["items"][:5]]
        L.append("")
    return L
