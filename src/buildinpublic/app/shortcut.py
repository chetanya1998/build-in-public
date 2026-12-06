"""Make Build in Public a normal app: double-click it, the dashboard opens.

  macOS    ~/Applications/Build in Public.app (no Dock icon while it waits in the background)
  Windows  Start menu and desktop shortcuts
  Linux    an entry in your app menu

The app is made on your own computer from the Python that runs buildinpublic, so
there's no downloaded binary for Gatekeeper or SmartScreen to block, and it keeps
working through updates. Your data stays in ~/.buildinpublic either way.
"""
from __future__ import annotations

import os
import plistlib
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from ..core import os_name, user_home

APP_NAME = "Build in Public"
BUNDLE_ID = "com.buildinpublic.app"
STATIC = Path(__file__).resolve().parent / "static"


def _pkg_parent() -> str:
    return str(Path(__file__).resolve().parents[2])


def _python(gui: bool = False) -> str:
    exe = Path(sys.executable)
    if gui and os_name() == "windows":
        w = exe.with_name("pythonw.exe")
        if w.exists():
            return str(w)
    return str(exe)


def mac_app_path() -> Path:
    return user_home() / "Applications" / f"{APP_NAME}.app"


def _mac_launcher(args: str) -> str:
    return (f'#!/bin/sh\n# {APP_NAME}: opens the dashboard (made by `buildinpublic app install`)\n'
            f'PYTHONPATH="{_pkg_parent()}${{PYTHONPATH:+:$PYTHONPATH}}" '
            f'exec "{_python()}" -m buildinpublic app {args}"$@"\n')


def _install_mac() -> list[str]:
    app = mac_app_path()
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(parents=True, exist_ok=True)
    plist = {
        "CFBundleName": APP_NAME, "CFBundleDisplayName": APP_NAME, "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": "BuildInPublic", "CFBundleIconFile": "AppIcon", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": _version(), "CFBundleVersion": _version(),
        "LSUIElement": True,            # no Dock icon: Bip waits quietly in the background
        "LSMinimumSystemVersion": "10.13", "NSHighResolutionCapable": True,
    }
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(plist, f)
    exe = contents / "MacOS" / "BuildInPublic"
    exe.write_text(_mac_launcher(""), encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    shutil.copy2(STATIC / "AppIcon.icns", contents / "Resources" / "AppIcon.icns")
    os.utime(app, None)                 # nudge Finder to pick up the icon
    if not os.environ.get("BIP_NO_GUI"):
        lsregister = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework"
                      "/Support/lsregister")
        if Path(lsregister).exists():
            subprocess.run([lsregister, "-f", str(app)], capture_output=True)
    return [str(app)]


def _win_shortcut_dirs() -> list[Path]:
    appdata = Path(os.environ.get("APPDATA") or user_home() / "AppData" / "Roaming")
    return [appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs", user_home() / "Desktop"]


def _install_windows() -> list[str]:
    from ..notify import _esc_ps, _ps
    ico = STATIC / "app.ico"
    made = []
    for d in _win_shortcut_dirs():
        d.mkdir(parents=True, exist_ok=True)
        lnk = d / f"{APP_NAME}.lnk"
        script = (
            "$s = (New-Object -ComObject WScript.Shell).CreateShortcut('" + _esc_ps(str(lnk)) + "');"
            "$s.TargetPath = '" + _esc_ps(_python(gui=True)) + "';"
            "$s.Arguments = '-m buildinpublic app';"
            "$s.WorkingDirectory = '" + _esc_ps(str(user_home())) + "';"
            "$s.IconLocation = '" + _esc_ps(str(ico)) + "';"
            "$s.Description = 'Your build-in-public dashboard, with Bip';"
            "$s.Save()")
        r = _ps(script, timeout=30)
        if lnk.exists() or (r and r.returncode == 0):
            made.append(str(lnk))
    return made


def linux_desktop_path() -> Path:
    return user_home() / ".local" / "share" / "applications" / "build-in-public.desktop"


def _desktop_entry(args: str = "") -> str:
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={APP_NAME}\nComment=Your build-in-public dashboard, with Bip\n"
            f'Exec=env PYTHONPATH="{_pkg_parent()}" "{_python()}" -m buildinpublic app {args}\n'
            f"Icon={STATIC / 'img' / 'app-256.png'}\nTerminal=false\nCategories=Development;Office;\n")


def _install_linux() -> list[str]:
    p = linux_desktop_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_desktop_entry(), encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return [str(p)]


def install() -> list[str]:
    return {"mac": _install_mac, "windows": _install_windows}.get(os_name(), _install_linux)()


def uninstall() -> list[str]:
    gone = []
    if os_name() == "mac":
        if mac_app_path().exists():
            shutil.rmtree(mac_app_path())
            gone.append(str(mac_app_path()))
    elif os_name() == "windows":
        for d in _win_shortcut_dirs():
            p = d / f"{APP_NAME}.lnk"
            if p.exists():
                p.unlink()
                gone.append(str(p))
    elif linux_desktop_path().exists():
        linux_desktop_path().unlink()
        gone.append(str(linux_desktop_path()))
    set_login(False)
    return gone


def installed() -> str | None:
    if os_name() == "mac":
        return str(mac_app_path()) if mac_app_path().exists() else None
    if os_name() == "windows":
        p = _win_shortcut_dirs()[0] / f"{APP_NAME}.lnk"
        return str(p) if p.exists() else None
    return str(linux_desktop_path()) if linux_desktop_path().exists() else None

# ---------------------------------------------------------------- start at login

def _login_path() -> Path:
    o = os_name()
    if o == "mac":
        return user_home() / "Library" / "LaunchAgents" / f"{BUNDLE_ID}.plist"
    if o == "windows":
        appdata = Path(os.environ.get("APPDATA") or user_home() / "AppData" / "Roaming")
        return appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Build in Public (Bip).cmd"
    return user_home() / ".config" / "autostart" / "build-in-public.desktop"


def set_login(on: bool) -> str:
    """Start Bip quietly in the background when you log in (no window until you open the app)."""
    p = _login_path()
    if not on:
        if p.exists():
            if os_name() == "mac" and not os.environ.get("BIP_NO_GUI"):
                subprocess.run(["launchctl", "unload", str(p)], capture_output=True)
            p.unlink()
        return "off"
    p.parent.mkdir(parents=True, exist_ok=True)
    o = os_name()
    if o == "mac":
        with open(p, "wb") as f:
            plistlib.dump({"Label": BUNDLE_ID, "RunAtLoad": True,
                           "ProgramArguments": [_python(), "-m", "buildinpublic", "app", "--background"],
                           "EnvironmentVariables": {"PYTHONPATH": _pkg_parent()}}, f)
    elif o == "windows":
        # bytes, so Windows text mode can't turn \r\n into \r\r\n
        p.write_bytes((f'@echo off\r\nset "PYTHONPATH={_pkg_parent()};%PYTHONPATH%"\r\n'
                       f'start "" "{_python(gui=True)}" -m buildinpublic app --background\r\n').encode("utf-8"))
    else:
        p.write_text(_desktop_entry("--background"), encoding="utf-8")
    return "on"


def login_enabled() -> bool:
    return _login_path().exists()


def _version() -> str:
    from .. import __version__
    return __version__
