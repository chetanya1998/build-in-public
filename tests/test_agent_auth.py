"""How the nightly agent signs in: its own sign-in, or your own Anthropic API key, saved once, passed
to `claude`, never logged. Claude sign-in tokens are never stored, and one an earlier version saved is
deleted. Skill tests use the file store in a temp folder. Nothing here touches the real Keychain."""
import datetime as dt
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "build-in-public"
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import agent_auth  # noqa: E402

class StopAfterAgent(Exception):
    pass


def stop():
    raise StopAfterAgent


TOKEN = "sk-ant-oat01-" + "T" * 40
KEY = "sk-ant-api03-" + "K" * 40


class SkillAuth(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = {"BIP_SECRET_STORE": "file", "BIP_CONFIG_DIR": str(self.tmp / "conf")}
        self.patch = mock.patch.dict(os.environ, self.env)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cli(self, *args, stdin=""):
        return subprocess.run([sys.executable, str(SKILL / "scripts" / "agent_auth.py"), *args], input=stdin,
                              capture_output=True, text=True, env={**os.environ, **self.env})

    def test_set_status_env_remove(self):
        r = self.cli("set", stdin=KEY + "\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(KEY, r.stdout + r.stderr)  # never echoed
        f = self.tmp / "conf" / "agent-anthropic-key"
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertIn("Anthropic API key saved", self.cli("status").stdout)
        self.assertEqual(self.cli("env").stdout.strip(), f"export ANTHROPIC_API_KEY={KEY}")
        self.cli("remove")
        self.assertFalse(f.exists())
        self.assertEqual(self.cli("env").stdout.strip(), "")

    def test_refuses_claude_tokens_and_junk(self):
        for args in ((), ("--kind", "claude-token")):
            r = self.cli("set", *args, stdin=TOKEN)
            self.assertEqual(r.returncode, 1)
            self.assertIn("doesn't store Claude sign-in tokens", r.stderr)
        self.assertFalse((self.tmp / "conf" / "agent-claude-token").exists())
        self.assertEqual(self.cli("set", stdin="$(rm -rf ~); echo hi").returncode, 1)

    def test_deletes_a_token_an_earlier_version_saved(self):
        conf = self.tmp / "conf"
        conf.mkdir(parents=True)
        (conf / "agent-claude-token").write_text(TOKEN)
        (conf / "agent-auth.json").write_text('{"kind": "claude-token", "store": "a file", "saved": "2026-01-01"}')
        self.assertEqual(self.cli("env").stdout.strip(), "")
        self.assertFalse((conf / "agent-claude-token").exists())
        self.assertFalse((conf / "agent-auth.json").exists())

    def test_doctor(self):
        import doctor
        doctor.RESULTS.clear()
        doctor.check_agent_auth()
        self.assertEqual(doctor.RESULTS[-1][0], "✓")
        self.assertIn("own sign-in", doctor.RESULTS[-1][2])
        self.assertNotIn("setup-token", doctor.RESULTS[-1][2])
        self.cli("set", stdin=KEY)
        doctor.RESULTS.clear()
        doctor.check_agent_auth()
        self.assertEqual(doctor.RESULTS[-1][0], "✓")
        self.assertIn("Anthropic API key", doctor.RESULTS[-1][2])


class NightlyUsesKey(unittest.TestCase):
    """The real nightly.sh, with a fake `claude` that only writes a brief when it gets the API key."""

    def test_key_reaches_the_agent_but_not_the_log(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        repo = tmp / "app"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / ".buildinpublic").mkdir()
        (repo / ".buildinpublic" / "config.json").write_text('{"agent": "claude"}')
        skill = tmp / "skill"
        shutil.copytree(SKILL, skill)
        (skill / "scripts" / "trends.py").write_text("print('trends skipped in tests')\n")
        bin_ = tmp / "bin"
        bin_.mkdir()
        fake = ('if [ "$ANTHROPIC_API_KEY" = "%s" ]; then d=$(ls -d .buildinpublic/daily/*/ | tail -1); '
                'printf "# Daily Gist\\n\\n## Today in one line\\nSigned in.\\n" > "$d/brief.md"; '
                'else echo "Failed to authenticate: OAuth session expired" >&2; exit 1; fi' % KEY)
        for name, body in (("claude", fake), ("osascript", "exit 0"), ("notify-send", "exit 0")):
            f = bin_ / name
            f.write_text("#!/bin/sh\n" + body + "\n")
            f.chmod(0o755)
        env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp / "home"),
               "BIP_SECRET_STORE": "file", "BIP_CONFIG_DIR": str(tmp / "conf")}
        day = str(dt.date.today())

        def nightly():
            subprocess.run(["sh", str(skill / "scripts" / "nightly.sh"), str(repo), day], env=env,
                           capture_output=True, text=True, timeout=120)
            return repo / ".buildinpublic" / "daily" / day

        out = nightly()
        self.assertTrue((out / "brief.md").read_text().startswith("<!-- written without an agent"))  # signed out: still a gist
        self.assertTrue((out / "agent-error.txt").exists())
        subprocess.run([sys.executable, str(skill / "scripts" / "agent_auth.py"), "set"], input=KEY,
                       env=env, capture_output=True, text=True, check=True)
        out = nightly()
        brief = (out / "brief.md").read_text()                # with it: the agent writes the brief,
        self.assertIn("Signed in.", brief)                    # replacing the no-agent one
        self.assertNotIn("written without an agent", brief)
        self.assertFalse((out / "agent-error.txt").exists())
        log = (out / "nightly.log").read_text()
        self.assertIn("Using the API key saved with agent_auth.py", log)
        self.assertNotIn(KEY, log)


if __name__ == "__main__":
    unittest.main()
