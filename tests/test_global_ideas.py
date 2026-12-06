"""Think in Public (Beta): consent, the site allowlist, the native messaging host and
its install. Standard library only, so it also runs on Windows:
    python -m unittest tests.test_global_ideas -v
"""
import base64
import datetime as dt
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from buildinpublic import cli  # noqa: E402
from buildinpublic.core import os_name, set_config_value  # noqa: E402
from buildinpublic.ideas import host, install, store  # noqa: E402

CHAT = "a1b2c3d4-0000-4000-8000-1234567890ab"
MSGS = [
    {"role": "user", "text": "How should I price a dev tool? My key is sk-ant-abcdefghijklmnopqrstuv"},
    {"role": "assistant", "text": "Usage-based pricing works when cost scales with value. Email me at a@b.co"},
]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["BIP_USER_HOME"] = str(self.tmp)
        os.environ["BUILDINPUBLIC_HOME"] = str(self.tmp / ".buildinpublic")
        os.environ["BIP_NO_GUI"] = "1"

    def enable(self):
        set_config_value("ideas.enabled", "true")


class Consent(Base):
    def test_off_by_default_reads_nothing(self):
        self.assertEqual(store.decide("claude.ai", CHAT), "skip")
        self.assertFalse(store.save_chat("claude.ai", CHAT, "t", "", MSGS)["saved"])

    def test_asks_then_keeps_only_after_yes(self):
        self.enable()
        self.assertEqual(store.decide("claude.ai", CHAT), "ask")
        self.assertFalse(store.save_chat("claude.ai", CHAT, "t", "", MSGS)["saved"])
        self.assertEqual(store.answer("claude.ai", CHAT, "yes"), "capture")
        self.assertTrue(store.save_chat("claude.ai", CHAT, "Pricing", f"https://claude.ai/chat/{CHAT}", MSGS)["saved"])

    def test_no_forgets_and_never_keeps(self):
        self.enable()
        store.answer("chatgpt.com", CHAT, "yes")
        store.save_chat("chatgpt.com", CHAT, "t", "", MSGS)
        store.answer("chatgpt.com", CHAT, "no")
        self.assertFalse(store.chat_path("chatgpt.com", CHAT).exists())
        self.assertFalse(store.save_chat("chatgpt.com", CHAT, "t", "", MSGS)["saved"])

    def test_site_always_and_never(self):
        self.enable()
        store.answer("claude.ai", CHAT, "always")
        self.assertEqual(store.decide("claude.ai", "another-chat-id"), "capture")
        self.assertEqual(store.decide("chatgpt.com", "another-chat-id"), "ask")
        store.answer("claude.ai", CHAT, "never")
        self.assertEqual(store.decide("claude.ai", "another-chat-id"), "skip")

    def test_paused_and_temporary_chats_are_skipped(self):
        self.enable()
        store.answer("claude.ai", CHAT, "yes")
        self.assertEqual(store.decide("claude.ai", CHAT, temporary=True), "skip")
        store.set_paused(True)
        self.assertEqual(store.decide("claude.ai", CHAT), "skip")
        store.set_paused(False)
        self.assertEqual(store.decide("claude.ai", CHAT), "capture")

    def test_only_allowed_sites(self):
        self.enable()
        for site in ("gemini.google.com", "mail.google.com", "claude.ai.evil.com", ""):
            self.assertEqual(store.decide(site, CHAT), "skip")
            with self.assertRaises(ValueError):
                store.answer(site, CHAT, "yes")
        set_config_value("ideas.sites", '["claude.ai"]')
        self.assertEqual(store.decide("chatgpt.com", CHAT), "skip")
        self.assertEqual(store.decide("chat.openai.com", CHAT), "skip")

    def test_bad_chat_ids_rejected(self):
        self.enable()
        for bad in ("../../etc", "a/b", "x" * 200, "abc"):
            self.assertEqual(store.decide("claude.ai", bad), "skip")


class Storage(Base):
    def setUp(self):
        super().setUp()
        self.enable()
        store.answer("claude.ai", CHAT, "yes")

    def test_redacted_and_clean_url(self):
        store.save_chat("claude.ai", CHAT, "Pricing", f"https://claude.ai/chat/{CHAT}?token=secret#x", MSGS)
        rec = json.loads(store.chat_path("claude.ai", CHAT).read_text(encoding="utf-8"))
        text = json.dumps(rec)
        self.assertNotIn("sk-ant-", text)
        self.assertNotIn("a@b.co", text)
        self.assertEqual(rec["url"], f"https://claude.ai/chat/{CHAT}")
        self.assertEqual(rec["app"], "Claude")
        # a URL on another host is never stored
        store.save_chat("claude.ai", CHAT, "Pricing", "https://evil.com/chat/" + CHAT, MSGS + MSGS)
        self.assertEqual(json.loads(store.chat_path("claude.ai", CHAT).read_text(encoding="utf-8"))["url"], "https://claude.ai/")

    def test_unchanged_snapshot_not_rewritten(self):
        self.assertTrue(store.save_chat("claude.ai", CHAT, "t", "", MSGS)["saved"])
        self.assertEqual(store.save_chat("claude.ai", CHAT, "t", "", MSGS)["reason"], "unchanged")

    def test_only_user_and_assistant_messages(self):
        store.save_chat("claude.ai", CHAT, "t", "", [{"role": "system", "text": "x"}, "junk",
                                                     {"role": "user", "text": "  "}, MSGS[0]])
        rec = json.loads(store.chat_path("claude.ai", CHAT).read_text(encoding="utf-8"))
        self.assertEqual([m["role"] for m in rec["messages"]], ["user"])

    def test_prune_keeps_chats_not_yet_distilled(self):
        store.save_chat("claude.ai", CHAT, "t", "", MSGS)
        later = dt.datetime.now().astimezone() + dt.timedelta(days=30)
        self.assertEqual(store.prune(later), 0)
        p = store.chat_path("claude.ai", CHAT)
        rec = json.loads(p.read_text(encoding="utf-8"))
        rec["distilled"] = True
        p.write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(store.prune(later), 1)


def frame(obj) -> bytes:
    data = json.dumps(obj).encode()
    return struct.pack("<I", len(data)) + data


def unframe(raw: bytes) -> list:
    out, i = [], 0
    while i < len(raw):
        (n,) = struct.unpack("<I", raw[i:i + 4])
        out.append(json.loads(raw[i + 4:i + 4 + n]))
        i += 4 + n
    return out


class Host(Base):
    ORIGIN = f"chrome-extension://{host.EXTENSION_IDS[0]}/"

    def run_host(self, msgs, argv=None):
        out = io.BytesIO()
        code = host.run(argv if argv is not None else [self.ORIGIN], io.BytesIO(b"".join(map(frame, msgs))), out)
        return code, unframe(out.getvalue())

    def test_round_trip(self):
        self.enable()
        code, replies = self.run_host([
            {"type": "hello"},
            {"type": "check", "site": "claude.ai", "chat": CHAT},
            {"type": "answer", "site": "claude.ai", "chat": CHAT, "choice": "yes"},
            {"type": "chat", "site": "claude.ai", "chat": CHAT, "title": "Pricing",
             "url": f"https://claude.ai/chat/{CHAT}", "messages": MSGS},
        ])
        self.assertEqual(code, 0)
        self.assertTrue(replies[0]["enabled"])
        self.assertEqual(replies[1]["decision"], "ask")
        self.assertEqual(replies[2]["decision"], "capture")
        self.assertTrue(replies[3]["saved"])

    def test_unknown_caller_refused(self):
        code, replies = self.run_host([{"type": "hello"}], argv=["chrome-extension://someoneelse/"])
        self.assertEqual(code, 1)
        self.assertEqual(replies[0]["error"], "unknown caller")

    def test_other_sites_refused(self):
        self.enable()
        _, replies = self.run_host([{"type": "chat", "site": "mail.google.com", "chat": CHAT, "messages": MSGS}])
        self.assertEqual(replies[0]["error"], "site not allowed")

    def test_bad_input_does_not_crash(self):
        out = io.BytesIO()
        bad = struct.pack("<I", 5) + b"nope!"
        host.run([self.ORIGIN], io.BytesIO(bad + frame({"type": "hello"})), out)
        replies = unframe(out.getvalue())
        self.assertFalse(replies[0]["ok"])
        self.assertTrue(replies[1]["ok"])

    def test_cli_hands_browser_arguments_to_host(self):
        # Windows Chrome adds --parent-window=0; argparse must not see it.
        old_in, old_out = sys.stdin, sys.stdout
        with self.assertRaises(SystemExit) as e:
            sys.stdin = io.TextIOWrapper(io.BytesIO(b""))
            sys.stdout = io.TextIOWrapper(io.BytesIO())
            try:
                cli.main(["ideas", "host", self.ORIGIN, "--parent-window=0"])
            finally:
                sys.stdin, sys.stdout = old_in, old_out
        self.assertEqual(e.exception.code, 0)


class Extension(unittest.TestCase):
    def setUp(self):
        self.dir = install.extension_dir()
        self.manifest = json.loads((self.dir / "manifest.json").read_text(encoding="utf-8"))

    def test_runs_only_on_chat_sites_unless_the_user_allows_more(self):
        m = self.manifest
        # No site is granted up front except the two chat sites' content scripts;
        # anything else needs the browser's own permission prompt (optional permissions).
        self.assertNotIn("host_permissions", m)
        self.assertEqual(set(m["permissions"]), {"nativeMessaging", "scripting", "activeTab", "contextMenus"})
        self.assertEqual(m["optional_host_permissions"], ["https://*/*"])
        allowed = {"https://claude.ai/*", "https://chatgpt.com/*", "https://chat.openai.com/*"}
        for cs in m["content_scripts"]:
            self.assertEqual(set(cs["matches"]), allowed)
        self.assertNotIn("web_accessible_resources", m)   # pages can't detect or load extension files
        self.assertNotIn("<all_urls>", json.dumps(m))
        for p in ("tabs", "history", "cookies", "webRequest", "clipboardRead", "debugger"):
            self.assertNotIn(p, m["permissions"])

    def test_never_reads_keys_or_form_fields(self):
        content = (self.dir / "content.js").read_text(encoding="utf-8")
        sites = (self.dir / "sites.js").read_text(encoding="utf-8")
        for src in (content, sites):
            self.assertNotRegex(src, r"\.value\b", "reads a form field's value")
            self.assertNotRegex(src, r"\b(e|ev|event)\.(key|code|keyCode|which)\b", "reads which key was pressed")
            self.assertNotIn("clipboard", src)
        for sel in ("input", "textarea", "contenteditable", 'type="password"', "autocomplete*=\"cc-"):
            self.assertIn(sel, sites)

    def test_key_gives_the_id_the_host_trusts(self):
        der = base64.b64decode(self.manifest["key"])
        h = hashlib.sha256(der).hexdigest()[:32]
        self.assertIn("".join(chr(ord("a") + int(c, 16)) for c in h), host.EXTENSION_IDS)

    def test_files_present(self):
        for f in ("background.js", "content.js", "sites.js", "bipimg.js", "popup.html", "popup.js",
                  "img/icon-128.png", "img/bip-thinking.png", "img/bip-notebook.png"):
            self.assertTrue((self.dir / f).exists(), f)


@unittest.skipIf(os_name() == "windows", "Windows uses the registry; checked by hand")
class Install(Base):
    def test_connect_writes_manifest_only_for_installed_browsers(self):
        chrome = install._browser_dirs()["Chrome"]
        chrome.mkdir(parents=True)
        with redirect_stdout(io.StringIO()) as out:
            cli.main(["ideas", "connect"])
        self.assertIn("Chrome", out.getvalue())
        m = json.loads((chrome / "NativeMessagingHosts" / f"{host.HOST_NAME}.json").read_text(encoding="utf-8"))
        self.assertEqual(m["allowed_origins"], [f"chrome-extension://{host.EXTENSION_IDS[0]}/"])
        self.assertTrue(os.access(m["path"], os.X_OK))
        self.assertFalse((install._browser_dirs()["Brave"] / "NativeMessagingHosts").exists())
        self.assertTrue(store.settings()["enabled"])
        self.assertEqual(install.connected(), ["Chrome"])
        with redirect_stdout(io.StringIO()):
            cli.main(["ideas", "disconnect"])
        self.assertEqual(install.connected(), [])
        self.assertFalse(store.settings()["enabled"])

    def test_launcher_really_runs_the_host(self):
        import subprocess
        install._browser_dirs()["Chrome"].mkdir(parents=True)
        with redirect_stdout(io.StringIO()):
            cli.main(["ideas", "connect"])
        launcher = install._launcher()
        r = subprocess.run([str(launcher), f"chrome-extension://{host.EXTENSION_IDS[0]}/"],
                           input=frame({"type": "hello"}), capture_output=True, timeout=30,
                           env={**os.environ})
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertTrue(unframe(r.stdout)[0]["enabled"])


class Commands(Base):
    def test_list_show_forget(self):
        self.enable()
        store.answer("claude.ai", CHAT, "yes")
        store.save_chat("claude.ai", CHAT, "Pricing a dev tool", "", MSGS)
        with redirect_stdout(io.StringIO()) as out:
            cli.main(["ideas", "list"])
            cli.main(["ideas", "show", CHAT[:8]])
            cli.main(["ideas", "forget", CHAT[:8]])
            cli.main(["ideas", "status"])
        text = out.getvalue()
        self.assertIn("Pricing a dev tool", text)
        self.assertIn("Usage-based pricing", text)
        self.assertIn("Chats kept: 0", text)
        self.assertEqual(store.decide("claude.ai", CHAT), "skip")


if __name__ == "__main__":
    unittest.main()
