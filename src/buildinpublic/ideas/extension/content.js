// Runs on claude.ai and chatgpt.com (manifest), and on sites the user allowed in the browser.
// Asks once per chat or board whether to keep it, then sends snapshots of kept ones to
// Bip's local host.
//
// It never records keys or reads what you type: the keyboard listener below only notes
// *when* you last typed, so Bip doesn't interrupt you, and the readers in sites.js skip
// every form field.
(function () {
  if (window.__bipContent) return;
  window.__bipContent = true;
  if (!window.BipSites || location.protocol !== "https:") return;

  const SENSITIVE = /\/(log-?in|sign-?in|sign-?up|auth|oauth|sso|password|reset|verify|checkout|billing|payment)(\/|$)/i;
  const ASK_AFTER_IDLE_MS = 6000;     // never ask while you're typing or reading a reply
  const BOARD_ASK_AFTER_MS = 60000;   // boards and pages: only once you've worked there a minute
  const SNAPSHOT_QUIET_MS = 3000;
  const loadedAt = Date.now();
  let site = window.BipSites.forHost(location.hostname);   // null until the host tells us the kind
  let kind = site ? site.kind : "";
  let chatId = "";
  let decision = "";                  // capture | ask | skip | "" (unknown)
  let laterFor = "";
  let lastSentDigest = "";
  let lastInput = Date.now();
  let quietTimer = null;
  let connected = true;

  const sensitivePage = () => SENSITIVE.test(location.pathname) ||
    !!document.querySelector('input[type="password"]:not([hidden])');
  const appName = () => ({ "claude.ai": "Claude", "chatgpt.com": "ChatGPT", "chat.openai.com": "ChatGPT" })[location.hostname]
    || location.hostname.replace(/^www\./, "");

  const send = (msg) => new Promise((res) => {
    try { chrome.runtime.sendMessage(msg, (r) => res(chrome.runtime.lastError ? { ok: false } : r || { ok: false })); }
    catch (e) { res({ ok: false }); }   // extension reloaded: stay silent
  });

  // ------------------------------------------------------------ UI (closed shadow DOM)
  const hostEl = document.createElement("div");
  hostEl.style.cssText = "position:fixed;right:20px;bottom:96px;z-index:2147483646;";
  const root = hostEl.attachShadow({ mode: "closed" });
  root.innerHTML = `
    <style>
      :host { all: initial; }
      * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
      .wrap { display:flex; flex-direction:column; align-items:flex-end; gap:8px; }
      .bubble { width: 290px; background:#fffaf5; color:#2b2118; border:1px solid #f0dccb; border-radius:16px;
        padding:14px 14px 12px; box-shadow:0 10px 30px rgba(60,30,10,.18); font-size:13.5px; line-height:1.45;
        animation: pop .18s ease-out; }
      .bubble p { margin:0 0 10px; }
      .bubble b { font-weight:650; }
      .row { display:flex; gap:6px; flex-wrap:wrap; }
      button { all:unset; cursor:pointer; padding:6px 10px; border-radius:999px; font-size:12.5px; font-weight:600;
        border:1px solid #e6cdb8; background:#fff; color:#5a3a22; }
      button.primary { background:#ff8a5c; border-color:#ff8a5c; color:#fff; }
      button:hover { filter:brightness(.96); }
      button:focus-visible { outline:2px solid #2b6cb0; outline-offset:2px; }
      .small { font-size:11.5px; color:#8a6a52; margin-top:8px; display:flex; gap:10px; flex-wrap:wrap; }
      .small button { border:none; background:none; padding:0; font-weight:500; text-decoration:underline; color:#8a6a52; }
      kbd { font: 11px ui-monospace, monospace; background:#f3e6da; padding:1px 4px; border-radius:4px; }
      .bip { width:60px; height:60px; cursor:pointer; filter: drop-shadow(0 4px 8px rgba(0,0,0,.18));
        transition: transform .15s; background:none; border:none; padding:0; }
      .bip:hover { transform: translateY(-2px); }
      .bip img { width:100%; height:100%; display:block; }
      .eye { position:absolute; right:-2px; bottom:2px; width:16px; height:16px; border-radius:50%;
        background:#2f9e6b; border:2px solid #fff; display:none; }
      .bipbox { position:relative; }
      .bipbox.watching .eye { display:block; }
      .hidden { display:none !important; }
      @keyframes pop { from { transform: translateY(6px) scale(.97); opacity:0 } to { transform:none; opacity:1 } }
      @media (prefers-color-scheme: dark) {
        .bubble { background:#2a211b; color:#f6e9de; border-color:#4a382b; }
        button { background:#3a2d24; color:#f6e9de; border-color:#5a4535; }
        .small, .small button { color:#c9b2a0; }
        kbd { background:#3a2d24; }
      }
    </style>
    <div class="wrap">
      <div class="bubble hidden" id="ask" role="dialog" aria-label="Bip asks whether to keep this page">
        <p id="askText"></p>
        <div class="row">
          <button class="primary" data-choice="yes" id="yes"></button>
          <button data-choice="no">Not this one</button>
        </div>
        <div class="small">
          <button data-choice="always" id="always"></button>
          <button data-choice="never" id="never"></button>
          <button data-choice="later">Later</button>
        </div>
      </div>
      <div class="bubble hidden" id="menu" role="dialog" aria-label="Bip is keeping this page">
        <p id="menuText"></p>
        <div class="row">
          <button data-act="stop">Stop keeping it</button>
          <button data-act="pause">Pause Bip</button>
        </div>
      </div>
      <div class="bubble hidden" id="toast" role="status"></div>
      <div class="bipbox hidden" id="bipbox">
        <button class="bip" id="bip" aria-label="Bip"><img id="bipImg" alt=""></button>
        <span class="eye" title="Bip is keeping this page"></span>
      </div>
    </div>`;
  const $ = (id) => root.getElementById(id);
  const img = (mood) => (window.BipImg && window.BipImg[mood]) || "";
  const noun = () => (kind === "chat" ? "chat" : kind === "board" ? "board" : "page");

  function labels() {
    $("yes").textContent = `Keep this ${noun()}`;
    $("always").textContent = `Keep all my ${appName()} ${noun()}s`;
    $("never").textContent = `Never on ${appName()}`;
    const snapTip = kind === "board" ? " Snap a picture any time with <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>B</kbd>." : "";
    $("menuText").innerHTML = `I'm keeping this ${noun()} for your posts. It stays on your computer.${snapTip}`;
  }

  function mount() { if (!hostEl.isConnected) document.documentElement.appendChild(hostEl); }

  function render() {
    const asking = decision === "ask" && laterFor !== chatId && readyToAsk();
    const watching = decision === "capture";
    $("ask").classList.toggle("hidden", !asking);
    if (!watching) $("menu").classList.add("hidden");
    $("bipbox").classList.toggle("hidden", !(asking || watching));
    $("bipbox").classList.toggle("watching", watching);
    const want = img(asking ? "thinking" : "notebook");
    if ($("bipImg").getAttribute("src") !== want) $("bipImg").src = want;
    if (asking) {
      const p = $("askText");
      const t = topic();
      if (p.dataset.topic !== t + kind) {
        p.dataset.topic = t + kind;
        labels();
        p.textContent = kind === "chat" ? "Looks like you're exploring " : `Looks like you're working on `;
        const b = document.createElement("b");
        b.textContent = t;
        p.append(b, `. Want me to keep this ${noun()} for your build-in-public posts?`);
      }
    }
    if (asking || watching) mount();
  }

  function topic() {
    const t = site.title(document);
    if (t) return `“${t.slice(0, 80)}”`;
    const first = site.messages(document).find((m) => m.role !== "assistant");
    const s = first ? first.text.replace(/\s+/g, " ").slice(0, 70) : "";
    return s ? `“${s}${first.text.length > 70 ? "…" : ""}”` : `this ${noun()}`;
  }

  function readyToAsk() {
    if (sensitivePage() || site.streaming(document) || Date.now() - lastInput < ASK_AFTER_IDLE_MS) return false;
    if (kind === "chat") return site.messages(document).some((m) => m.role === "assistant" || m.role === "page");
    return Date.now() - loadedAt >= BOARD_ASK_AFTER_MS && site.messages(document).length > 0;
  }

  function toast(text) {
    const t = $("toast");
    t.textContent = text;
    t.classList.remove("hidden");
    mount();
    setTimeout(() => t.classList.add("hidden"), 3500);
  }

  root.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "bip") { $("menu").classList.toggle("hidden", decision !== "capture" || !$("menu").classList.contains("hidden")); return; }
    const choice = b.dataset.choice;
    if (choice === "later") { laterFor = chatId; render(); return; }
    if (choice) {
      const r = await send({ type: "answer", chat: chatId, choice });
      if (r.ok) decision = r.decision;
      render();
      if (decision === "capture") snapshot(true);
      return;
    }
    if (b.dataset.act === "stop") {
      const r = await send({ type: "answer", chat: chatId, choice: "no" });
      if (r.ok) decision = r.decision;
      render();
    } else if (b.dataset.act === "pause") {
      const r = await send({ type: "pause", paused: true });
      if (r.ok) decision = "skip";      // resume from the Bip button in the toolbar or the dashboard
      render();
    }
  });

  // From the background: the toolbar button or Alt+Shift+B wants a snapshot of this board.
  chrome.runtime.onMessage.addListener((msg, sender, reply) => {
    if (sender.id !== chrome.runtime.id || !msg) return false;
    if (msg.type === "bip-snap-check") {
      if (!site || !chatId) reply({ ok: false, reason: "Bip isn't ready on this page yet" });
      else if (sensitivePage()) reply({ ok: false, reason: "Bip never snaps sign-in, password or payment pages" });
      else {
        $("bipbox").classList.add("hidden");   // step out of the shot
        $("ask").classList.add("hidden");
        $("menu").classList.add("hidden");
        setTimeout(() => reply({ ok: true, chat: chatId, title: site.title(document) }), 120);
        return true;
      }
    } else if (msg.type === "bip-snapped") {
      if (msg.ok) { decision = "capture"; render(); toast("Snapped! I kept a picture of this board."); }
      else toast(msg.error || "Couldn't snap this one.");
    }
    return false;
  });

  // ------------------------------------------------------------ capture loop
  function digest(msgs) {
    let h = 0;
    const s = JSON.stringify(msgs);
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
    return `${msgs.length}:${h}`;
  }

  async function snapshot(force) {
    if (decision !== "capture" || !site || site.streaming(document) || sensitivePage()) return;
    const messages = site.messages(document);
    if (!messages.length) return;
    const d = digest(messages);
    if (!force && d === lastSentDigest) return;
    const r = await send({ type: "chat", chat: chatId, title: site.title(document), url: location.href,
                           messages, temporary: site.temporary(location, document) });
    if (r.ok) lastSentDigest = d;
  }

  async function onPageChange() {
    if (!connected) return;
    const probe = site || window.BipSites.forKind(location.hostname, "page");
    const id = probe.chatId(location);
    if (id === chatId) return;
    chatId = id; decision = ""; lastSentDigest = "";
    render();
    if (!id) return;
    const r = await send({ type: "check", chat: id, url: location.href, temporary: probe.temporary(location, document) });
    if (!r.ok) { if (r.error === "not-connected") connected = false; decision = "skip"; render(); return; }
    if (chatId !== id) return;          // navigated away meanwhile
    if (!site || site.kind !== r.kind) { kind = r.kind; site = window.BipSites.forKind(location.hostname, kind); }
    kind = r.kind || kind;
    decision = r.decision;
    labels();
    render();
    snapshot(false);
  }

  function tick() {
    onPageChange();
    if (decision === "ask") render();
    clearTimeout(quietTimer);
    quietTimer = setTimeout(() => { snapshot(false); render(); }, SNAPSHOT_QUIET_MS);
  }

  // Only the time of your last keystroke is kept, never the key.
  ["keydown", "input", "compositionstart", "pointerdown"].forEach((ev) =>
    document.addEventListener(ev, () => { lastInput = Date.now(); }, { capture: true, passive: true }));
  new MutationObserver(() => { clearTimeout(quietTimer); quietTimer = setTimeout(tick, SNAPSHOT_QUIET_MS); })
    .observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  setInterval(() => { onPageChange(); if (decision === "ask") render(); }, 1500);
  document.addEventListener("visibilitychange", () => { if (document.hidden) snapshot(false); });
  tick();
})();
