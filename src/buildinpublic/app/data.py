"""What the dashboard's screens show: posts, calendar, timeline, media and projects.
Only reads what's already on disk (redacted when it was journaled)."""
from __future__ import annotations

import calendar as cal
import datetime as dt
from pathlib import Path
from urllib.parse import quote

from .. import postindex
from ..core import app_home, read_json
from ..ideas import store

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def projects() -> list[dict]:
    out = []
    for key, p in read_json(app_home() / "projects.json", {}).items():
        out.append({"key": key, "name": p.get("name") or key, "status": p.get("status", "journal"),
                    "path": p.get("path", ""), "last_active": p.get("last_active", "")})
    return sorted(out, key=lambda p: p["last_active"], reverse=True)


def allowed_roots() -> list[Path]:
    roots = [app_home().resolve()]
    for p in projects():
        if p["status"] == "content" and p["path"]:
            roots.append((Path(p["path"]) / ".buildinpublic").resolve())
    return roots


def safe_file(path: str) -> Path | None:
    """An image inside the journal or a content project's .buildinpublic folder, or None."""
    try:
        p = Path(path).resolve()
    except (OSError, ValueError):
        return None
    if p.suffix.lower() not in IMAGE_EXT or not p.is_file():
        return None
    return p if any(r == p or r in p.parents for r in allowed_roots()) else None


def file_url(path: Path | str, token: str) -> str:
    return f"/api/file?path={quote(str(path))}&t={quote(token)}"

# ---------------------------------------------------------------- posts

def _attach_paths(post: dict) -> list[Path]:
    base = Path(post["path"]).parent.parent        # .../.buildinpublic/posts/x.md → .../.buildinpublic
    out = []
    for a in post.get("attach") or []:
        p = Path(a)
        out.append(p if p.is_absolute() else base / a)
    return out


def post_list(project: str = "", status: str = "", fmt: str = "") -> list[dict]:
    rows = []
    for p in postindex.all_posts():
        if project and p["project"] != project:
            continue
        if status and p["status"] != status:
            continue
        if fmt and p["format"] != fmt:
            continue
        rows.append(postindex.summary(p))
    return rows


def post_detail(pid: str, token: str) -> dict | None:
    p = postindex.get(pid)
    if not p:
        return None
    out = {k: v for k, v in p.items() if k != "meta"}
    out["images"] = [{"path": str(a), "url": file_url(a, token), "name": a.name}
                     for a in _attach_paths(p) if safe_file(str(a))]
    out["history"] = postindex.history(pid)
    out["session_info"] = session_brief(p["session"], token) if p["session"] else None
    return out


def session_brief(ref: str, token: str) -> dict | None:
    m = _find_session(ref)
    if not m:
        return None
    return {"ref": _ref(m), "title": m.get("title"), "day": m.get("day"), "agent": m.get("agent"),
            "minutes": m.get("minutes"), "files": len(m.get("files", [])), "project": m.get("project_name"),
            "shots": [{"path": str(Path(m["dir"]) / "shots" / s), "url": file_url(Path(m["dir"]) / "shots" / s, token)}
                      for s in m.get("shots", []) if Path(s).suffix.lower() in IMAGE_EXT]}

# ---------------------------------------------------------------- sessions

def _ref(m: dict) -> str:
    d = Path(m["dir"])
    return f"{d.parent.name}/{d.name}"


def _metas() -> list[dict]:
    from .. import journal
    return journal.all_meta()


def _find_session(ref: str) -> dict | None:
    ref = (ref or "").strip()
    if not ref:
        return None
    for m in _metas():
        r = _ref(m)
        if ref in (r, Path(m["dir"]).name) or (len(ref) >= 6 and m.get("id", "").startswith(ref)):
            return m
    return None


def timeline(token: str, days: int = 30, project: str = "", q: str = "") -> list[dict]:
    since = (dt.date.today() - dt.timedelta(days=max(1, days))).isoformat()
    posts_by_session: dict = {}
    for p in postindex.all_posts():
        if p["session"]:
            posts_by_session.setdefault(p["session"], []).append({"id": p["id"], "title": p["title"],
                                                                  "status": p["status"], "format": p["format"]})
    out = []
    ql = q.lower().strip()
    for m in reversed(_metas()):
        if m.get("day", "") < since or (project and m.get("project") != project):
            continue
        if ql and ql not in (m.get("title", "") + " " + " ".join(m.get("prompts", []))).lower():
            continue
        ref = _ref(m)
        out.append({"ref": ref, "day": m.get("day"), "started": m.get("started"), "title": m.get("title"),
                    "agent": m.get("agent"), "minutes": m.get("minutes", 0), "project": m.get("project"),
                    "project_name": m.get("project_name"), "files": len(m.get("files", [])),
                    "commands": len(m.get("commands", [])), "tags": m.get("tags", []), "score": m.get("score", 0),
                    "shots": len(m.get("shots", [])),
                    "posts": posts_by_session.get(ref, []) + posts_by_session.get(Path(m["dir"]).name, [])})
    return out


def session_detail(ref: str, token: str) -> dict | None:
    m = _find_session(ref)
    if not m:
        return None
    d = Path(m["dir"])
    summary = (d / "summary.md").read_text(encoding="utf-8") if (d / "summary.md").exists() else ""
    research = read_json(d / "research.json", {}) if (d / "research.json").exists() else {}
    return {"ref": _ref(m), "title": m.get("title"), "day": m.get("day"), "agent": m.get("agent"),
            "minutes": m.get("minutes"), "project_name": m.get("project_name"), "summary": summary,
            "prompts": m.get("prompts", []), "files": m.get("files", []), "commands": m.get("commands", []),
            "tags": m.get("tags", []), "score": m.get("score", 0),
            "articles": (research.get("articles") or [])[:8] if isinstance(research, dict) else [],
            "hooks": (research.get("hooks") or [])[:8] if isinstance(research, dict) else [],
            "shots": session_brief(ref, token)["shots"]}

# ---------------------------------------------------------------- calendar

def month(token: str, ym: str = "", project: str = "") -> dict:
    today = dt.date.today()
    try:
        y, mth = (int(x) for x in ym.split("-")) if ym else (today.year, today.month)
        first = dt.date(y, mth, 1)
    except ValueError:
        first = today.replace(day=1)
    last = first.replace(day=cal.monthrange(first.year, first.month)[1])
    items = []
    for p in postindex.all_posts():
        if project and p["project"] != project:
            continue
        when = p["posted_at"] if p["status"] == "posted" and p["posted_at"] else p["scheduled_for"]
        if not when:
            continue
        day = when[:10]
        if first.isoformat() <= day <= last.isoformat():
            items.append({"id": p["id"], "title": p["title"], "status": p["status"], "format": p["format"],
                          "format_name": p["format_name"], "day": day, "time": when[11:16]})
    work: dict = {}
    for m in _metas():
        if first.isoformat() <= m.get("day", "") <= last.isoformat() and (not project or m.get("project") == project):
            work[m["day"]] = work.get(m["day"], 0) + 1
    return {"month": first.strftime("%Y-%m"), "title": first.strftime("%B %Y"), "first_weekday": first.weekday(),
            "days": last.day, "posts": items, "sessions": work}

# ---------------------------------------------------------------- media

def media(token: str, project: str = "") -> list[dict]:
    posts = postindex.all_posts()
    used: dict = {}
    for p in posts:
        for a in _attach_paths(p):
            used.setdefault(str(a.resolve()) if a.exists() else str(a), []).append(
                {"id": p["id"], "title": p["title"], "status": p["status"], "format_name": p["format_name"]})
    items: list = []

    def add(path: Path, source: str, proj: str = "", caption: str = "", session: str = ""):
        if path.suffix.lower() not in IMAGE_EXT or not path.is_file():
            return
        if path.name.endswith("-raw.png") and path.with_name(path.name.replace("-raw.png", ".png")).exists():
            return                                    # show the framed copy, not both
        st = path.stat()
        items.append({"path": str(path), "url": file_url(path, token), "name": path.name, "source": source,
                      "project": proj, "caption": caption or path.stem.replace("-", " "), "session": session,
                      "when": dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"),
                      "size": st.st_size, "used_by": used.get(str(path.resolve()), [])})

    for m in _metas():
        if project and m.get("project") != project:
            continue
        for s in m.get("shots", []):
            add(Path(m["dir"]) / "shots" / s, f"{m.get('agent', 'agent')} session", m.get("project", ""),
                m.get("title", ""), _ref(m))
    shots_root = app_home() / "shots"
    if shots_root.is_dir():
        for f in shots_root.glob("*/*/*"):
            key = f.parent.parent.name
            if not project or key == project:
                add(f, "buildinpublic shot", key)
    for p in projects():
        if p["status"] != "content" or not p["path"] or (project and p["key"] != project):
            continue
        for man in (Path(p["path"]) / ".buildinpublic" / "daily").glob("*/captures/captures.json"):
            for c in read_json(man, {}).get("captures", []):
                for f in (c.get("files") or {}).values():
                    add(man.parent / f, f"{c.get('kind', 'capture')} capture", p["key"], c.get("title", ""))
    if not project:
        for r in store.chats():
            for im in r.get("images", []):
                add(store.ideas_home() / im, f"{r.get('app', 'board')} board", "", r.get("title", ""))
    seen, out = set(), []
    for it in sorted(items, key=lambda i: i["when"], reverse=True):
        if it["path"] not in seen:
            seen.add(it["path"])
            out.append(it)
    return out[:500]


def attach(pid: str, image: str, mtime=None) -> dict:
    p = postindex.get(pid)
    if not p:
        raise KeyError(pid)
    img = safe_file(image)
    if not img:
        raise ValueError("not an image Build in Public knows")
    base = Path(p["path"]).parent.parent.resolve()
    ref = str(img.relative_to(base)).replace("\\", "/") if base in img.parents else str(img)
    attach = [a for a in p["attach"] if a != ref] + [ref]
    return postindex.save(pid, fields={"attach": ", ".join(attach[-4:])}, mtime=mtime)


def detach(pid: str, image: str, mtime=None) -> dict:
    p = postindex.get(pid)
    if not p:
        raise KeyError(pid)
    keep = [a for a in p["attach"] if not (a == image or str(Path(a)) == image or image.endswith(a))]
    return postindex.save(pid, fields={"attach": ", ".join(keep)}, mtime=mtime)
