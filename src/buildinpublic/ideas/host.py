"""Native messaging host: the only way the browser extension talks to Bip.

The browser starts this process itself and talks over stdin/stdout, so no
network port is ever opened. Each message is a 4-byte little-endian length
followed by that many bytes of JSON.
"""
from __future__ import annotations

import json
import struct
import sys

from . import store

HOST_NAME = "com.buildinpublic.ideas"
# The extension ships with a fixed key, so it gets this ID wherever it's loaded.
EXTENSION_IDS = ["fdioajgblnhdknjacoddklaljhfaemkj"]
MAX_IN = 32 * 1024 * 1024


def allowed_caller(argv: list[str]) -> bool:
    """Chrome-family browsers pass the caller as chrome-extension://<id>/."""
    for a in argv:
        if a.startswith("chrome-extension://"):
            return a[len("chrome-extension://"):].strip("/") in EXTENSION_IDS
    return False


def _on_sites() -> list[dict]:
    return [{"host": r["host"], "kind": r["kind"], "name": r["name"], "built_in": r["built_in"]}
            for r in store.sites() if r["on"] and store.site_allowed(r["host"])]


def handle(msg: dict) -> dict:
    t = msg.get("type")
    site = str(msg.get("site") or "")
    chat = str(msg.get("chat") or "")
    if t == "hello":
        store.prune()
        s = store.settings()
        return {"ok": True, "enabled": bool(s.get("enabled")), "paused": store.consent()["paused"],
                "sites": _on_sites(), "stats": store.stats()}
    if t == "pause":
        store.set_paused(bool(msg.get("paused")))
        return {"ok": True, "paused": store.consent()["paused"]}
    if t in ("allow_site", "remove_site"):
        # Sent from the popup, only after the user said yes (or removed it) in the browser.
        try:
            r = store.set_site(str(msg.get("host") or ""), t == "allow_site", msg.get("kind"), msg.get("name"))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "site": r, "sites": _on_sites()}
    if t == "site_status":
        host = store.normalize_host(str(msg.get("host") or ""))
        info = store.site_info(host)
        return {"ok": True, "host": host, "allowed": store.site_allowed(host), "blocked": store.blocked(host),
                "valid": store.valid_host(host), "kind": (info or {}).get("kind"), "name": (info or {}).get("name")}
    if t == "trend":
        # You right-clicked a post and chose "Save this post as a trend". Only social sites, never blocked ones.
        from .. import viral
        if store.blocked(site) or viral.HOSTS.get(site) is None:
            return {"ok": False, "error": "Bip saves trends from X, LinkedIn, Reddit, Threads and Bluesky"}
        try:
            r = viral.add(str(msg.get("text") or ""), viral.HOSTS[site], str(msg.get("url") or ""),
                          msg.get("metrics") or {}, source="saved", media=bool(msg.get("media")))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "id": r["id"], "pattern": r["pattern_name"]}
    # Everything below is about one page on one site: the site must be allowed.
    if not store.site_allowed(site):
        return {"ok": False, "error": "site not allowed"}
    kind = store.site_info(site)["kind"]
    if t == "check":
        return {"ok": True, "kind": kind,
                "decision": store.decide(site, chat, bool(msg.get("temporary")), str(msg.get("url") or ""))}
    if t == "answer":
        try:
            return {"ok": True, "kind": kind, "decision": store.answer(site, chat, str(msg.get("choice")))}
        except ValueError as e:
            return {"ok": False, "error": str(e)}
    if t == "chat":
        r = store.save_chat(site, chat, msg.get("title", ""), msg.get("url", ""),
                            msg.get("messages"), bool(msg.get("temporary")))
        return {"ok": True, **r}
    if t == "snap":
        return {"ok": True, **store.save_snapshot(site, chat, msg.get("title", ""), msg.get("url", ""),
                                                   msg.get("png", ""))}
    if t == "forget":
        return {"ok": True, "forgot": store.forget(site, chat)}
    return {"ok": False, "error": f"unknown message: {t}"}


def read_message(stream) -> dict | None:
    raw = stream.read(4)
    if len(raw) < 4:
        return None
    (n,) = struct.unpack("<I", raw)
    if n > MAX_IN:
        return {"type": "too-big"}
    data = stream.read(n)
    try:
        msg = json.loads(data.decode("utf-8"))
    except ValueError:
        return {"type": "bad-json"}
    return msg if isinstance(msg, dict) else {"type": "bad-json"}


def write_message(stream, obj: dict) -> None:
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    stream.write(struct.pack("<I", len(data)))
    stream.write(data)
    stream.flush()


def run(argv: list[str] | None = None, stdin=None, stdout=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    if not allowed_caller(argv):
        write_message(stdout, {"ok": False, "error": "unknown caller"})
        return 1
    while True:
        msg = read_message(stdin)
        if msg is None:
            return 0
        try:
            reply = handle(msg)
        except Exception as e:  # never crash the pipe: the extension shows the error
            reply = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        write_message(stdout, reply)
