"""`buildinpublic agent-auth` (the CLI, on every OS): never stores Claude sign-in tokens, deletes one an
earlier version saved, and passes your own Anthropic API key to scheduled agent runs.
On Windows it also saves, reads and removes a real key in the DPAPI store."""
import datetime as dt
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

TOKEN = "sk-ant-oat01-" + "T" * 40
KEY = "sk-ant-api03-" + "K" * 40


class StopAfterAgent(Exception):
    pass


def stop():
    raise StopAfterAgent


class CliAuth(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.patch = mock.patch.dict(os.environ, {"BUILDINPUBLIC_HOME": str(self.tmp / "bip"),
                                                  "BIP_USER_HOME": str(self.tmp)})
        self.patch.start()
        from buildinpublic import agent_auth as cli_auth, notify
        self.auth = cli_auth
        self.secrets = {}
        self.mocks = [mock.patch.object(notify, "set_secret", lambda n, v: self.secrets.__setitem__(n, v) or "test store"),
                      mock.patch.object(notify, "get_secret", lambda n: self.secrets.get(n)),
                      mock.patch.object(cli_auth, "_delete_secret", lambda k: self.secrets.pop(f"agent-{k}", None))]
        for m in self.mocks:
            m.start()

    def tearDown(self):
        for m in self.mocks:
            m.stop()
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_refuses_claude_tokens(self):
        for kind, value in (("claude-token", TOKEN), ("anthropic-key", TOKEN)):
            with self.assertRaises(SystemExit) as e:
                self.auth.set_token(kind, value)
            self.assertIn("doesn't store Claude sign-in tokens", str(e.exception))
        self.assertEqual(self.secrets, {})

    def test_deletes_a_token_an_earlier_version_saved(self):
        self.secrets["agent-claude-token"] = TOKEN
        self.auth._meta_file().parent.mkdir(parents=True, exist_ok=True)
        self.auth._meta_file().write_text('{"kind": "claude-token", "store": "Keychain", "saved": "2026-01-01"}', encoding="utf-8")
        env = self.auth.agent_env({})
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", env)
        self.assertNotIn("agent-claude-token", self.secrets)
        self.assertFalse(self.auth._meta_file().exists())
        self.assertFalse(self.auth.forget_claude_token(), "only once")

    def test_api_key_reaches_drafts(self):
        self.assertIn("own sign-in", " ".join(self.auth.status()))
        self.assertEqual(self.auth.set_token("anthropic-key", KEY), "test store")
        self.assertEqual(self.auth.agent_env({})["ANTHROPIC_API_KEY"], KEY)
        from buildinpublic import brief
        seen = {}
        with mock.patch.object(brief, "_agent_cmd", return_value=["claude", "-p", "{prompt}"]), \
             mock.patch.object(brief.subprocess, "run", side_effect=lambda *a, **k: seen.update(k.get("env") or {}) or stop()):
            with self.assertRaises(StopAfterAgent):  # only the agent call matters here
                brief.write_drafts(dt.date.today(), [{"dir": str(self.tmp), "project_name": "app"}], {})
        self.assertEqual(seen.get("ANTHROPIC_API_KEY"), KEY)
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", seen)


@unittest.skipUnless(sys.platform == "win32", "Windows secret store")
class WindowsStore(unittest.TestCase):
    def test_real_round_trip(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {"BUILDINPUBLIC_HOME": str(tmp / "bip"), "BIP_USER_HOME": str(tmp)}):
            from buildinpublic import agent_auth, notify
            # a throwaway service name, so a developer's real saved key is never touched
            with mock.patch.object(notify, "SERVICE", "build-in-public-test"):
                where = agent_auth.set_token("anthropic-key", KEY)
                self.addCleanup(agent_auth.remove)
                self.assertTrue(where)
                self.assertEqual(agent_auth.agent_env({})["ANTHROPIC_API_KEY"], KEY)
                agent_auth.remove()
                self.assertNotIn("ANTHROPIC_API_KEY", agent_auth.agent_env({}))


if __name__ == "__main__":
    unittest.main()
