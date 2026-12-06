"""Viral trends: patterns, outlines, topics, the extension's save message and the dashboard API.
    python -m unittest tests.test_global_trends -v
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
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from buildinpublic import cli, viral  # noqa: E402
from buildinpublic.app import server  # noqa: E402
from buildinpublic.ideas import host  # noqa: E402

THREAD = """I lost $4,000 in one night because of a webhook.

Stripe retried a request after 30 seconds.
Our handler was slow.
It ran twice.

Here's what I changed:

1. One idempotency key per event
2. Respond in under 2 seconds
3. Do the slow work in a queue

What's the worst bug you've shipped?"""
LINKEDIN = """Unpopular opinion: you don't need a co-founder to launch.

I shipped 3 products alone this year. Here is what actually mattered.

#buildinpublic #indiehackers #saas"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["BIP_USER_HOME"] = str(self.tmp)
        os.environ["BUILDINPUBLIC_HOME"] = str(self.tmp / ".buildinpublic")
        os.environ["BIP_NO_GUI"] = "1"
        os.environ["BIP_NO_UPDATE_CHECK"] = "1"


class Patterns(Base):
    def test_analyze(self):
        p = viral.analyze(THREAD, "x")
        self.assertEqual(p["hook"], "confession")
        self.assertEqual(p["list_items"], 3)
        self.assertEqual(p["ending"], "question")
        self.assertGreaterEqual(p["paragraphs"], 4)
        q = viral.analyze(LINKEDIN, "linkedin")
        self.assertEqual((q["hook"], q["hashtags"]), ("contrarian", 3))
        self.assertEqual(viral.analyze("Stop building alone.\nWho else ships solo?\n#buildinpublic #saas", "x")["ending"], "question")
        self.assertEqual(viral.analyze("Today we launched Bip on Product Hunt!", "x")["hook"], "announcement")
        self.assertEqual(viral.analyze("Why do founders never post?", "x")["hook"], "question")

    def test_outline_never_copies_the_post(self):
        rec = viral.add(THREAD, "x", "https://x.com/someone/status/1", {"likes": "1.2K", "reposts": "340", "views": "2M"})
        self.assertIn("[", rec["outline"])
        for phrase in ("webhook", "Stripe", "idempotency", "$4,000", "queue"):
            self.assertNotIn(phrase, rec["outline"])
        self.assertEqual(rec["metrics"], {"likes": 1200, "reposts": 340, "views": 2000000})
        self.assertGreater(rec["engagement"], 1200)

    def test_add_dedupes_redacts_and_validates(self):
        a = viral.add(THREAD + "\nkey sk-ant-abcdefghijklmnopqrstuvwx", "x")
        self.assertNotIn("sk-ant", a["text"])
        self.assertEqual(viral.add(THREAD + "\nkey sk-ant-abcdefghijklmnopqrstuvwx", "x")["id"], a["id"])
        with self.assertRaises(ValueError):
            viral.add("too short")
        self.assertEqual(viral.add(LINKEDIN, url="https://www.linkedin.com/feed/update/1")["platform"], "linkedin")
        self.assertEqual(viral.add("A plain post that is long enough to learn from.", url="javascript:alert(1)")["url"], "")

    def test_top_patterns_best_first(self):
        viral.add(LINKEDIN, "linkedin", metrics={"likes": 50})
        viral.add(THREAD, "x", metrics={"likes": 900})
        top = viral.top_patterns()
        self.assertEqual(top[0]["platform"], "x")
        self.assertEqual([t["platform"] for t in viral.top_patterns("linkedin")], ["linkedin"])
        r = viral.update_metrics(top[1]["id"], {"likes": "5k"})
        self.assertEqual(viral.top_patterns()[0]["id"], r["id"])
        self.assertTrue(viral.remove(r["id"]))
        self.assertFalse(viral.remove("../../config"))

    def test_counts(self):
        for raw, n in [("1.2K", 1200), ("3,400", 3400), ("2M", 2000000), (57, 57), ("", 0), ("n/a", 0)]:
            self.assertEqual(viral.parse_count(raw), n)


class Topics(Base):
    def test_refresh_and_gist(self):
        fake = {"Hacker News": lambda q: [{"title": f"{q} is booming", "url": f"https://hn/{q}", "source": "Hacker News",
                                           "meta": "300 points", "engagement": 300}],
                "Broken": lambda q: (_ for _ in ()).throw(OSError("offline"))}
        t = viral.refresh_topics(fake)
        self.assertTrue(t["items"])
        self.assertTrue(any("offline" in e for e in t["errors"]))
        self.assertIsNone(viral.maybe_refresh(), "once a day")
        viral.add(THREAD, "x", metrics={"likes": 900})
        lines = "\n".join(viral.gist_section())
        self.assertIn("Patterns that went viral", lines)
        self.assertIn("Trending in your topics today", lines)


class Extension(Base):
    def test_save_message_from_social_sites_only(self):
        r = host.handle({"type": "trend", "site": "x.com", "text": THREAD, "url": "https://x.com/a/status/9",
                         "metrics": {"likes": 12}})
        self.assertTrue(r["ok"])
        self.assertEqual(viral.saved()[0]["source"], "saved")
        for site in ("mail.google.com", "example.com", "claude.ai"):
            self.assertFalse(host.handle({"type": "trend", "site": site, "text": THREAD})["ok"], site)
        self.assertFalse(host.handle({"type": "trend", "site": "x.com", "text": "hi"})["ok"])

    def test_menu_only_on_social_sites(self):
        bg = (Path(viral.__file__).parent / "ideas" / "extension" / "background.js").read_text(encoding="utf-8")
        self.assertIn('documentUrlPatterns: TREND_PAGES', bg)
        self.assertNotIn(".value", bg.split("function grabPost")[1].split("function showSaved")[0])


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
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def test_paste_list_metrics_remove(self):
        code, r = self.call("/api/trends/add", {"text": THREAD, "platform": "x", "metrics": {"likes": "2k"}})
        self.assertEqual(code, 200)
        tid = r["trend"]["id"]
        self.assertEqual(self.call("/api/trends/add", {"text": "short"})[0], 400)
        code, d = self.call("/api/trends")
        self.assertEqual(d["saved"][0]["id"], tid)
        self.assertEqual(d["patterns"][0]["id"], tid)
        code, r = self.call("/api/trends/metrics", {"id": tid, "metrics": {"views": "1M"}})
        self.assertEqual(r["trend"]["metrics"]["views"], 1000000)
        code, r = self.call("/api/post/new", {"title": "My story", "body": d["patterns"][0]["outline"], "trend": "https://hn/x"})
        self.assertEqual(code, 200)
        self.assertTrue(self.call("/api/trends/remove", {"id": tid})[1]["ok"])

    def test_cli(self):
        with redirect_stdout(io.StringIO()) as out:
            cli.main(["trend", "add", LINKEDIN, "--platform", "linkedin", "--likes", "300"])
            cli.main(["trend", "list"])
        self.assertIn("Contrarian hook", out.getvalue())
        self.assertIn("Outline for your own story", out.getvalue())


if __name__ == "__main__":
    unittest.main()
