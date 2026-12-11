"""Your AI: which agent writes your drafts, on your own subscription.

Build in Public never signs you in and never sees your credentials. It finds the agent tools you
have (Claude Code, Codex), opens *their own* sign-in in a terminal when you ask, and runs a one-line
test prompt to check they work. Drafts are then written by that tool, signed in as you, billed to
your own plan (or to your own API key, if you saved one with `buildinpublic agent-auth set`).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from . import agent_auth
from .core import app_home, load_config, os_name, save_config, state, save_state, user_home

AGENTS = {
    "claude": {
        "name": "Claude Code", "exe": "claude", "maker": "Anthropic",
        "plans": "your Claude Pro or Max plan, or your own Anthropic API key",
        "signin": ["claude"], "signin_hint": "Claude Code opens. If it doesn't ask you to sign in, type /login. Then /exit.",
        "test": ["claude", "-p", "Reply with just OK"], "drafts": True,
        "install": "https://code.claude.com/docs/en/overview",
    },
    "codex": {
        "name": "Codex", "exe": "codex", "maker": "OpenAI",
        "plans": "your ChatGPT plan, or your own OpenAI API key",
        "signin": ["codex", "login"], "signin_hint": "Codex opens its own sign-in in your browser. Finish it there.",
        "test": ["codex", "exec", "--skip-git-repo-check", "Reply with just OK"], "drafts": True,
        "install": "https://github.com/openai/codex",
    },
    "antigravity": {
        "name": "Antigravity", "exe": None, "maker": "Google",
        "plans": "your Google account", "drafts": False,
        "note": "Your Antigravity sessions are journaled from the files it saves. It can't write drafts in the "
                "background, so drafts use Claude Code or Codex.",
        "install": "https://antigravity.google",
    },
}
CHOICES = ("auto", "claude", "codex", "none")
SIGNED_OUT = re.compile(r"log ?in|sign ?in|logged out|not authenticated|authenticat|oauth|unauthori[sz]ed|401|"
                        r"invalid (x-)?api[- ]key|credential|expired", re.I)
OUT_OF_USAGE = re.compile(r"usage limit|rate limit|quota|credit balance|out of credits|429", re.I)


def _antigravity_installed() -> bool:
    h = user_home()
    return any(p.exists() for p in (Path("/Applications/Antigravity.app"), h / "Applications" / "Antigravity.app",
                                    h / ".gemini" / "antigravity",
                                    Path(os.environ.get("LOCALAPPDATA", h)) / "Programs" / "Antigravity"))


_VERSIONS: dict = {}   # exe path + mtime -> (version, problem): asked once per install, not per page view


def _version(exe: str) -> tuple[str, str]:
    """(version, problem). A program that can't even print its version has a problem worth showing."""
    try:
        key = f"{exe}:{os.stat(exe).st_mtime_ns}"
    except OSError:
        key = exe
    if key in _VERSIONS:
        return _VERSIONS[key]
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL)
        first = ((r.stdout or r.stderr).strip().splitlines() or [""])[0]
        out = (first[:60], "") if r.returncode == 0 and not first.lower().startswith("error") else \
              ("", f"It didn't start: {first[:160] or f'exit code {r.returncode}'}. Reinstalling it usually fixes this.")
    except subprocess.TimeoutExpired:
        out = ("", "It didn't answer within 15 seconds.")
    except OSError as e:
        out = ("", f"It didn't start: {e}")
    _VERSIONS[key] = out
    return out


def draft_agent() -> str:
    c = load_config().get("draft_agent", "auto")
    return c if c in CHOICES else "auto"


def resolved() -> str | None:
    """The agent that will actually write drafts, or None."""
    choice = draft_agent()
    if choice == "none":
        return None
    order = [choice] if choice != "auto" else ["claude", "codex"]
    return next((k for k in order if shutil.which(AGENTS[k]["exe"])), None)


def overview(check_versions: bool = True) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    tests = state().get("agent_tests", {})
    paths = {k: (shutil.which(a["exe"]) if a["exe"] else None) for k, a in AGENTS.items()}
    with ThreadPoolExecutor(max_workers=4) as pool:   # one slow tool doesn't hold up the others
        vers = {k: pool.submit(_version, p) for k, p in paths.items() if p and check_versions}
        vers = {k: f.result() for k, f in vers.items()}
    rows = []
    for key, a in AGENTS.items():
        path = paths[key]
        installed = bool(path) if a["exe"] else _antigravity_installed()
        version, problem = vers.get(key, ("", ""))
        rows.append({"key": key, "name": a["name"], "maker": a["maker"], "plans": a["plans"], "installed": installed,
                     "path": path or "", "version": version, "problem": problem,
                     "drafts": a["drafts"], "note": a.get("note", ""), "install": a["install"],
                     "last_test": tests.get(key)})
    key = agent_auth.active_kind()
    return {"agents": rows, "draft_agent": draft_agent(), "writes_drafts": resolved(),
            "api_key": {"saved": bool(key), "store": agent_auth.read_meta().get("store", "") if key else ""},
            "forgot_claude_token": agent_auth.forget_claude_token()}


def classify(code: int, output: str) -> tuple[str, str]:
    said = (output or "").strip()
    if code == 0 and re.search(r"\bok\b", said, re.I):
        return "ok", "Works. Drafts can be written with it."
    if OUT_OF_USAGE.search(said):
        return "usage", "It's signed in but out of usage for now. Check your plan."
    if SIGNED_OUT.search(said):
        return "signed_out", "It isn't signed in. Press Sign in and finish its own sign-in."
    lines = [l.strip() for l in said.splitlines() if l.strip()]
    # the line that says what failed, not the tail of a stack trace or a closing brace
    line = next((l for l in lines if re.search(r"error|failed|not found|denied|ENOENT", l, re.I)), lines[0] if lines else "")
    if "ENOENT" in line or "spawn" in line:
        return "error", "It's installed but can't start (a file it needs is missing). Reinstalling it usually fixes this."
    return "error", (line[:200] if line else f"It stopped with code {code}.")


def test(key: str, run=subprocess.run, timeout: int = 120) -> dict:
    a = AGENTS.get(key)
    if not a or not a["drafts"]:
        raise ValueError("Only Claude Code and Codex can be tested here")
    exe = shutil.which(a["exe"])
    if not exe:
        result = {"status": "missing", "message": f"{a['name']} isn't installed (or isn't on your PATH)."}
    else:
        try:
            r = run([exe] + a["test"][1:], capture_output=True, text=True, timeout=timeout,
                    stdin=subprocess.DEVNULL, cwd=str(app_home()), env=agent_auth.agent_env())
            status, message = classify(r.returncode, (r.stdout or "") + "\n" + (r.stderr or ""))
        except subprocess.TimeoutExpired:
            status, message = "error", f"No answer within {timeout // 60} minutes."
        except OSError as e:
            status, message = "error", str(e)
        result = {"status": status, "message": message}
    result["at"] = dt.datetime.now().isoformat(timespec="seconds")
    st = state()
    st.setdefault("agent_tests", {})[key] = result
    save_state(st)
    return result


def _terminal_cmd(argv: list[str]) -> list[str] | None:
    """A command that opens a new terminal window running argv, or None."""
    line = " ".join(shlex.quote(x) for x in argv)
    o = os_name()
    if o == "mac":
        script = line.replace("\\", "\\\\").replace('"', '\\"')
        return ["osascript", "-e", f'tell application "Terminal" to do script "{script}"',
                "-e", 'tell application "Terminal" to activate']
    if o == "windows":
        return ["cmd", "/c", "start", "", "cmd", "/k", subprocess.list2cmdline(argv)]
    for term, args in (("x-terminal-emulator", ["-e"]), ("gnome-terminal", ["--"]), ("konsole", ["-e"]),
                       ("xfce4-terminal", ["-x"]), ("xterm", ["-e"])):
        if shutil.which(term):
            return [term] + args + argv
    return None


def open_signin(key: str, popen=subprocess.Popen) -> dict:
    """Open the agent's own sign-in in a terminal. We never see what's typed there."""
    a = AGENTS.get(key)
    if not a or not a["drafts"]:
        raise ValueError("Sign-in here is for Claude Code and Codex")
    exe = shutil.which(a["exe"])
    if not exe:
        return {"opened": False, "message": f"Install {a['name']} first.", "install": a["install"]}
    command = " ".join(a["signin"])
    cmd = None if os.environ.get("BIP_NO_GUI") else _terminal_cmd([exe] + a["signin"][1:])
    if not cmd:
        return {"opened": False, "command": command, "message": f"Open a terminal and run: {command}"}
    try:
        popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except OSError:
        return {"opened": False, "command": command, "message": f"Open a terminal and run: {command}"}
    return {"opened": True, "command": command, "message": a["signin_hint"]}


def choose(choice: str) -> str:
    if choice not in CHOICES:
        raise ValueError("Pick automatic, Claude Code, Codex or no AI")
    cfg = load_config()
    cfg["draft_agent"] = choice
    save_config(cfg)
    return choice
