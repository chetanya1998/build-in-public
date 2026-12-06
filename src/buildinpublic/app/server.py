"""The dashboard: a local web app on 127.0.0.1, opened by the Build in Public app.

Standard library only. Every /api call needs the private token from the app's
address, and requests for any other host name are refused (DNS rebinding), so
other websites and other users on the machine can't read your data.
"""
from __future__ import annotations

import datetime as dt
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import __version__, agent_auth, agents, notify, postindex, updates, viral
from ..core import app_home, load_config, read_json, save_config, state, write_json
from ..ideas import install as ideas_install
from ..ideas import store
from . import data, idle, shortcut

STATIC = Path(__file__).resolve().parent / "static"
INFO = lambda: app_home() / "app.json"  # noqa: E731
MAX_BODY = 256 * 1024


def greeting(now: dt.datetime) -> str:
    h = now.hour
    return ("Up late" if h < 5 else "Good morning" if h < 12 else "Good afternoon" if h < 17
            else "Good evening" if h < 22 else "Up late")


def today_payload(started: dt.datetime) -> dict:
    now = dt.datetime.now()
    s = store.settings()
    st = state()
    kept = store.chats()
    today = now.date().isoformat()
    kept_today = [r for r in kept if r.get("updated", "")[:10] == today]
    notes_today = [n for n in store.notes(200) if n["at"][:10] == today]
    sessions_today, drafts, days_quiet = 0, [], 0
    try:
        from .. import journal, nudge
        sessions_today = len(journal.metas_for(now.date()))
        drafts = [{"id": p["id"], "title": p["title"], "platform": p.get("platform", "")}
                  for p in nudge.waiting_drafts()][-5:]
        days_quiet = nudge.days_since_post()
    except Exception:  # the dashboard must open even if the journal is empty or odd
        pass
    first_visit = not st.get("app_greeted")
    if first_visit:
        st["app_greeted"] = now.isoformat(timespec="seconds")
        write_json(app_home() / "state.json", st)
    if first_visit:
        mood, line = "excited", "Hi, I'm Bip! I'll keep the good bits of your day so posting is easy."
    elif st.get("record_pending"):
        mood, line = "thinking", "It's been quiet for a while. Working on anything? Tell me in a line and I'll keep it."
    elif kept_today or notes_today or sessions_today:
        bits = []
        if sessions_today:
            bits.append(f"{sessions_today} coding session{'s' * (sessions_today != 1)}")
        if kept_today:
            bits.append(f"{len(kept_today)} chat{'s' * (len(kept_today) != 1)} and boards")
        if notes_today:
            bits.append(f"{len(notes_today)} note{'s' * (len(notes_today) != 1)}")
        mood, line = "notebook", "Today I've kept " + ", ".join(bits) + "."
    elif now.hour >= 22 or now.hour < 5:
        mood, line = "sleepy", "Quiet day so far. Anything on your mind before you stop?"
    else:
        mood, line = "notebook", "Nothing kept yet today. What are you thinking about?"
    posts = postindex.all_posts()
    due = [postindex.summary(p) for p in postindex.due(now)]
    needs = {
        "due": due,
        "to_approve": [postindex.summary(p) for p in posts if p["status"] in ("suggested", "draft")][:8],
        "to_schedule": [postindex.summary(p) for p in posts if p["status"] == "approved"][:8],
    }
    if due and not first_visit and not st.get("record_pending"):
        mood, line = "excited", f"{len(due)} post{'s are' if len(due) != 1 else ' is'} ready to go out. It's all set to copy."
    return {
        "greeting": greeting(now), "line": line, "mood": mood, "first_visit": first_visit, "needs": needs,
        "update": updates.status(),
        "ai": {"writes": agents.resolved(), "choice": agents.draft_agent(),
               "last": (st.get("agent_tests") or {}).get(agents.resolved() or "", {}).get("status")},
        "ask_record": bool(st.get("record_pending")),
        "stats": {"sessions_today": sessions_today, "kept_today": len(kept_today), "notes_today": len(notes_today),
                  "kept_all": len(kept), "drafts_waiting": len(drafts), "days_since_post": days_quiet},
        "recent": [_summary(r) for r in kept[:6]], "notes": store.notes(5), "drafts": drafts,
        "ideas": {"enabled": bool(s.get("enabled")), "paused": store.consent()["paused"],
                  "browsers": ideas_install.connected()},
        "version": __version__,
    }


def _summary(r: dict) -> dict:
    first = next((m["text"] for m in r.get("messages", []) if m["role"] in ("user", "page")), "")
    return {"site": r["site"], "id": r["id"], "app": r.get("app", r["site"]), "kind": r.get("kind", "chat"),
            "title": r.get("title", ""), "updated": r.get("updated", ""), "messages": len(r.get("messages", [])),
            "images": len(r.get("images", [])), "first": first[:220]}


def settings_payload() -> dict:
    a = idle.app_settings()
    return {"idle_ask_minutes": a["idle_ask_minutes"], "quiet_hours": a["quiet_hours"],
            "start_at_login": shortcut.login_enabled(), "app_installed": shortcut.installed(),
            "data_folder": str(app_home()), "extension_folder": str(ideas_install.extension_dir())}


class Handler(BaseHTTPRequestHandler):
    server_version = "BuildInPublic"
    app: "App"

    def log_message(self, *a):  # quiet: nothing about your data in a terminal or log
        pass

    # -------------------------------------------------------- plumbing
    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        return host in (f"127.0.0.1:{self.app.port}", f"localhost:{self.app.port}")

    def _token_ok(self, q: dict) -> bool:
        tok = self.headers.get("X-Bip-Token") or (q.get("t") or [""])[0]
        return secrets.compare_digest(tok or "", self.app.token)

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                         "script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("too big")
        raw = self.rfile.read(n) if n else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("expected an object")
        return data

    def _static(self, rel: str):
        p = (STATIC / rel).resolve()
        if STATIC.resolve() not in p.parents or not p.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        self._send(200, p.read_bytes(), ctype)

    # -------------------------------------------------------- routes
    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            return self._static("index.html")
        if u.path.startswith("/static/"):
            return self._static(u.path[len("/static/"):])
        if not u.path.startswith("/api/"):
            return self._send(404, b"not found", "text/plain")
        if not self._token_ok(q):
            return self._json({"error": "unauthorized"}, 401)
        self.app.touch()
        try:
            return self._get_api(u.path, q)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def _get_api(self, path: str, q: dict):
        one = lambda k: (q.get(k) or [""])[0]  # noqa: E731
        if path == "/api/ping":
            return self._json({"ok": True, "app": "buildinpublic", "pid": os.getpid()})
        if path == "/api/today":
            return self._json(today_payload(self.app.started))
        if path == "/api/ideas":
            kind = one("kind")
            rows = [_summary(r) for r in store.chats() if not kind or r.get("kind", "chat") == kind]
            return self._json({"items": rows, "notes": store.notes(200)})
        if path == "/api/idea":
            rec = store.chat_path(one("site"), one("id"))
            if not store.valid_host(one("site")) or not store.valid_page_id(one("id")) or not rec.exists():
                return self._json({"error": "not found"}, 404)
            return self._json(read_json(rec, {}))
        if path == "/api/board-img":
            rel = one("path")
            p = (store.ideas_home() / rel).resolve()
            boards = (store.ideas_home() / "boards").resolve()
            if boards not in p.parents or p.suffix != ".png" or not p.is_file():
                return self._send(404, b"not found", "text/plain")
            return self._send(200, p.read_bytes(), "image/png")
        if path == "/api/sites":
            return self._json({"sites": store.sites(), "browsers": ideas_install.connected(),
                               "enabled": bool(store.settings().get("enabled"))})
        if path == "/api/settings":
            return self._json(settings_payload())
        tok = self.app.token
        if path == "/api/projects":
            return self._json({"projects": data.projects()})
        if path == "/api/posts":
            return self._json({"posts": data.post_list(one("project"), one("status"), one("format")),
                               "formats": postindex.FORMATS, "statuses": postindex.STATUSES})
        if path == "/api/post":
            d = data.post_detail(one("id"), tok)
            return self._json(d) if d else self._json({"error": "not found"}, 404)
        if path == "/api/calendar":
            return self._json(data.month(tok, one("month"), one("project")))
        if path == "/api/timeline":
            days = int(one("days") or 30)
            return self._json({"sessions": data.timeline(tok, days, one("project"), one("q"))})
        if path == "/api/session":
            d = data.session_detail(one("ref"), tok)
            return self._json(d) if d else self._json({"error": "not found"}, 404)
        if path == "/api/media":
            return self._json({"items": data.media(tok, one("project"))})
        if path == "/api/file":
            f = data.safe_file(one("path"))
            if not f:
                return self._send(404, b"not found", "text/plain")
            return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        if path == "/api/update":
            return self._json(updates.status())
        if path == "/api/trends":
            return self._json({"saved": viral.saved(one("platform")), "topics": viral.topics_today(),
                               "patterns": viral.top_patterns(one("platform"), 5), "platforms": viral.PLATFORMS})
        if path == "/api/agents":
            return self._json(agents.overview())
        if path == "/api/header":
            return self._json({"update": updates.status(), "ideas": {"enabled": bool(store.settings().get("enabled")),
                                                                     "paused": store.consent()["paused"]}})
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        # The token must come in a header: a form on another site can't add one.
        if not secrets.compare_digest(self.headers.get("X-Bip-Token") or "", self.app.token):
            return self._json({"error": "unauthorized"}, 401)
        self.app.touch()
        try:
            data = self._body()
            return self._post_api(u.path, data)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def _post_api(self, path: str, d: dict):
        if path == "/api/note":
            note = store.add_note(str(d.get("text", "")), "dashboard")
            idle.answered()
            return self._json({"ok": True, "note": note})
        if path == "/api/record/later":
            idle.snooze(int(d.get("minutes") or 60))
            return self._json({"ok": True})
        if path == "/api/idea/forget":
            site, pid = str(d.get("site", "")), str(d.get("id", ""))
            if not store.valid_host(site) or not store.valid_page_id(pid):
                raise ValueError("bad id")
            gone = store.forget(site, pid)
            if store.site_allowed(site):
                store.answer(site, pid, store.NO)
            return self._json({"ok": True, "forgot": gone})
        if path == "/api/sites":
            r = store.set_site(str(d.get("host", "")), bool(d.get("on")), d.get("kind"), d.get("name"))
            return self._json({"ok": True, "site": r, "sites": store.sites()})
        if path == "/api/ideas/enable":
            on = bool(d.get("on"))
            cfg = load_config()
            cfg.setdefault("ideas", {})["enabled"] = on
            save_config(cfg)
            browsers = ideas_install.connect() if on else []
            return self._json({"ok": True, "enabled": on, "browsers": browsers,
                               "extension_folder": str(ideas_install.extension_dir())})
        if path == "/api/pause":
            store.set_paused(bool(d.get("paused")))
            return self._json({"ok": True, "paused": store.consent()["paused"]})
        if path == "/api/settings":
            cfg = load_config()
            a = cfg.setdefault("app", {})
            if "idle_ask_minutes" in d:
                a["idle_ask_minutes"] = max(0, min(24 * 60, int(d["idle_ask_minutes"])))
            if "quiet_hours" in d:
                qh = str(d["quiet_hours"]).strip()
                if qh and not re.match(r"^\d{1,2}:\d{2}-\d{1,2}:\d{2}$", qh):
                    raise ValueError("quiet hours look like 22:00-08:00")
                a["quiet_hours"] = qh
            save_config(cfg)
            if "start_at_login" in d:
                shortcut.set_login(bool(d["start_at_login"]))
            return self._json({"ok": True, **settings_payload()})
        if path.startswith("/api/post/"):
            return self._post_post(path[len("/api/post/"):], d)
        if path == "/api/project":
            from .. import journal
            st = str(d.get("status", ""))
            if st not in ("content", "journal", "ignored"):
                raise ValueError("status is content, journal or ignored")
            if not journal.set_project(str(d.get("key", "")), status=st):
                raise ValueError("no such project")
            return self._json({"ok": True, "projects": data.projects()})
        if path == "/api/trends/add":
            r = viral.add(str(d.get("text", "")), str(d.get("platform", "")), str(d.get("url", "")),
                          d.get("metrics") or {}, source="pasted", note=str(d.get("note", "")))
            return self._json({"ok": True, "trend": r})
        if path == "/api/trends/metrics":
            try:
                return self._json({"ok": True, "trend": viral.update_metrics(str(d.get("id", "")), d.get("metrics") or {})})
            except KeyError:
                return self._json({"error": "no such trend"}, 404)
        if path == "/api/trends/remove":
            return self._json({"ok": viral.remove(str(d.get("id", "")))})
        if path == "/api/trends/refresh":
            return self._json(viral.refresh_topics())
        if path == "/api/agents/test":
            return self._json(agents.test(str(d.get("agent", ""))))
        if path == "/api/agents/signin":
            return self._json(agents.open_signin(str(d.get("agent", ""))))
        if path == "/api/agents/use":
            return self._json({"ok": True, "draft_agent": agents.choose(str(d.get("choice", ""))),
                               "writes_drafts": agents.resolved()})
        if path == "/api/agents/key":
            # Your own Anthropic API key (billed to you), kept in the OS secret store. Never a Claude sign-in token.
            if d.get("remove"):
                agent_auth.remove()
                return self._json({"ok": True, "saved": False})
            try:
                where = agent_auth.set_token("anthropic-key", str(d.get("key", "")))
            except SystemExit as e:
                raise ValueError(str(e))
            return self._json({"ok": True, "saved": True, "store": where})
        if path == "/api/update/check":
            return self._json(updates.check(notify_fn=None))
        if path == "/api/update/apply":
            r = updates.apply()
            if r.get("ok"):
                updates.relaunch_app(os.getpid())
                self._json({**r, "restarting": True})
                threading.Thread(target=lambda: (time.sleep(0.5), self.app.stop()), daemon=True).start()
                return None
            return self._json(r, 400)
        if path == "/api/quit":
            self._json({"ok": True})
            threading.Thread(target=self.app.stop, daemon=True).start()
            return None
        return self._json({"error": "not found"}, 404)

    def _post_post(self, action: str, d: dict):
        pid = str(d.get("id", ""))
        mtime = d.get("mtime")
        try:
            if action == "new":
                p = postindex.create(str(d.get("title") or "Untitled post"), str(d.get("body") or ""),
                                     str(d.get("format") or "x-short"), d.get("project") or None,
                                     str(d.get("scheduled_for") or ""), str(d.get("session") or ""),
                                     [str(a) for a in d.get("attach") or [] if data.safe_file(str(a))],
                                     trend=str(d.get("trend") or ""))
                return self._json({"ok": True, "post": postindex.summary(p)})
            if action == "save":
                p = postindex.save(pid, body=d.get("body"), title=d.get("title"), fields=d.get("fields") or {}, mtime=mtime)
            elif action == "status":
                p = postindex.set_status(pid, str(d.get("to", "")), d.get("at"), mtime=mtime)
            elif action == "restore":
                p = postindex.restore(pid, int(d.get("index", -1)))
            elif action == "attach":
                p = data.attach(pid, str(d.get("image", "")), mtime=mtime)
            elif action == "detach":
                p = data.detach(pid, str(d.get("image", "")), mtime=mtime)
            elif action == "adapt":
                src = postindex.get(pid)
                if not src:
                    raise KeyError(pid)
                fmt = str(d.get("format") or "linkedin")
                p = postindex.create(src["title"], src["body"], fmt, src["project"], "", src["session"], src["attach"])
                return self._json({"ok": True, "post": postindex.summary(p)})
            else:
                return self._json({"error": "not found"}, 404)
        except postindex.Conflict as c:
            return self._json({"error": "conflict", "message": "This post changed on disk since you opened it "
                               "(your agent may have edited it).", "current": {k: v for k, v in c.current.items() if k != "meta"}}, 409)
        except KeyError:
            return self._json({"error": "no such post"}, 404)
        return self._json({"ok": True, "post": data.post_detail(p["id"], self.app.token)})

    do_HEAD = do_GET


class App:
    """One running dashboard: the server, its token, and Bip's idle check."""

    def __init__(self, port: int = 0, idle_check: bool = True):
        self.token = secrets.token_urlsafe(24)
        self.started = dt.datetime.now()
        self.last_seen = time.time()
        handler = type("BoundHandler", (Handler,), {"app": self})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self._stop = threading.Event()
        self._idle_check = idle_check

    @property
    def url(self) -> str:
        # The token rides in the # part, which the browser never sends to any server.
        return f"http://127.0.0.1:{self.port}/#t={self.token}"

    def touch(self):
        self.last_seen = time.time()

    def write_info(self):
        write_json(INFO(), {"port": self.port, "token": self.token, "pid": os.getpid(),
                            "started": self.started.isoformat(timespec="seconds")})
        try:
            os.chmod(INFO(), 0o600)
        except OSError:
            pass

    def _idle_loop(self):
        say = lambda m: notify.desktop(m, title="Bip")  # noqa: E731
        first = True
        while first or not self._stop.wait(60):
            first = False
            for job in (lambda: postindex.remind(say), lambda: updates.maybe_check(notify_fn=say), viral.maybe_refresh,
                        lambda: idle.check(self.started, notify_fn=say)):
                try:
                    job()
                except Exception:
                    pass

    def serve(self):
        self.write_info()
        if self._idle_check:
            threading.Thread(target=self._idle_loop, daemon=True).start()
        try:
            self.httpd.serve_forever(poll_interval=0.5)
        finally:
            self._stop.set()
            info = read_json(INFO(), {})
            if info.get("pid") == os.getpid():
                INFO().unlink(missing_ok=True)

    def stop(self):
        self._stop.set()
        self.httpd.shutdown()
