"""Your AI: finding the user's agents, testing them, opening their own sign-in, and the dashboard's
routes. Fake `claude` / `codex` programs on PATH stand in for the real ones.
    python -m unittest tests.test_global_agents -v
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from buildinpublic import agent_auth, agents, notify  # noqa: E402
from buildinpublic.app import server  # noqa: E402
from buildinpublic.core import state  # noqa: E402

KEY = "sk-ant-api03-" + "K" * 40
TOKEN = "sk-ant-oat01-" + "T" * 40


@unittest.skipIf(sys.platform == "win32", "fake agents are shell scripts")
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.secrets = {}
        patches = [mock.patch.dict(os.environ, {"BUILDINPUBLIC_HOME": str(self.tmp / "bip"), "BIP_USER_HOME": str(self.tmp),
                                                "BIP_NO_GUI": "1", "PATH": str(self.bin)}),
                   mock.patch.object(notify, "set_secret", lambda n, v: self.secrets.__setitem__(n, v) or "test store"),
                   mock.patch.object(notify, "get_secret", lambda n: self.secrets.get(n)),
                   mock.patch.object(agent_auth, "_delete_secret", lambda k: self.secrets.pop(f"agent-{k}", None))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake(self, name, body):
        f = self.bin / name
        f.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        f.chmod(0o755)


class Detect(Base):
    def test_overview_and_choice(self):
        self.fake("claude", 'case "$1" in --version) echo "2.1.0 (Claude Code)";; *) echo OK;; esac')
        o = agents.overview()
        rows = {a["key"]: a for a in o["agents"]}
        self.assertTrue(rows["claude"]["installed"])
        self.assertEqual(rows["claude"]["version"], "2.1.0 (Claude Code)")
        self.assertFalse(rows["codex"]["installed"])
        self.assertFalse(rows["antigravity"]["drafts"])
        self.fake("codex", 'echo "Error: spawn /usr/lib/node ENOENT" >&2; exit 1')
        rows = {a["key"]: a for a in agents.overview()["agents"]}
        self.assertEqual(rows["codex"]["version"], "")
        self.assertIn("didn't start", rows["codex"]["problem"])
        (self.bin / "codex").unlink()
        self.assertEqual((o["draft_agent"], o["writes_drafts"]), ("auto", "claude"))
        agents.choose("codex")
        self.assertIsNone(agents.resolved(), "codex isn't installed")
        agents.choose("none")
        self.assertIsNone(agents.resolved())
        with self.assertRaises(ValueError):
            agents.choose("rm -rf")

    def test_classify(self):
        cases = [(0, "OK", "ok"), (1, "Invalid API key · Please run /login", "signed_out"),
                 (1, "Failed to authenticate: OAuth session expired", "signed_out"),
                 (1, "You've hit your usage limit", "usage"), (2, "segfault", "error"), (0, "Bonjour", "error")]
        for code, out, want in cases:
            self.assertEqual(agents.classify(code, out)[0], want, out)
        crash = "Error: spawn /x/codex ENOENT\n    at ChildProcess._handle.onexit (node:internal)\n  code: 'ENOENT'\n}"
        self.assertIn("can't start", agents.classify(1, crash)[1])
        self.assertEqual(agents.classify(1, "Traceback\nValueError: bad config\n}")[1], "ValueError: bad config")


class Test(Base):
    def test_works_signed_out_and_missing(self):
        self.fake("claude", "echo OK")
        self.assertEqual(agents.test("claude")["status"], "ok")
        self.assertEqual(state()["agent_tests"]["claude"]["status"], "ok")
        self.fake("claude", 'echo "Please run /login" >&2; exit 1')
        r = agents.test("claude")
        self.assertEqual(r["status"], "signed_out")
        self.assertIn("Sign in", r["message"])
        self.assertEqual(agents.test("codex")["status"], "missing")
        with self.assertRaises(ValueError):
            agents.test("antigravity")

    def test_uses_your_api_key_never_a_token(self):
        agent_auth.set_token("anthropic-key", KEY)
        self.fake("claude", '[ "$ANTHROPIC_API_KEY" = "%s" ] && [ -z "$CLAUDE_CODE_OAUTH_TOKEN" ] && echo OK || exit 1' % KEY)
        self.assertEqual(agents.test("claude")["status"], "ok")


class SignIn(Base):
    def test_opens_the_tools_own_signin(self):
        self.fake("claude", "exit 0")
        r = agents.open_signin("claude")           # BIP_NO_GUI: no window, tells you the command
        self.assertEqual((r["opened"], r["command"]), (False, "claude"))
        opened = []
        with mock.patch.dict(os.environ, {"BIP_NO_GUI": ""}), mock.patch.object(agents, "_terminal_cmd", lambda argv: ["term"] + argv):
            r = agents.open_signin("claude", popen=lambda cmd, **k: opened.append(cmd))
        self.assertTrue(r["opened"])
        self.assertEqual(opened[0][1:], [str(self.bin / "claude")])
        self.assertFalse(agents.open_signin("codex")["opened"])

    def test_terminal_commands_quote_safely(self):
        with mock.patch.object(agents, "os_name", return_value="mac"):
            cmd = agents._terminal_cmd(['/Users/a b/claude"x'])
        self.assertEqual(cmd[0], "osascript")
        self.assertIn('\\"', cmd[2])


class Api(Base):
    def setUp(self):
        super().setUp()
        self.fake("claude", 'case "$1" in --version) echo 2.1.0;; *) echo OK;; esac')
        self.app = server.App(port=0, idle_check=False)
        self.t = threading.Thread(target=self.app.serve, daemon=True)
        self.t.start()
        self.addCleanup(lambda: (self.app.stop(), self.t.join(5)))

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.app.port}{path}",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Bip-Token": self.app.token, "Content-Type": "application/json"},
                                     method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def test_routes(self):
        code, o = self.call("/api/agents")
        self.assertEqual(o["writes_drafts"], "claude")
        code, r = self.call("/api/agents/test", {"agent": "claude"})
        self.assertEqual(r["status"], "ok")
        code, r = self.call("/api/agents/signin", {"agent": "claude"})
        self.assertEqual(r["command"], "claude")
        self.assertEqual(self.call("/api/agents/use", {"choice": "none"})[1]["writes_drafts"], None)
        code, t = self.call("/api/today")
        self.assertIsNone(t["ai"]["writes"])

    def test_key_route_refuses_claude_tokens(self):
        code, r = self.call("/api/agents/key", {"key": TOKEN})
        self.assertEqual(code, 400)
        self.assertIn("doesn't store Claude sign-in tokens", r["error"])
        self.assertEqual(self.secrets, {})
        code, r = self.call("/api/agents/key", {"key": KEY})
        self.assertEqual((code, r["saved"]), (200, True))
        self.assertTrue(self.call("/api/agents")[1]["api_key"]["saved"])
        self.call("/api/agents/key", {"remove": True})
        self.assertFalse(self.call("/api/agents")[1]["api_key"]["saved"])

    def test_old_token_is_reported_once_and_gone(self):
        self.secrets["agent-claude-token"] = TOKEN
        agent_auth._meta_file().parent.mkdir(parents=True, exist_ok=True)
        agent_auth._meta_file().write_text('{"kind": "claude-token"}', encoding="utf-8")
        self.assertTrue(self.call("/api/agents")[1]["forgot_claude_token"])
        self.assertFalse(self.call("/api/agents")[1]["forgot_claude_token"])
        self.assertNotIn("agent-claude-token", self.secrets)


if __name__ == "__main__":
    unittest.main()
