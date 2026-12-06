"""Every post, wherever it lives, with one status list (design/dashboard.md, "The index").

Post files are the source of truth: front matter + "# title" + body. They live in
  ~/.buildinpublic/posts/*.md                      (CLI drafts)
  <project>/.buildinpublic/posts/*.md              (the skill's posts, for content projects)

Every change made here is written atomically, checks the file's mtime first (so an
edit your agent made meanwhile is never overwritten), and appends to
  ~/.buildinpublic/history/<post id>.jsonl
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

from .core import app_home, read_json, slug, state, save_state, write_json

STATUSES = ["suggested", "draft", "approved", "scheduled", "posted", "skipped"]
_OLD = {"drafted": "draft", "": "suggested", "todo": "suggested", "done": "posted", "published": "posted"}
FORMATS = {
    "x-short": {"name": "X · Short", "platform": "x", "limit": 280},
    "x-long": {"name": "X · Long", "platform": "x", "limit": 25000},
    "linkedin": {"name": "LinkedIn", "platform": "linkedin", "limit": 3000},
    "threads": {"name": "Threads", "platform": "threads", "limit": 500},
    "bluesky": {"name": "Bluesky", "platform": "bluesky", "limit": 300},
    "reddit": {"name": "Reddit", "platform": "reddit", "limit": 40000},
    "devto": {"name": "dev.to", "platform": "devto", "limit": 100000},
}
METRICS = ["impressions", "likes", "reposts", "replies", "bookmarks", "reactions", "comments"]
EDITABLE = {"format", "platform", "scheduled_for", "posted_at", "link", "project", "attach", "session", "trend"}
_FM = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,120}$")


class Conflict(Exception):
    """The file changed on disk since it was opened."""

    def __init__(self, current: dict):
        super().__init__("changed on disk")
        self.current = current


def normalize_status(s: str | None) -> str:
    s = (s or "").strip().lower()
    s = _OLD.get(s, s)
    return s if s in STATUSES else "suggested"


def format_for(meta: dict) -> str:
    f = (meta.get("format") or "").strip().lower()
    if f in FORMATS:
        return f
    p = (meta.get("platform") or "").strip().lower()
    return {"x": "x-short", "twitter": "x-short", "linkedin": "linkedin"}.get(p, p if p in FORMATS else "x-short")

# ---------------------------------------------------------------- files

def parse_text(text: str) -> tuple[dict, str, str]:
    """(front matter, title, body). Values stay strings, except JSON objects/lists."""
    meta, rest = {}, text
    m = _FM.match(text)
    if m:
        for line in m.group(1).splitlines():
            k, sep, v = line.partition(":")
            if not sep or not k.strip() or k.startswith(" "):
                continue
            v = v.strip()
            if v[:1] in "{[":
                try:
                    meta[k.strip().lower()] = json.loads(v)
                    continue
                except ValueError:
                    pass
            meta[k.strip().lower()] = v.split(" #")[0].strip()
        rest = m.group(2)
    t = re.search(r"^#\s+(.+)$", rest, re.M)
    title = t.group(1).strip() if t else ""
    if t:
        rest = rest[:t.start()] + rest[t.end():]
    return meta, title, rest.strip()


def render_text(meta: dict, title: str, body: str) -> str:
    lines = ["---"]
    for k, v in meta.items():
        if v is None or v == "":
            continue
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        lines.append(f"{k}: {str(v).splitlines()[0] if str(v) else ''}")
    lines.append("---")
    return "\n".join(lines) + f"\n# {title.strip() or 'Untitled post'}\n\n{body.strip()}\n"


def folders() -> list[tuple[Path, str | None]]:
    """(posts folder, project key) for the global folder and every content project."""
    out = [(app_home() / "posts", None)]
    for key, p in read_json(app_home() / "projects.json", {}).items():
        if p.get("status") == "content" and p.get("path"):
            out.append((Path(p["path"]) / ".buildinpublic" / "posts", key))
    return out


def _post_id(f: Path, meta: dict, project: str | None) -> str:
    pid = str(meta.get("id") or "")
    if _ID.match(pid):
        return pid
    return f"{project}--{f.stem}" if project else f.stem


def _record(f: Path, project: str | None) -> dict:
    text = f.read_text(encoding="utf-8", errors="replace")
    meta, title, body = parse_text(text)
    status = normalize_status(meta.get("status"))
    fmt = format_for(meta)
    attach = meta.get("attach") or []
    if isinstance(attach, str):
        attach = [a.strip() for a in attach.split(",") if a.strip() and a.strip().lower() != "none"]
    st = f.stat()
    return {
        "id": _post_id(f, meta, project), "path": str(f), "project": meta.get("project") or project,
        "title": title or f.stem, "body": body, "status": status, "format": fmt,
        "format_name": FORMATS.get(fmt, {}).get("name", fmt), "platform": FORMATS.get(fmt, {}).get("platform", fmt),
        "date": str(meta.get("date") or f.stem[:10]), "scheduled_for": meta.get("scheduled_for") or "",
        "posted_at": meta.get("posted_at") or "", "link": meta.get("link") or "", "attach": attach,
        "session": meta.get("session") or "", "trend": meta.get("trend") or "",
        "metrics": meta.get("metrics") if isinstance(meta.get("metrics"), dict) else {},
        "mtime": str(st.st_mtime_ns), "meta": meta,   # a string: too big for JavaScript numbers
    }


def all_posts() -> list[dict]:
    out, seen = [], set()
    for folder, project in folders():
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.md")):
            if f.name.lower() == "readme.md":
                continue
            try:
                r = _record(f, project)
            except OSError:
                continue
            if r["id"] in seen:
                r["id"] = f"{r['id']}-{len(seen)}"
            seen.add(r["id"])
            out.append(r)
    return sorted(out, key=lambda r: (r["scheduled_for"] or r["posted_at"] or r["date"], r["id"]), reverse=True)


def get(pid: str) -> dict | None:
    return next((p for p in all_posts() if p["id"] == pid), None)


def summary(p: dict) -> dict:
    return {k: v for k, v in p.items() if k not in ("body", "meta")} | {"excerpt": p["body"][:200]}

# ---------------------------------------------------------------- writes

def history_path(pid: str) -> Path:
    return app_home() / "history" / f"{slug(pid, 120)}.jsonl"


def history(pid: str) -> list[dict]:
    p = history_path(pid)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _log(pid: str, entry: dict) -> None:
    p = history_path(pid)
    p.parent.mkdir(parents=True, exist_ok=True)
    entry = {"at": dt.datetime.now().isoformat(timespec="seconds"), "by": "dashboard", **entry}
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _check(p: dict, mtime) -> None:
    if mtime is not None and str(mtime) != str(p["mtime"]):
        raise Conflict(p)


def save(pid: str, body: str | None = None, title: str | None = None, fields: dict | None = None,
         mtime=None, change: str = "edit") -> dict:
    p = get(pid)
    if not p:
        raise KeyError(pid)
    _check(p, mtime)
    meta = dict(p["meta"])
    for k, v in (fields or {}).items():
        if k in EDITABLE:
            meta[k] = v
        elif k == "metrics" and isinstance(v, dict):
            meta["metrics"] = {m: int(v[m]) for m in METRICS if str(v.get(m, "")).strip().isdigit()}
    meta.setdefault("status", p["status"])
    meta.setdefault("date", p["date"])
    new_body = p["body"] if body is None else body
    new_title = p["title"] if title is None else title
    if body is not None and body != p["body"]:
        _log(pid, {"change": change, "text": p["body"]})
    elif fields or title is not None:
        _log(pid, {"change": "details"})
    _write(Path(p["path"]), render_text(meta, new_title, new_body))
    return get(pid)


def set_status(pid: str, to: str, at: str | None = None, mtime=None) -> dict:
    to = normalize_status(to)
    p = get(pid)
    if not p:
        raise KeyError(pid)
    _check(p, mtime)
    meta = dict(p["meta"])
    meta["status"] = to
    now = dt.datetime.now().isoformat(timespec="minutes")
    if to == "scheduled":
        meta["scheduled_for"] = at or meta.get("scheduled_for") or (dt.datetime.now() + dt.timedelta(days=1)).strftime("%Y-%m-%dT09:30")
    if to == "posted":
        meta["posted_at"] = at or meta.get("posted_at") or now
    _write(Path(p["path"]), render_text(meta, p["title"], p["body"]))
    _log(pid, {"change": "status", "from": p["status"], "to": to})
    _sync_cli(p["path"], to, meta.get("posted_at"))
    return get(pid)


def _sync_cli(path: str, status: str, posted_at: str | None) -> None:
    """Keep the CLI's posts.json and the posting reminder in step."""
    idx = app_home() / "posts.json"
    posts = read_json(idx, [])
    cli = {"draft": "drafted", "suggested": "drafted", "approved": "drafted", "scheduled": "drafted"}.get(status, status)
    changed = False
    for item in posts:
        if str(Path(item.get("path", "")).resolve()) == str(Path(path).resolve()) and item.get("status") != cli:
            item["status"] = cli
            changed = True
    if changed:
        write_json(idx, posts)
    if status == "posted":
        st = state()
        st["last_posted"] = (posted_at or dt.datetime.now().isoformat(timespec="seconds"))[:19]
        st.pop("nudge_active", None)
        save_state(st)


def restore(pid: str, index: int) -> dict:
    h = history(pid)
    if not 0 <= index < len(h) or "text" not in h[index]:
        raise ValueError("no such version")
    return save(pid, body=h[index]["text"], change="restore")


def create(title: str, body: str = "", fmt: str = "x-short", project: str | None = None,
           scheduled_for: str = "", session: str = "", attach: list | None = None, status: str = "draft",
           trend: str = "") -> dict:
    fmt = fmt if fmt in FORMATS else "x-short"
    folder = app_home() / "posts"
    if project:
        for f, key in folders():
            if key == project:
                folder = f
    folder.mkdir(parents=True, exist_ok=True)
    day = dt.date.today().isoformat()
    base = f"{day}-{FORMATS[fmt]['platform']}-{slug(title, 40)}"
    f = folder / f"{base}.md"
    n = 2
    while f.exists():
        f = folder / f"{base}-{n}.md"
        n += 1
    meta = {"status": normalize_status(status), "platform": FORMATS[fmt]["platform"], "format": fmt, "date": day,
            "project": project or "", "session": session, "scheduled_for": scheduled_for,
            "attach": ", ".join(attach or []), "trend": trend if trend.startswith("https://") else ""}
    _write(f, render_text(meta, title, body))
    return _record(f, project)


def due(now: dt.datetime | None = None) -> list[dict]:
    """Scheduled posts whose time has come."""
    now = now or dt.datetime.now()
    out = []
    for p in all_posts():
        if p["status"] == "scheduled" and p["scheduled_for"]:
            try:
                if dt.datetime.fromisoformat(p["scheduled_for"][:16]) <= now:
                    out.append(p)
            except ValueError:
                pass
    return out


def remind(notify_fn, now: dt.datetime | None = None) -> list[str]:
    """Notify once for each scheduled post that's due (design: the `remind` job)."""
    st = state()
    done = set(st.get("reminded", []))
    sent = []
    for p in due(now):
        key = f"{p['id']}@{p['scheduled_for']}"
        if key in done:
            continue
        notify_fn(f"Time to post: {p['title']} ({p['format_name']}). It's ready to copy in Build in Public.")
        done.add(key)
        sent.append(p["id"])
    if sent:
        st["reminded"] = sorted(done)[-500:]
        save_state(st)
    return sent
