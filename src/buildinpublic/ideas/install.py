"""Register the native messaging host with Chrome-family browsers.

`buildinpublic ideas connect` writes a small launcher and a host manifest into
each installed browser's NativeMessagingHosts folder (the registry on Windows).
"""
from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

from ..core import app_home, os_name, user_home
from .host import EXTENSION_IDS, HOST_NAME


def extension_dir() -> Path:
    return Path(__file__).resolve().parent / "extension"


def _browser_dirs() -> dict[str, Path]:
    h = user_home()
    if os_name() == "mac":
        base = h / "Library" / "Application Support"
        return {
            "Chrome": base / "Google" / "Chrome",
            "Chrome Beta": base / "Google" / "Chrome Beta",
            "Chromium": base / "Chromium",
            "Brave": base / "BraveSoftware" / "Brave-Browser",
            "Edge": base / "Microsoft Edge",
            "Arc": base / "Arc" / "User Data",
            "Vivaldi": base / "Vivaldi",
        }
    if os_name() == "linux":
        base = h / ".config"
        return {
            "Chrome": base / "google-chrome",
            "Chromium": base / "chromium",
            "Brave": base / "BraveSoftware" / "Brave-Browser",
            "Edge": base / "microsoft-edge",
            "Vivaldi": base / "vivaldi",
        }
    return {}


_WIN_KEYS = {
    "Chrome": r"Software\Google\Chrome\NativeMessagingHosts",
    "Chromium": r"Software\Chromium\NativeMessagingHosts",
    "Brave": r"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts",
    "Edge": r"Software\Microsoft\Edge\NativeMessagingHosts",
}


def _launcher() -> Path:
    """Browsers run the manifest's path with no arguments of ours, so wrap the module call."""
    d = app_home() / "ideas" / "host"
    d.mkdir(parents=True, exist_ok=True)
    pkg_parent = str(Path(__file__).resolve().parents[2])
    py = sys.executable
    if os_name() == "windows":
        p = d / "bip-ideas-host.bat"
        # bytes, so Windows text mode can't turn \r\n into \r\r\n
        p.write_bytes((f'@echo off\r\nset "PYTHONPATH={pkg_parent};%PYTHONPATH%"\r\n'
                       f'"{py}" -m buildinpublic ideas host %*\r\n').encode("utf-8"))
    else:
        p = d / "bip-ideas-host"
        p.write_text(f'#!/bin/sh\nPYTHONPATH="{pkg_parent}${{PYTHONPATH:+:$PYTHONPATH}}" '
                     f'exec "{py}" -m buildinpublic ideas host "$@"\n', encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return p


def manifest(launcher: Path) -> dict:
    return {
        "name": HOST_NAME,
        "description": "Build Your Product in Public: Bip's link to your chats on claude.ai and chatgpt.com",
        "path": str(launcher),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{i}/" for i in EXTENSION_IDS],
    }


def connect() -> list[str]:
    """Install the host for every browser found. Returns the browsers it was installed for."""
    launcher = _launcher()
    data = json.dumps(manifest(launcher), indent=2)
    done = []
    if os_name() == "windows":
        mpath = launcher.with_name(HOST_NAME + ".json")
        mpath.write_text(data, encoding="utf-8")
        import winreg  # type: ignore
        for name, key in _WIN_KEYS.items():
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key + "\\" + HOST_NAME) as k:
                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(mpath))
                done.append(name)
            except OSError:
                continue
        return done
    for name, root in _browser_dirs().items():
        if not root.is_dir():
            continue
        target = root / "NativeMessagingHosts" / (HOST_NAME + ".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding="utf-8")
        done.append(name)
    return done


def disconnect() -> list[str]:
    done = []
    if os_name() == "windows":
        import winreg  # type: ignore
        for name, key in _WIN_KEYS.items():
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key + "\\" + HOST_NAME)
                done.append(name)
            except OSError:
                continue
        return done
    for name, root in _browser_dirs().items():
        target = root / "NativeMessagingHosts" / (HOST_NAME + ".json")
        if target.exists():
            target.unlink()
            done.append(name)
    return done


def connected() -> list[str]:
    if os_name() == "windows":
        try:
            import winreg  # type: ignore
        except ImportError:
            return []
        out = []
        for name, key in _WIN_KEYS.items():
            try:
                winreg.OpenKey(winreg.HKEY_CURRENT_USER, key + "\\" + HOST_NAME).Close()
                out.append(name)
            except OSError:
                continue
        return out
    return [n for n, r in _browser_dirs().items() if (r / "NativeMessagingHosts" / (HOST_NAME + ".json")).exists()]
