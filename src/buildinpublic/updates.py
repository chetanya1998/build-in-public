"""Updates: check GitHub once a week, and update with one click from the app.

Where the new version comes from (the first that answers):
  1. the repo's latest GitHub release (its tag, notes and page);
  2. the version in pyproject.toml on the main branch.
So publishing an update is: bump the version in pyproject.toml and __init__.py, push to
main, and (optionally) make a GitHub release with notes. Users' data in ~/.buildinpublic
is never touched by an update.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from . import __version__
from .core import os_name, save_state, state

REPO = "chetanya1998/build-in-public"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
PYPROJECT = f"https://raw.githubusercontent.com/{REPO}/main/pyproject.toml"
PACKAGE = f"build-in-public[full] @ git+https://github.com/{REPO}"
CHECK_EVERY = dt.timedelta(days=7)
UA = {"User-Agent": "build-in-public-updater", "Accept": "application/vnd.github+json"}


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", (v or "").split("+")[0])[:3]
    return tuple(int(n) for n in nums) + (0,) * (3 - len(nums)) if nums else (0, 0, 0)


def newer(latest: str, current: str = __version__) -> bool:
    return parse_version(latest) > parse_version(current)


def _get(url: str, timeout: int = 10) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def fetch_latest(get=_get) -> dict:
    """{'version', 'notes', 'url', 'ref'} of the newest published version."""
    try:
        rel = json.loads(get(RELEASE_API).decode("utf-8"))
        if rel.get("tag_name") and not rel.get("draft") and not rel.get("prerelease"):
            return {"version": rel["tag_name"].lstrip("v"), "notes": (rel.get("body") or "")[:4000],
                    "url": rel.get("html_url") or f"https://github.com/{REPO}/releases", "ref": rel["tag_name"]}
    except (OSError, ValueError):
        pass
    text = get(PYPROJECT).decode("utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise ValueError("couldn't read the latest version")
    return {"version": m.group(1), "notes": "", "url": f"https://github.com/{REPO}/commits/main", "ref": "main"}


def status() -> dict:
    u = dict(state().get("update") or {})
    u["current"] = __version__
    u["available"] = bool(u.get("latest") and newer(u["latest"]))
    u["method"] = install_method()
    return u


def due(now: dt.datetime | None = None) -> bool:
    last = (state().get("update") or {}).get("checked_at")
    if not last:
        return True
    try:
        return (now or dt.datetime.now()) - dt.datetime.fromisoformat(last) >= CHECK_EVERY
    except ValueError:
        return True


def check(get=_get, notify_fn=None, now: dt.datetime | None = None) -> dict:
    """Ask GitHub now. Notifies once per new version."""
    st = state()
    u = dict(st.get("update") or {})
    u["checked_at"] = (now or dt.datetime.now()).isoformat(timespec="seconds")
    try:
        latest = fetch_latest(get)
        u.update(latest=latest["version"], notes=latest["notes"], url=latest["url"], ref=latest["ref"], error="")
    except Exception as e:  # offline, rate limited, GitHub down: try again next time
        u["error"] = f"{type(e).__name__}: {e}"[:200]
    if u.get("latest") and newer(u["latest"]) and u.get("notified") != u["latest"] and notify_fn:
        notify_fn(f"Build in Public {u['latest']} is ready (you have {__version__}). Open the app and press Update.")
        u["notified"] = u["latest"]
    st["update"] = u
    save_state(st)
    return status()


def maybe_check(notify_fn=None) -> dict | None:
    """The weekly check: run by the app and by the daily summary job."""
    if os.environ.get("BIP_NO_UPDATE_CHECK") or not due():
        return None
    return check(notify_fn=notify_fn)

# ---------------------------------------------------------------- updating

def install_method() -> str:
    """How this copy was installed: uv | pipx | pip | source (a git checkout: update with git)."""
    here = Path(__file__).resolve()
    if any((p / ".git").exists() and (p / "pyproject.toml").exists() for p in list(here.parents)[:4]):
        return "source"
    prefix = sys.prefix.replace("\\", "/")
    if "/uv/tools/" in prefix:
        return "uv"
    if "/pipx/venvs/" in prefix:
        return "pipx"
    return "pip"


def update_command(ref: str = "main") -> list[str] | None:
    spec = f"{PACKAGE}@{ref}" if ref and ref != "main" else PACKAGE
    m = install_method()
    if m == "uv" and shutil.which("uv"):
        return ["uv", "tool", "install", "--force", spec]
    if m == "pipx" and shutil.which("pipx"):
        return ["pipx", "install", "--force", spec]
    if m in ("pip", "uv", "pipx"):
        user = [] if sys.prefix != getattr(sys, "base_prefix", sys.prefix) else ["--user"]
        return [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", *user, spec]
    return None


def apply(run=subprocess.run) -> dict:
    """Install the newest version, then refresh hooks, skill, schedule and the app icon.
    Returns {'ok', 'message', 'version'}."""
    u = status()
    if install_method() == "source":
        return {"ok": False, "message": "This copy runs from a git checkout. Update it with: git pull"}
    cmd = update_command(u.get("ref") or "main")
    if not cmd:
        return {"ok": False, "message": "Couldn't tell how Build in Public was installed. Run the install command again."}
    r = run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
        return {"ok": False, "message": "The update didn't install: " + " ".join(tail)[:400]}
    # The new code refreshes what it installs (skill, hooks, schedule, app icon). Data is untouched.
    refresh = [sys.executable, "-m", "buildinpublic", "setup", "--yes"]
    if cmd[0] in ("uv", "pipx"):
        exe = shutil.which("buildinpublic")
        refresh = [exe, "setup", "--yes"] if exe else refresh
    run(refresh, capture_output=True, text=True, timeout=600, env={**os.environ, "BIP_SKIP_SWEEP": "1"})
    st = state()
    upd = dict(st.get("update") or {})
    upd["installed"] = u.get("latest")
    st["update"] = upd
    save_state(st)
    return {"ok": True, "message": f"Updated to {u.get('latest')}.", "version": u.get("latest")}


def relaunch_app(after_pid: int) -> None:
    """Start the (new) app once this one has exited, so the new code is what runs."""
    wait = ("    try: os.kill(pid, 0)\n    except OSError: break\n" if os_name() != "windows"
            else "    pass\n")      # Windows: no cheap liveness check; the loop below just waits
    code = ("import os,subprocess,sys,time\n"
            f"pid={after_pid}\n"
            "for _ in range(15):\n" + wait + "    time.sleep(0.2)\n"
            "subprocess.Popen([sys.executable, '-m', 'buildinpublic', 'app'])\n")
    kw: dict = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if os_name() == "windows":
        kw["creationflags"] = 0x00000008 | 0x00000200
    else:
        kw["start_new_session"] = True
    exe = shutil.which("buildinpublic")
    py = sys.executable
    if exe and install_method() in ("uv", "pipx"):
        # the tool's own Python may have been replaced: use the new launcher's interpreter
        try:
            first = Path(exe).read_text(encoding="utf-8", errors="ignore").splitlines()[0]
            if first.startswith("#!"):
                py = first[2:].strip()
        except (OSError, IndexError):
            pass
    subprocess.Popen([py, "-c", code], **kw)
