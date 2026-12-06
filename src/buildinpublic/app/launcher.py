"""`buildinpublic app`: what double-clicking Build in Public runs.

- If Bip is already running, just open its window again.
- Otherwise start the dashboard on 127.0.0.1, open it in its own window, and keep
  Bip waiting in the background (for the "been quiet, want to note something?" check)
  until you press Quit in the dashboard.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
import webbrowser
from pathlib import Path

from ..core import os_name, read_json
from . import server

PREFERRED_PORT = 4817


def running() -> dict | None:
    """The running app's info, if it answers its ping."""
    info = read_json(server.INFO(), {})
    if not info.get("port") or not info.get("token"):
        return None
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping",
                                     headers={"X-Bip-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=2) as r:
            if json.loads(r.read().decode()).get("app") == "buildinpublic":
                return info
    except (OSError, ValueError):
        pass
    return None


def url_for(info: dict) -> str:
    return f"http://127.0.0.1:{info['port']}/#t={info['token']}"


def _app_mode_browsers() -> list[list[str]]:
    """Chromium browsers that can open a page as its own app window (no tabs, no address bar)."""
    o = os_name()
    if o == "mac":
        apps = ["Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"]
        return [["open", "-na", a, "--args"] for a in apps if Path(f"/Applications/{a}.app").exists()
                or Path.home().joinpath("Applications", f"{a}.app").exists()]
    if o == "windows":
        pf = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        rel = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
               r"BraveSoftware\Brave-Browser\Application\brave.exe"]
        return [[str(Path(b) / r)] for r in rel for b in pf if b and (Path(b) / r).exists()]
    names = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"]
    return [[shutil.which(n)] for n in names if shutil.which(n)]


def open_window(url: str) -> str:
    if os.environ.get("BIP_NO_GUI"):
        return "none"
    for cmd in _app_mode_browsers():
        try:
            subprocess.Popen(cmd + [f"--app={url}", "--window-size=1180,820"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "app-window"
        except OSError:
            continue
    webbrowser.open(url)
    return "browser"


def run(no_open: bool = False, background: bool = False, port: int | None = None) -> int:
    info = running()
    if info:
        if not background and not no_open:
            open_window(url_for(info))
        print(f"Build in Public is already running: http://127.0.0.1:{info['port']}/")
        return 0
    try:
        app = server.App(port=port if port is not None else PREFERRED_PORT)
    except OSError:
        app = server.App(port=0)     # 4817 is taken: any free port
    shown = app.url if (no_open or background) else f"http://127.0.0.1:{app.port}/"
    print(f"Build in Public is running at {shown}  (Quit from the dashboard, or Ctrl+C)")
    sys.stdout.flush()
    if not (no_open or background):
        open_window(app.url)
    try:
        app.serve()
    except KeyboardInterrupt:
        pass
    return 0
