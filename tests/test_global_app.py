"""The Build in Public app (dashboard + Bip) and Think in Public's extra sites.
Standard library only, so it also runs on Windows:
    python -m unittest tests.test_global_app -v
"""
import base64
import datetime as dt
import io
import json
import os
import plistlib
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from buildinpublic import cli  # noqa: E402
from buildinpublic.app import idle, launcher, server, shortcut  # noqa: E402
from buildinpublic.core import os_name, set_config_value, state, save_state  # noqa: E402
from buildinpublic.ideas import host, store  # noqa: E402

PNG = "data:image/png;base64," + base64.b64encode(
    b"\x89PNG\r\n\x1a\n" + bytes.fromhex("0000000d49484452000000010000000108060000001f15c489") + b"\x00" * 20).decode()
PAGE = "p-abc123xyz"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["BIP_USER_HOME"] = str(self.tmp)
        os.environ["BUILDINPUBLIC_HOME"] = str(self.tmp / ".buildinpublic")
        os.environ["BIP_NO_GUI"] = "1"
        os.environ["APPDATA"] = str(self.tmp / "AppData" / "Roaming")
        set_config_value("ideas.enabled", "true")


class Sites(Base):
    def test_presets_and_custom_sites(self):
        self.assertFalse(store.site_allowed("excalidraw.com"))
        store.set_site("excalidraw.com", True)
        self.assertTrue(store.site_allowed("excalidraw.com"))
        self.assertEqual(store.site_info("excalidraw.com")["kind"], "board")
        r = store.set_site("https://app.mural.co/t/team/m/board123?x=1", True, kind="board")
        self.assertEqual(r["host"], "app.mural.co")
        self.assertTrue(store.site_allowed("app.mural.co"))
        self.assertTrue(any(s["host"] == "app.mural.co" and s["custom"] for s in store.sites()))
        store.set_site("app.mural.co", False)
        self.assertFalse(store.site_allowed("app.mural.co"))
        self.assertFalse(any(s["host"] == "app.mural.co" for s in store.sites()))

    def test_sensitive_sites_can_never_be_added(self):
        for bad in ("accounts.google.com", "mail.google.com", "login.microsoftonline.com", "www.paypal.com",
                    "chase.com", "online.mybank.com", "vault.bitwarden.com", "my.1password.com",
                    "irs.gov", "console.aws.amazon.com", "dashboard.stripe.com"):
            with self.assertRaises(ValueError, msg=bad):
                store.set_site(bad, True)
            self.assertFalse(store.site_allowed(bad))

    def test_rubbish_hosts_rejected(self):
        for bad in ("", "localhost", "not a url", "javascript:alert(1)", "a" * 300 + ".com", "x.y/../z"):
            with self.assertRaises(ValueError):
                store.set_site(bad, True)

    def test_steps_away_on_sign_in_and_payment_pages(self):
        store.set_site("miro.com", True)
        self.assertEqual(store.decide("miro.com", PAGE, url="https://miro.com/app/board/x/"), "ask")
        for path in ("/login", "/signin/", "/oauth/callback", "/checkout", "/settings/billing", "/password/reset"):
            self.assertEqual(store.decide("miro.com", PAGE, url="https://miro.com" + path), "skip", path)

    def test_board_text_and_snapshot(self):
        store.set_site("excalidraw.com", True)
        store.answer("excalidraw.com", PAGE, "yes")
        r = store.save_chat("excalidraw.com", PAGE, "Pricing map", "https://excalidraw.com/#room=abc,SECRETKEY",
                            [{"role": "page", "text": "Free core\nPaid automation"}, {"role": "user", "text": "nope"}])
        self.assertTrue(r["saved"])
        rec = json.loads(store.chat_path("excalidraw.com", PAGE).read_text(encoding="utf-8"))
        self.assertEqual([m["role"] for m in rec["messages"]], ["page"])
        self.assertEqual(rec["url"], "https://excalidraw.com/")       # the room key never stored
        self.assertNotIn("SECRETKEY", json.dumps(rec))
        s = store.save_snapshot("excalidraw.com", PAGE, "Pricing map", "https://excalidraw.com/", PNG)
        self.assertTrue(s["saved"])
        self.assertTrue((store.ideas_home() / s["image"]).exists())
        self.assertFalse(store.save_snapshot("excalidraw.com", PAGE, "", "", "data:image/png;base64,AAAA")["saved"])
        self.assertFalse(store.save_snapshot("excalidraw.com", PAGE, "", "", "data:text/html;base64,PGI+")["saved"])
        store.forget("excalidraw.com", PAGE)
        self.assertFalse((store.ideas_home() / s["image"]).exists())

    def test_snapshot_refused_when_paused_or_not_allowed(self):
        self.assertFalse(store.save_snapshot("miro.com", PAGE, "", "", PNG)["saved"])
        store.set_site("miro.com", True)
        store.set_paused(True)
        self.assertFalse(store.save_snapshot("miro.com", PAGE, "", "", PNG)["saved"])

    def test_host_messages_for_sites(self):
        r = host.handle({"type": "allow_site", "host": "excalidraw.com", "kind": "board"})
        self.assertTrue(r["ok"])
        self.assertIn("excalidraw.com", [s["host"] for s in r["sites"]])
        self.assertFalse(host.handle({"type": "allow_site", "host": "accounts.google.com"})["ok"])
        st = host.handle({"type": "site_status", "host": "https://mail.google.com/mail/u/0"})
        self.assertTrue(st["blocked"])
        r = host.handle({"type": "check", "site": "excalidraw.com", "chat": PAGE, "url": "https://excalidraw.com/"})
        self.assertEqual((r["decision"], r["kind"]), ("ask", "board"))
        r = host.handle({"type": "snap", "site": "excalidraw.com", "chat": PAGE, "url": "https://excalidraw.com/", "png": PNG})
        self.assertTrue(r["saved"])
        self.assertEqual(host.handle({"type": "check", "site": "excalidraw.com", "chat": PAGE})["decision"], "capture")

    def test_notes_are_redacted(self):
        store.add_note("idea: usage pricing; my key is sk-ant-abcdefghijklmnopqrstuv")
        self.assertNotIn("sk-ant", json.dumps(store.notes()))
        with self.assertRaises(ValueError):
            store.add_note("   ")


class Idle(Base):
    CFG = {"idle_ask_minutes": 60, "quiet_hours": "22:00-08:00"}

    def test_rules(self):
        noon = dt.datetime(2026, 12, 7, 12, 0)
        started = noon - dt.timedelta(hours=3)
        ask = lambda **k: idle.should_ask(k.get("now", noon), k.get("last"), k.get("started", started),  # noqa: E731
                                          k.get("idle_s", 10), k.get("cfg", self.CFG), k.get("st", {}))
        self.assertTrue(ask(last=noon - dt.timedelta(hours=2)))
        self.assertFalse(ask(last=noon - dt.timedelta(minutes=20)), "something was kept recently")
        self.assertFalse(ask(last=None, started=noon - dt.timedelta(minutes=5)), "app just started")
        self.assertFalse(ask(last=None, idle_s=900), "you're away from the computer")
        self.assertFalse(ask(last=None, now=dt.datetime(2026, 12, 7, 23, 30)), "quiet hours")
        self.assertFalse(ask(last=None, now=dt.datetime(2026, 12, 7, 6, 30)), "quiet hours past midnight")
        self.assertFalse(ask(last=None, cfg={"idle_ask_minutes": 0}), "switched off")
        self.assertFalse(ask(last=None, st={"record_asked_at": (noon - dt.timedelta(minutes=10)).isoformat()}))
        self.assertFalse(ask(last=None, st={"record_snooze_until": (noon + dt.timedelta(hours=1)).isoformat()}))
        self.assertTrue(ask(last=None, idle_s=None), "unknown idle time still asks")

    def test_check_sets_pending_and_notifies(self):
        from unittest import mock
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(idle, "system_idle_seconds", return_value=5).start()   # you're at the computer
        said = []
        started = dt.datetime.now() - dt.timedelta(hours=3)
        set_config_value("app.quiet_hours", '""')
        idle.check(started, now=dt.datetime.now(), notify_fn=said.append)
        self.assertTrue(state().get("record_pending"))
        self.assertEqual(len(said), 1)
        idle.check(started, now=dt.datetime.now(), notify_fn=said.append)
        self.assertEqual(len(said), 1, "asks once, then waits")
        idle.answered()
        self.assertFalse(state().get("record_pending"))


class Server(Base):
    def setUp(self):
        super().setUp()
        self.app = server.App(port=0, idle_check=False)
        self.t = threading.Thread(target=self.app.serve, daemon=True)
        self.t.start()
        self.base = f"http://127.0.0.1:{self.app.port}"

    def tearDown(self):
        self.app.stop()
        self.t.join(5)

    def call(self, path, body=None, token=True, headers=None):
        h = {"Content-Type": "application/json", **(headers or {})}
        if token:
            h["X-Bip-Token"] = self.app.token
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers=h, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_page_and_static_need_no_token(self):
        code, body = self.call("/", token=False)
        self.assertEqual(code, 200)
        self.assertIn(b"Build in Public", body)
        self.assertEqual(self.call("/static/img/bip-excited.png", token=False)[0], 200)
        self.assertEqual(self.call("/static/../server.py", token=False)[0], 404)

    def test_api_needs_token_and_right_host(self):
        self.assertEqual(self.call("/api/today", token=False)[0], 401)
        self.assertEqual(self.call("/api/note", {"text": "x"}, token=False)[0], 401)
        self.assertEqual(self.call("/api/today", headers={"Host": "evil.example:80"})[0], 403)
        # the token in the query is only good for GET (images), never for changes
        self.assertEqual(self.call(f"/api/note?t={self.app.token}", {"text": "x"}, token=False)[0], 401)

    def test_today_greets_then_reports(self):
        d = json.loads(self.call("/api/today")[1])
        self.assertTrue(d["first_visit"])
        self.assertEqual(d["mood"], "excited")
        self.assertIn("Bip", d["line"])
        code, _ = self.call("/api/note", {"text": "Free tier for indie hackers?"})
        self.assertEqual(code, 200)
        d = json.loads(self.call("/api/today")[1])
        self.assertFalse(d["first_visit"])
        self.assertEqual(d["stats"]["notes_today"], 1)
        self.assertIn("1 note", d["line"])

    def test_record_prompt_and_snooze(self):
        st = state(); st["app_greeted"] = "x"; st["record_pending"] = True; save_state(st)
        d = json.loads(self.call("/api/today")[1])
        self.assertTrue(d["ask_record"])
        self.assertEqual(d["mood"], "thinking")
        self.call("/api/record/later", {"minutes": 30})
        self.assertFalse(json.loads(self.call("/api/today")[1])["ask_record"])

    def test_sites_ideas_and_forget(self):
        code, body = self.call("/api/sites", {"host": "excalidraw.com", "on": True})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/sites", {"host": "mail.google.com", "on": True})[0], 400)
        store.answer("excalidraw.com", PAGE, "yes")
        store.save_chat("excalidraw.com", PAGE, "Map", "https://excalidraw.com/", [{"role": "page", "text": "hello"}])
        s = store.save_snapshot("excalidraw.com", PAGE, "Map", "https://excalidraw.com/", PNG)
        items = json.loads(self.call("/api/ideas?kind=board")[1])["items"]
        self.assertEqual([i["id"] for i in items], [PAGE])
        rec = json.loads(self.call(f"/api/idea?site=excalidraw.com&id={PAGE}")[1])
        self.assertEqual(rec["title"], "Map")
        img = self.call(f"/api/board-img?path={s['image']}&t={self.app.token}", token=False)
        self.assertEqual(img[0], 200)
        self.assertEqual(self.call("/api/board-img?path=../config.json")[0], 404)
        self.assertEqual(self.call("/api/idea?site=../../x&id=y")[0], 404)
        self.call("/api/idea/forget", {"site": "excalidraw.com", "id": PAGE})
        self.assertEqual(json.loads(self.call("/api/ideas")[1])["items"], [])

    def test_settings(self):
        code, body = self.call("/api/settings", {"idle_ask_minutes": 45, "quiet_hours": "23:00-07:00"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["idle_ask_minutes"], 45)
        self.assertEqual(self.call("/api/settings", {"quiet_hours": "late"})[0], 400)

    def test_single_instance(self):
        for _ in range(50):                 # serve() writes app.json as it starts
            if server.INFO().exists():
                break
            threading.Event().wait(0.05)
        info = launcher.running()
        self.assertEqual(info["port"], self.app.port)
        with redirect_stdout(io.StringIO()) as out:
            launcher.run(no_open=True)
        self.assertIn("already running", out.getvalue())

    def test_quit(self):
        self.assertEqual(self.call("/api/quit", {})[0], 200)
        self.t.join(5)
        self.assertFalse(self.t.is_alive())


class Shortcuts(Base):
    @unittest.skipUnless(os_name() == "mac", "macOS app bundle")
    def test_mac_app(self):
        with redirect_stdout(io.StringIO()):
            cli.main(["app", "install"])
        app = shortcut.mac_app_path()
        info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
        self.assertEqual(info["CFBundleIdentifier"], "com.buildinpublic.app")
        self.assertTrue(info["LSUIElement"])
        exe = app / "Contents" / "MacOS" / info["CFBundleExecutable"]
        self.assertTrue(os.access(exe, os.X_OK))
        self.assertIn("-m buildinpublic app", exe.read_text(encoding="utf-8"))
        self.assertTrue((app / "Contents" / "Resources" / "AppIcon.icns").exists())
        with redirect_stdout(io.StringIO()):
            cli.main(["app", "uninstall"])
        self.assertFalse(app.exists())

    @unittest.skipUnless(os_name() == "linux", "Linux desktop entry")
    def test_linux_entry(self):
        shortcut.install()
        text = shortcut.linux_desktop_path().read_text(encoding="utf-8")
        self.assertIn("Name=Build in Public", text)
        self.assertIn("-m buildinpublic app", text)

    @unittest.skipIf(os_name() == "windows", "Windows shortcuts are made with PowerShell; checked by hand")
    def test_start_at_login(self):
        self.assertFalse(shortcut.login_enabled())
        shortcut.set_login(True)
        self.assertTrue(shortcut.login_enabled())
        self.assertIn("--background", shortcut._login_path().read_text(encoding="utf-8", errors="ignore")
                      if os_name() != "mac" else str(plistlib.loads(shortcut._login_path().read_bytes())))
        shortcut.set_login(False)
        self.assertFalse(shortcut.login_enabled())

    def test_setup_adds_the_app(self):
        from buildinpublic import setup
        with redirect_stdout(io.StringIO()) as out:
            try:
                setup.run(yes=True)
            except SystemExit:
                pass
        self.assertIn("Adding the Build in Public app", out.getvalue())


if __name__ == "__main__":
    unittest.main()
