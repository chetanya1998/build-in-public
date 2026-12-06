// Bip's go-between: chat pages, boards and the popup on one side, the local host on the other.
//
// Two locks decide where Bip may run:
//  1. the browser: claude.ai and chatgpt.com from the manifest, and any other site only
//     after the user said yes to the browser's own permission prompt;
//  2. the local host: it re-checks the site on every message against the user's list.
// The site is always taken from the sender's real URL, never from the message.
const HOST = "com.buildinpublic.ideas";
const STATIC = ["claude.ai", "chatgpt.com", "chat.openai.com"];
const SCRIPTS = ["bipimg.js", "sites.js", "content.js"];
const PAGE_TYPES = ["check", "answer", "chat", "forget", "pause"];
const POPUP_TYPES = ["hello", "pause", "want_site", "remove_site", "site_status", "snap", "sync"];
// Sites the popup asked for: finished when the browser reports the permission, because
// the popup itself may close while the browser's prompt is open.
const wanted = new Map();

function toHost(msg) {
  return new Promise((resolve) => {
    chrome.runtime.sendNativeMessage(HOST, msg, (reply) => {
      const err = chrome.runtime.lastError;
      if (err) resolve({ ok: false, error: "not-connected", detail: err.message });
      else resolve(reply || { ok: false, error: "no reply" });
    });
  });
}

const originOf = (host) => `https://${host}/*`;
const hostOf = (url) => { try { const u = new URL(url); return u.protocol === "https:" ? u.hostname : ""; } catch (e) { return ""; } };

async function granted(host) {
  if (STATIC.includes(host)) return true;
  try { return await chrome.permissions.contains({ origins: [originOf(host)] }); } catch (e) { return false; }
}

// Make the registered content scripts match the user's list (and the browser's permissions).
async function sync() {
  const r = await toHost({ type: "hello" });
  if (!r.ok) return r;
  const wanted = (r.sites || []).filter((s) => !STATIC.includes(s.host));
  const have = await chrome.scripting.getRegisteredContentScripts();
  const pending = [];
  for (const s of wanted) {
    const id = "bip-" + s.host;
    if (!(await granted(s.host))) { pending.push(s); continue; }
    if (!have.find((h) => h.id === id)) {
      await chrome.scripting.registerContentScripts([{ id, matches: [originOf(s.host)], js: SCRIPTS,
        runAt: "document_idle", persistAcrossSessions: true }]).catch(() => {});
    }
  }
  const keep = new Set(wanted.map((s) => "bip-" + s.host));
  for (const h of have) {
    if (!keep.has(h.id)) {
      await chrome.scripting.unregisterContentScripts({ ids: [h.id] }).catch(() => {});
      await chrome.permissions.remove({ origins: [originOf(h.id.slice(4))] }).catch(() => {});
    }
  }
  return { ...r, pending };
}

async function inject(tabId) {
  await chrome.scripting.executeScript({ target: { tabId }, files: SCRIPTS }).catch(() => {});
}

async function snap(tab) {
  const host = hostOf(tab && tab.url);
  if (!host || !(await granted(host))) return { ok: false, error: "Bip isn't allowed on this site" };
  // Ask the page first: never snap a sign-in page or a visible password field.
  const page = await chrome.tabs.sendMessage(tab.id, { type: "bip-snap-check" }).catch(() => null);
  if (!page || !page.ok) return { ok: false, error: (page && page.reason) || "Reload the page, then try again" };
  const png = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "png" }).catch((e) => null);
  if (!png) return { ok: false, error: "The browser didn't allow a snapshot of this tab" };
  return toHost({ type: "snap", site: host, chat: page.chat, title: page.title, url: tab.url, png });
}

async function finishAllow(host) {
  const w = wanted.get(host);
  if (!w) return { ok: false };
  wanted.delete(host);
  const r = await toHost({ type: "allow_site", host, kind: w.kind, name: w.name });
  if (!r.ok) { await chrome.permissions.remove({ origins: [originOf(host)] }).catch(() => {}); return r; }
  await sync();
  if (w.tabId) await inject(w.tabId);
  return r;
}

// The user said yes in the browser's prompt (from the popup, or for sites picked in the dashboard).
chrome.permissions.onAdded.addListener(async (p) => {
  for (const o of p.origins || []) {
    const host = hostOf(o.replace("/*", "/"));
    if (wanted.has(host)) await finishAllow(host);
  }
  sync();
});

chrome.runtime.onInstalled.addListener(() => sync());
chrome.runtime.onStartup.addListener(() => sync());

chrome.commands.onCommand.addListener(async (command, tab) => {
  if (command !== "snap-board") return;
  const r = await snap(tab);
  if (tab && tab.id) chrome.tabs.sendMessage(tab.id, { type: "bip-snapped", ok: !!(r && r.saved), error: r && r.error }).catch(() => {});
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg.type !== "string") return false;
  const fromPopup = !sender.tab && sender.url && sender.url.startsWith(chrome.runtime.getURL(""));
  if (fromPopup && POPUP_TYPES.includes(msg.type)) {
    (async () => {
      if (msg.type === "sync") return sync();
      if (msg.type === "snap") {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        return snap(tab);
      }
      if (msg.type === "want_site") {
        wanted.set(msg.host, { kind: msg.kind, name: msg.name, tabId: msg.tabId });
        if (await granted(msg.host)) return finishAllow(msg.host);   // already granted earlier
        return { ok: true, waiting: true };
      }
      if (msg.type === "remove_site") {
        const r = await toHost({ type: "remove_site", host: msg.host });
        await sync();
        return r;
      }
      return toHost({ type: msg.type, paused: msg.paused, host: msg.host });
    })().then(sendResponse);
    return true;
  }
  const host = hostOf(sender.url || (sender.tab && sender.tab.url) || "");
  if (!sender.tab || !host || !PAGE_TYPES.includes(msg.type)) { sendResponse({ ok: false, error: "refused" }); return false; }
  granted(host).then((ok) => {
    if (!ok) return sendResponse({ ok: false, error: "refused" });
    toHost({ ...msg, site: host }).then(sendResponse);
  });
  return true;
});
