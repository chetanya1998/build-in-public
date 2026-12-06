"""`buildinpublic agent-auth`: an optional Anthropic API key for drafts that never need you.

Drafts are written by your own agent (Claude Code or Codex), signed in through its own sign-in, on
your own subscription. Build in Public never collects or stores Claude.ai credentials or session
tokens: Anthropic's terms reserve subscription sign-in for its own apps, so a token saved by an
earlier version is deleted on the next run (see `forget_claude_token`).

For scheduled runs that must never depend on a sign-in, you can save your own Anthropic API key
(billed to you per use). It's kept in the OS secret store: macOS Keychain, Secret Service on Linux,
or a DPAPI-protected file on Windows, and passed to `claude` as ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import datetime as dt
import getpass
import json
import os
import re
import shutil
import subprocess
import sys

from . import notify
from .core import app_home

KINDS = {
    "anthropic-key": ("ANTHROPIC_API_KEY", "Anthropic API key", "sk-ant-api", None),
}
# Saved by versions before 0.4. Never stored again; deleted wherever it's found.
LEGACY = "claude-token"
NO_CLAUDE_TOKENS = ("Build in Public doesn't store Claude sign-in tokens: Anthropic's terms keep subscription "
                    "sign-in inside its own apps. Sign in to Claude Code itself (run `claude`), or save your own "
                    "Anthropic API key for runs that never need you: buildinpublic agent-auth set")
SAFE = re.compile(r"^[A-Za-z0-9_\-.]{20,400}$")


def _meta_file():
    return app_home() / "agent-auth.json"


def read_meta() -> dict:
    try:
        return json.loads(_meta_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load(kind: str) -> str | None:
    try:
        return notify.get_secret(f"agent-{kind}")
    except Exception:
        return None


def _delete_secret(kind: str) -> None:
    try:
        import keyring  # type: ignore
        keyring.delete_password(notify.SERVICE, f"agent-{kind}")
    except Exception:
        pass
    if sys.platform == "darwin":
        subprocess.run(["security", "delete-generic-password", "-s", notify.SERVICE, "-a", f"agent-{kind}"],
                       capture_output=True)
    elif shutil.which("secret-tool"):
        subprocess.run(["secret-tool", "clear", "service", notify.SERVICE, "account", f"agent-{kind}"],
                       capture_output=True)
    (app_home() / f"secret-agent-{kind}").unlink(missing_ok=True)


def forget_claude_token() -> bool:
    """Delete a Claude token an earlier version saved. Returns True if one was there."""
    meta = read_meta()
    had = meta.get("kind") == LEGACY or (app_home() / f"secret-agent-{LEGACY}").exists()
    if had:
        _delete_secret(LEGACY)
        if meta.get("kind") == LEGACY:
            _meta_file().unlink(missing_ok=True)
    return had


def active_kind() -> str | None:
    meta = read_meta()
    order = [meta.get("kind")] + [k for k in KINDS if k != meta.get("kind")]
    return next((k for k in order if k in KINDS and load(k)), None)


def agent_env(base: dict | None = None) -> dict:
    """The environment for an agent run: yours, plus your saved API key if there is one."""
    forget_claude_token()
    env = dict(base if base is not None else os.environ)
    kind = active_kind()
    if kind:
        env[KINDS[kind][0]] = load(kind)
    return env


def expiry(meta: dict | None = None):
    meta = meta if meta is not None else read_meta()
    days = KINDS.get(meta.get("kind"), (None,) * 4)[3]
    if not days or not meta.get("saved"):
        return None, None
    until = dt.date.fromisoformat(meta["saved"]) + dt.timedelta(days=days)
    return until, (until - dt.date.today()).days


def status() -> list[str]:
    kind = active_kind()
    if not kind:
        return ["No API key saved: drafts use your agent's own sign-in, on your subscription.",
                "If that sign-in expires, the gist still arrives (written without AI) and asks you to open your agent once.",
                "For runs that never need you: your own Anthropic API key (billed per use): buildinpublic agent-auth set"]
    meta = read_meta()
    out = [f"{KINDS[kind][1]} saved in {meta.get('store', 'your secret store')}"
           + (f" on {meta['saved']}" if meta.get("saved") else "")]
    until, left = expiry(meta)
    if until:
        out.append(f"lasts until about {until:%d %b %Y} ({left} days)" if left >= 0
                   else f"probably expired on {until:%d %b %Y}")
    return out


def set_token(kind: str = "anthropic-key", value: str | None = None) -> str:
    if kind == LEGACY or kind not in KINDS:
        raise SystemExit(NO_CLAUDE_TOKENS)
    name, prefix = KINDS[kind][1], KINDS[kind][2]
    if value is None:
        if sys.stdin.isatty():
            print("Your own key from https://platform.claude.com, billed to you per use.")
            value = getpass.getpass(f"Paste your {name} (it won't be shown): ")
        else:
            value = sys.stdin.read()
    value = value.strip()
    if not value or not SAFE.match(value):
        raise SystemExit(f"That doesn't look like a {name}. Nothing saved.")
    if value.startswith("sk-ant-oat"):
        raise SystemExit(NO_CLAUDE_TOKENS)
    if not value.startswith(prefix):
        raise SystemExit(f"This doesn't start with {prefix}…, so it isn't a {name}. Nothing saved.")
    where = notify.set_secret(f"agent-{kind}", value)
    _meta_file().write_text(json.dumps({"kind": kind, "store": where, "saved": str(dt.date.today())}, indent=2),
                            encoding="utf-8")
    return where


def remove() -> None:
    for kind in list(KINDS) + [LEGACY]:
        _delete_secret(kind)
    _meta_file().unlink(missing_ok=True)


def test() -> tuple[bool, str]:
    exe = shutil.which("claude")
    if not exe:
        return False, "`claude` isn't on your PATH."
    try:
        r = subprocess.run([exe, "-p", "Reply with just OK"], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=120, env=agent_env())
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    said = (r.stdout + r.stderr).strip()
    return r.returncode == 0 and "ok" in said.lower(), said[:300]
