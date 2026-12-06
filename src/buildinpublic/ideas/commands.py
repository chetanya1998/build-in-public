"""`buildinpublic ideas ...`: Think in Public (Beta) from the command line."""
from __future__ import annotations

import argparse
import sys

from ..core import clip, load_config, save_config
from . import host, install, store


def _set_enabled(on: bool) -> None:
    cfg = load_config()
    cfg.setdefault("ideas", {})["enabled"] = on
    save_config(cfg)


def connect(_a) -> None:
    browsers = install.connect()
    _set_enabled(True)
    ext = install.extension_dir()
    if browsers:
        print("Bip can now talk to: " + ", ".join(browsers))
    else:
        print("No Chrome, Edge, Brave, Arc or Chromium profile found. Install one and run this again.")
    print(f"""
Think in Public is on (Beta). One more step, once per browser:
  1. Open chrome://extensions (edge://extensions, brave://extensions)
  2. Turn on Developer mode
  3. Click "Load unpacked" and choose:
     {ext}

Bip then runs only on claude.ai and chatgpt.com, and asks before keeping each chat.
Turn it off any time with: buildinpublic ideas off""")


def disconnect(_a) -> None:
    gone = install.disconnect()
    _set_enabled(False)
    print("Disconnected from: " + (", ".join(gone) or "no browsers") + ". Your kept chats are still in "
          f"{store.ideas_home()}.")


def status(_a) -> None:
    s = store.settings()
    c = store.consent()
    st = store.stats()
    print(f"Think in Public (Beta): {'on' if s.get('enabled') else 'off'}{', paused' if c['paused'] else ''}")
    print("Sites:      " + ", ".join(x for x in ("claude.ai", "chatgpt.com") if store.site_allowed(x)))
    print("Browsers:   " + (", ".join(install.connected()) or "none (run: buildinpublic ideas connect)"))
    for site, ans in c["sites"].items():
        print(f"            {site}: {'keep every chat' if ans == store.SITE_ALWAYS else 'never'}")
    print(f"Chats kept: {st['chats']} ({st['today']} today)")
    print("Extension:  " + str(install.extension_dir()))


def list_(a) -> None:
    rows = store.chats()[: a.limit]
    if not rows:
        print("No chats kept yet. Open claude.ai or chatgpt.com, and say yes when Bip asks.")
        return
    for r in rows:
        print(f"{r['id'][:8]}  {r['updated'][:16].replace('T', ' ')}  {r['app']:<7}  "
              f"{len(r['messages']):>3} msgs  {clip(r['title'], 60)}")


def show(a) -> None:
    r = store.find_chat(a.id)
    if not r:
        sys.exit(f"No kept chat matches {a.id!r}.")
    print(f"# {r['title']}\n{r['app']} · {r['url']} · updated {r['updated']}\n")
    for m in r["messages"]:
        who = "You" if m["role"] == "user" else r["app"]
        print(f"## {who}\n{m['text']}\n")


def forget(a) -> None:
    r = store.find_chat(a.id)
    if not r:
        sys.exit(f"No kept chat matches {a.id!r}.")
    store.forget(r["site"], r["id"])
    store.answer(r["site"], r["id"], store.NO)
    print(f"Forgot {r['title']!r}. Bip won't keep that chat again.")


def site(a) -> None:
    if a.choice == "ask":
        store.reset_site(a.site)
        print(f"Bip will ask again for each chat on {a.site}.")
        return
    cfg = load_config()
    sites = set(cfg.setdefault("ideas", {}).get("sites") or store.settings()["sites"])
    (sites.add if a.choice == "on" else sites.discard)(a.site)
    cfg["ideas"]["sites"] = sorted(sites)
    save_config(cfg)
    print(f"{a.site}: {a.choice}")


def register(sub) -> None:
    p = sub.add_parser("ideas", help="Think in Public (Beta): keep brainstorming from claude.ai and chatgpt.com")
    s = p.add_subparsers(dest="ideas_cmd", required=True)
    s.add_parser("connect", help="link the Bip browser extension and switch this on").set_defaults(fn=connect)
    s.add_parser("disconnect", help="unlink the browser extension and switch this off").set_defaults(fn=disconnect)
    s.add_parser("on", help="switch Think in Public on").set_defaults(fn=lambda a: (_set_enabled(True), print("on")))
    s.add_parser("off", help="switch it off: Bip reads nothing").set_defaults(fn=lambda a: (_set_enabled(False), print("off")))
    s.add_parser("pause", help="pause Bip in every chat").set_defaults(fn=lambda a: (store.set_paused(True), print("paused")))
    s.add_parser("resume", help="resume Bip").set_defaults(fn=lambda a: (store.set_paused(False), print("resumed")))
    s.add_parser("status", help="what's on, which browsers, how many chats").set_defaults(fn=status)
    x = s.add_parser("list", help="chats Bip has kept")
    x.add_argument("--limit", type=int, default=30)
    x.set_defaults(fn=list_)
    x = s.add_parser("show", help="print a kept chat")
    x.add_argument("id", help="any part of its id, or 'latest'")
    x.set_defaults(fn=show)
    x = s.add_parser("forget", help="delete a kept chat and never keep it again")
    x.add_argument("id")
    x.set_defaults(fn=forget)
    x = s.add_parser("site", help="claude.ai | chatgpt.com: on, off, or ask again for each chat")
    x.add_argument("site", choices=["claude.ai", "chatgpt.com"])
    x.add_argument("choice", choices=["on", "off", "ask"])
    x.set_defaults(fn=site)
    # Started by the browser, which passes its own arguments: cli.main hands them over untouched.
    s.add_parser("host", help=argparse.SUPPRESS).set_defaults(fn=lambda a: sys.exit(host.run([])))
