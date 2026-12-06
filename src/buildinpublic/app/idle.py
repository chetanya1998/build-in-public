"""When Bip should ask "working on anything? want me to keep a note?".

Bip asks only when:
  - you're at the computer (the OS says there was input in the last few minutes),
  - nothing was kept for a while (no chat, board, note or coding session),
  - it isn't quiet hours, and you haven't just been asked or said "not now".
"""
from __future__ import annotations

import ctypes
import datetime as dt
import re
import subprocess

from ..core import load_config, os_name, state, save_state
from ..ideas import store

DEFAULTS = {"idle_ask_minutes": 60, "quiet_hours": "22:00-08:00", "start_at_login": False}
AWAY_SECONDS = 5 * 60


def app_settings() -> dict:
    d = dict(DEFAULTS)
    d.update(load_config().get("app") or {})
    return d


def system_idle_seconds() -> float | None:
    """Seconds since the last keyboard or mouse input anywhere, or None if unknown.
    Only the time is read, never which key or where."""
    try:
        o = os_name()
        if o == "mac":
            out = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
            return int(m.group(1)) / 1e9 if m else None
        if o == "windows":
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            li = LASTINPUTINFO()
            li.cbSize = ctypes.sizeof(li)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):  # type: ignore[attr-defined]
                return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0  # type: ignore[attr-defined]
            return None
        r = subprocess.run(["xprintidle"], capture_output=True, text=True, timeout=5)
        return int(r.stdout.strip()) / 1000.0 if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        return None


def in_quiet_hours(now: dt.datetime, spec: str) -> bool:
    m = re.match(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$", spec or "")
    if not m:
        return False
    a = int(m.group(1)) * 60 + int(m.group(2))
    b = int(m.group(3)) * 60 + int(m.group(4))
    t = now.hour * 60 + now.minute
    return (a <= t < b) if a <= b else (t >= a or t < b)


def last_kept() -> dt.datetime | None:
    """The latest thing Bip has for today's story: a kept page or note, or a coding session."""
    stamps = []
    la = store.last_activity()
    if la:
        stamps.append(la.replace(tzinfo=None) if la.tzinfo is None else la.astimezone().replace(tzinfo=None))
    try:
        from .. import journal
        metas = journal.metas_for(dt.date.today() - dt.timedelta(days=1), dt.date.today())
        ends = [m.get("ended") or m.get("started") for m in metas if m.get("ended") or m.get("started")]
        if ends:
            stamps.append(dt.datetime.fromisoformat(max(ends)).astimezone().replace(tzinfo=None))
    except (ValueError, OSError):
        pass
    return max(stamps) if stamps else None


def should_ask(now: dt.datetime, last: dt.datetime | None, started: dt.datetime, idle_s: float | None,
               cfg: dict, st: dict) -> bool:
    minutes = int(cfg.get("idle_ask_minutes") or 0)
    if minutes <= 0 or in_quiet_hours(now, cfg.get("quiet_hours", "")):
        return False
    if idle_s is not None and idle_s >= AWAY_SECONDS:      # you're away: don't talk to an empty room
        return False
    gap = dt.timedelta(minutes=minutes)
    since = max(last or started, started)          # never right after the app starts
    if now - since < gap:
        return False
    for key in ("record_asked_at", "record_snooze_until"):
        if st.get(key):
            t = dt.datetime.fromisoformat(st[key])
            if key == "record_asked_at" and now - t < gap:
                return False
            if key == "record_snooze_until" and now < t:
                return False
    return True


def check(started: dt.datetime, now: dt.datetime | None = None, notify_fn=None) -> bool:
    """Run by the app every minute. Returns True when it just asked."""
    now = now or dt.datetime.now()
    st = state()
    if not should_ask(now, last_kept(), started, system_idle_seconds(), app_settings(), st):
        return False
    st["record_asked_at"] = now.isoformat(timespec="seconds")
    st["record_pending"] = True
    save_state(st)
    if notify_fn:
        notify_fn("It's been quiet for a while. Thinking about something? Tell me in a line and I'll keep it for your posts.")
    return True


def snooze(minutes: int) -> None:
    st = state()
    st["record_pending"] = False
    st["record_snooze_until"] = (dt.datetime.now() + dt.timedelta(minutes=max(1, minutes))).isoformat(timespec="seconds")
    save_state(st)


def answered() -> None:
    st = state()
    st["record_pending"] = False
    save_state(st)
