"""Posts index, the dashboard's post/calendar/timeline/media API, and updates.
Standard library only, so it also runs on Windows:
    python -m unittest tests.test_global_posts -v
"""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from buildinpublic import __version__, postindex, updates  # noqa: E402
from buildinpublic.app import data, server  # noqa: E402
from buildinpublic.core import read_json, state, write_json  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + bytes.fromhex("0000000d49484452000000010000000108060000001f15c489") + b"\x00" * 20
SKILL_POST = """---
status: approved
platform: x
date: 2026-12-01
attach: daily/2026-12-01/captures/abc-terminal.png
trend: none
---
# CI lives in UTC

The cron ran at 5:30 IST, not midnight.

Here's the one-line fix.
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["BIP_USER_HOME"] = str(self.tmp)
        os.environ["BUILDINPUBLIC_HOME"] = str(self.tmp / ".buildinpublic")
        os.environ["BIP_NO_GUI"] = "1"
        os.environ["BIP_NO_UPDATE_CHECK"] = "1"
        self.home = self.tmp / ".buildinpublic"
        # a content project with a skill post and a capture
        self.repo = self.tmp / "code" / "shop"
        posts = self.repo / ".buildinpublic" / "posts"
        posts.mkdir(parents=True)
        (posts / "2026-12-01-x-ci-lives-in-utc.md").write_text(SKILL_POST, encoding="utf-8")
        (posts / "README.md").write_text("# index", encoding="utf-8")
        cap = self.repo / ".buildinpublic" / "daily" / "2026-12-01" / "captures"
        cap.mkdir(parents=True)
        (cap / "abc-terminal.png").write_bytes(PNG)
        write_json(cap / "captures.json", {"captures": [{"id": "abc", "kind": "terminal", "title": "npm test",
                                                         "files": {"image": "abc-terminal.png"}}], "rejected": []})
        write_json(self.home / "projects.json", {
            "shop": {"name": "shop", "path": str(self.repo), "status": "content", "last_active": "2026-12-06"},
            "client": {"name": "client", "path": str(self.tmp / "code" / "client"), "status": "journal"}})
        # a CLI draft in the global folder, registered in posts.json the old way
        g = self.home / "posts"
        g.mkdir(parents=True)
        self.cli_post = g / "2026-12-05-linkedin-pricing.md"
        self.cli_post.write_text("# Pricing for indie hackers\n\nFree core, paid automation.\n", encoding="utf-8")
        write_json(self.home / "posts.json", [{"id": "1205-pricing", "path": str(self.cli_post.resolve()),
                                               "title": "Pricing", "status": "drafted", "platform": "linkedin"}])
        # a journaled session with an agent screenshot
        sd = self.home / "sessions" / "shop" / "2026-12-06-claude-3f2a91c0"
        (sd / "shots").mkdir(parents=True)
        (sd / "shots" / "agent-checkout.png").write_bytes(PNG)
        today = dt.date.today().isoformat()
        write_json(sd / "meta.json", {"id": "3f2a91c0-aaaa", "agent": "claude", "project": "shop", "project_name": "shop",
                                      "day": today, "started": f"{today}T10:00:00", "ended": f"{today}T10:40:00",
                                      "minutes": 40, "title": "Fix Stripe webhook retries", "prompts": ["fix retries"],
                                      "files": ["billing.py"], "commands": ["pytest"], "tags": ["#war-story"],
                                      "shots": ["agent-checkout.png"], "score": 6})
        (sd / "summary.md").write_text("# Fix Stripe webhook retries\n\nRetries doubled charges.", encoding="utf-8")


class Index(Base):
    def test_finds_posts_in_both_folders(self):
        posts = {p["title"]: p for p in postindex.all_posts()}
        self.assertEqual(set(posts), {"CI lives in UTC", "Pricing for indie hackers"})
        ci = posts["CI lives in UTC"]
        self.assertEqual((ci["status"], ci["format"], ci["project"]), ("approved", "x-short", "shop"))
        self.assertEqual(ci["attach"], ["daily/2026-12-01/captures/abc-terminal.png"])
        self.assertEqual(posts["Pricing for indie hackers"]["status"], "suggested")   # no front matter

    def test_normalize_status(self):
        for old, new in [("drafted", "draft"), ("", "suggested"), ("Posted", "posted"), ("weird", "suggested")]:
            self.assertEqual(postindex.normalize_status(old), new)

    def test_save_history_restore_and_conflict(self):
        p = next(p for p in postindex.all_posts() if p["project"] == "shop")
        p2 = postindex.save(p["id"], body="New text", mtime=p["mtime"])
        self.assertEqual(p2["body"], "New text")
        text = Path(p["path"]).read_text(encoding="utf-8")
        self.assertIn("status: approved", text)
        self.assertIn("attach: daily/2026-12-01/captures/abc-terminal.png", text)   # share.py still reads it
        with self.assertRaises(postindex.Conflict):
            postindex.save(p["id"], body="stale", mtime=p["mtime"])
        h = postindex.history(p["id"])
        self.assertEqual(h[-1]["change"], "edit")
        self.assertIn("5:30 IST", h[-1]["text"])
        p3 = postindex.restore(p["id"], len(h) - 1)
        self.assertIn("5:30 IST", p3["body"])

    def test_status_keeps_cli_and_reminder_in_step(self):
        pid = next(p["id"] for p in postindex.all_posts() if p["title"].startswith("Pricing"))
        postindex.set_status(pid, "posted")
        self.assertEqual(read_json(self.home / "posts.json", [])[0]["status"], "posted")
        self.assertTrue(state().get("last_posted"))
        self.assertIn("posted_at:", self.cli_post.read_text(encoding="utf-8"))

    def test_metrics_round_trip(self):
        pid = next(p["id"] for p in postindex.all_posts() if p["project"] == "shop")
        postindex.save(pid, fields={"metrics": {"impressions": "4210", "likes": "96", "evil": "1", "replies": "x"}})
        self.assertEqual(postindex.get(pid)["metrics"], {"impressions": 4210, "likes": 96})

    def test_create_scheduled_due_and_remind_once(self):
        p = postindex.create("Launch day", "We're live.", "linkedin", "shop", scheduled_for="2026-12-01T09:30")
        self.assertTrue(Path(p["path"]).parent == self.repo / ".buildinpublic" / "posts")
        postindex.set_status(p["id"], "scheduled", "2026-12-01T09:30")
        said = []
        self.assertEqual(postindex.remind(said.append), [p["id"]])
        self.assertEqual(postindex.remind(said.append), [])
        self.assertEqual(len(said), 1)
        self.assertIn("Launch day", said[0])


class Api(Base):
    def setUp(self):
        super().setUp()
        self.app = server.App(port=0, idle_check=False)
        self.t = threading.Thread(target=self.app.serve, daemon=True)
        self.t.start()

    def tearDown(self):
        self.app.stop()
        self.t.join(5)

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.app.port}{path}",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Bip-Token": self.app.token, "Content-Type": "application/json"},
                                     method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if r.headers.get_content_type() == "application/json" else raw)
        except urllib.error.HTTPError as e:
            with e:
                raw = e.read() or b"{}"
                try:
                    return e.code, json.loads(raw)
                except ValueError:
                    return e.code, raw

    def test_posts_and_editor_flow(self):
        code, d = self.call("/api/posts?project=shop")
        self.assertEqual([p["title"] for p in d["posts"]], ["CI lives in UTC"])
        pid = d["posts"][0]["id"]
        code, p = self.call(f"/api/post?id={quote(pid)}")
        self.assertEqual(len(p["images"]), 1)                    # attach resolved inside the project
        code, r = self.call("/api/post/save", {"id": pid, "mtime": p["mtime"], "body": "Edited", "fields": {"format": "x-long"}})
        self.assertEqual(code, 200)
        self.assertEqual(r["post"]["format"], "x-long")
        code, r = self.call("/api/post/save", {"id": pid, "mtime": p["mtime"], "body": "stale"})
        self.assertEqual(code, 409)
        self.assertEqual(r["current"]["body"], "Edited")
        code, r = self.call("/api/post/status", {"id": pid, "to": "scheduled", "at": dt.date.today().isoformat() + "T18:00"})
        self.assertEqual(r["post"]["status"], "scheduled")
        code, cal = self.call("/api/calendar")
        self.assertIn(pid, [x["id"] for x in cal["posts"]])
        self.assertEqual(cal["sessions"].get(dt.date.today().isoformat()), 1)
        code, r = self.call("/api/post/adapt", {"id": pid, "format": "linkedin"})
        self.assertEqual(r["post"]["format"], "linkedin")
        self.assertEqual(self.call("/api/post?id=nope")[0], 404)

    def test_new_post_from_session_and_timeline(self):
        code, tl = self.call("/api/timeline")
        s = tl["sessions"][0]
        self.assertEqual(s["title"], "Fix Stripe webhook retries")
        code, det = self.call(f"/api/session?ref={quote(s['ref'])}")
        self.assertIn("doubled charges", det["summary"])
        shot = det["shots"][0]["path"]
        code, r = self.call("/api/post/new", {"title": "Retries", "format": "x-short", "session": s["ref"],
                                               "attach": [shot, "/etc/passwd"]})
        self.assertEqual(code, 200)
        code, p = self.call(f"/api/post?id={quote(r['post']['id'])}")
        self.assertEqual(p["session_info"]["title"], "Fix Stripe webhook retries")
        self.assertEqual([i["name"] for i in p["images"]], ["agent-checkout.png"])   # /etc/passwd dropped
        code, tl = self.call("/api/timeline")
        self.assertEqual(tl["sessions"][0]["posts"][0]["title"], "Retries")

    def test_media_and_file_safety(self):
        code, m = self.call("/api/media")
        names = {i["name"] for i in m["items"]}
        self.assertEqual(names, {"agent-checkout.png", "abc-terminal.png"})
        cap = next(i for i in m["items"] if i["name"] == "abc-terminal.png")
        self.assertEqual(cap["used_by"][0]["title"], "CI lives in UTC")
        code, raw = self.call(f"/api/file?path={quote(cap['path'])}")
        self.assertEqual(code, 200)
        self.assertTrue(raw.startswith(b"\x89PNG"))
        outside = self.tmp / "secret.png"
        outside.write_bytes(PNG)
        for bad in (str(outside), str(self.home / "config.json"), str(self.home / ".." / "secret.png"), "/etc/hosts"):
            self.assertEqual(self.call(f"/api/file?path={quote(bad)}")[0], 404, bad)
        code, r = self.call("/api/post/attach", {"id": next(p["id"] for p in postindex.all_posts() if p["title"].startswith("Pricing")),
                                                 "image": cap["path"]})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/post/attach", {"id": r["post"]["id"], "image": str(outside)})[0], 400)

    def test_projects_and_today_needs(self):
        code, d = self.call("/api/projects")
        self.assertEqual({p["key"] for p in d["projects"]}, {"shop", "client"})
        self.assertEqual(self.call("/api/project", {"key": "client", "status": "content"})[0], 200)
        self.assertEqual(self.call("/api/project", {"key": "client", "status": "rm -rf"})[0], 400)
        code, t = self.call("/api/today")
        self.assertEqual([p["title"] for p in t["needs"]["to_schedule"]], ["CI lives in UTC"])
        self.assertIn("update", t)


class Updates(Base):
    def fake_get(self, release=None, pyproject='version = "9.9.9"'):
        def get(url, timeout=10):
            if "api.github.com" in url:
                if release is None:
                    raise OSError("404")
                return json.dumps(release).encode()
            return pyproject.encode()
        return get

    def test_versions(self):
        self.assertTrue(updates.newer("0.10.0", "0.9.9"))
        self.assertFalse(updates.newer("v0.3.0", "0.3.0"))
        self.assertTrue(updates.newer("1.0", "0.99.1"))

    def test_release_then_pyproject(self):
        r = updates.fetch_latest(self.fake_get({"tag_name": "v9.1.0", "body": "Bip can snap boards", "html_url": "u"}))
        self.assertEqual((r["version"], r["notes"], r["ref"]), ("9.1.0", "Bip can snap boards", "v9.1.0"))
        r = updates.fetch_latest(self.fake_get(None))
        self.assertEqual((r["version"], r["ref"]), ("9.9.9", "main"))

    def test_weekly_check_notifies_once(self):
        said = []
        self.assertTrue(updates.due())
        u = updates.check(self.fake_get({"tag_name": "v9.1.0", "body": "x"}), notify_fn=said.append)
        self.assertTrue(u["available"])
        self.assertFalse(updates.due())
        self.assertTrue(updates.due(dt.datetime.now() + dt.timedelta(days=8)))
        updates.check(self.fake_get({"tag_name": "v9.1.0", "body": "x"}), notify_fn=said.append)
        self.assertEqual(len(said), 1, "one notification per new version")

    def test_offline_check_is_quiet(self):
        def down(url, timeout=10):
            raise OSError("offline")
        u = updates.check(down)
        self.assertFalse(u["available"])
        self.assertIn("offline", u["error"])

    def test_apply_runs_installer_then_setup(self):
        updates.check(self.fake_get({"tag_name": "v9.1.0", "body": ""}))
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        orig = updates.install_method
        updates.install_method = lambda: "pip"
        try:
            r = updates.apply(run=run)
        finally:
            updates.install_method = orig
        self.assertTrue(r["ok"])
        self.assertIn("git+https://github.com/chetanya1998/build-in-public@v9.1.0", " ".join(calls[0]))
        self.assertEqual(calls[1][-2:], ["setup", "--yes"])
        # data folder untouched
        self.assertTrue((self.home / "projects.json").exists())

    def test_apply_from_checkout_says_git_pull(self):
        orig = updates.install_method
        updates.install_method = lambda: "source"
        try:
            self.assertIn("git pull", updates.apply(run=lambda *a, **k: None)["message"])
        finally:
            updates.install_method = orig

    def test_failed_install_reports_why(self):
        updates.check(self.fake_get({"tag_name": "v9.1.0", "body": ""}))
        orig = updates.install_method
        updates.install_method = lambda: "pip"
        try:
            r = updates.apply(run=lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="", stderr="network unreachable"))
        finally:
            updates.install_method = orig
        self.assertFalse(r["ok"])
        self.assertIn("network unreachable", r["message"])


if __name__ == "__main__":
    unittest.main()
