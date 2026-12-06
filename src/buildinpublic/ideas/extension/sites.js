// How to read each allowed site. Selectors change when sites ship new UI, so they all
// live here, each with a fallback.
//
// Safety rules every reader follows:
//  - never read form fields: <input>, <textarea>, <select>, anything contenteditable,
//    and never anything inside them (that's where passwords, keys and drafts live);
//  - only read what the page already shows as text.
(function () {
  if (window.BipSites) return;
  const FIELDS = 'input, textarea, select, [contenteditable=""], [contenteditable="true"], [role="textbox"], ' +
                 '[type="password"], [autocomplete*="password"], [autocomplete*="cc-"], script, style, noscript, ' +
                 'nav, header, footer, [aria-hidden="true"], [hidden]';

  // Visible text of an element, skipping form fields and anything inside them.
  function safeText(el) {
    if (!el || el.closest(FIELDS)) return "";
    const parts = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const p = node.parentElement;
        if (!p || p.closest(FIELDS)) return NodeFilter.FILTER_REJECT;
        return node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      },
    });
    let n, total = 0;
    while ((n = walker.nextNode()) && total < 60000) { parts.push(n.nodeValue.trim()); total += n.nodeValue.length; }
    return parts.join(" ").replace(/[ \t]+/g, " ").trim();
  }

  function hashId(s) {
    let h1 = 0x811c9dc5, h2 = 0;
    for (let i = 0; i < s.length; i++) { h1 = Math.imul(h1 ^ s.charCodeAt(i), 16777619); h2 = (h2 * 31 + s.charCodeAt(i)) | 0; }
    return "p-" + (h1 >>> 0).toString(36) + (h2 >>> 0).toString(36);
  }

  const chatgpt = {
    kind: "chat",
    chatId(loc) { const m = loc.pathname.match(/\/c\/([A-Za-z0-9_-]{6,80})/); return m ? m[1] : ""; },
    temporary(loc) { return /temporary-chat=true/.test(loc.search); },
    streaming(doc) { return !!doc.querySelector('[data-testid="stop-button"], button[aria-label*="Stop" i]'); },
    messages(doc) {
      const out = [];
      doc.querySelectorAll("[data-message-author-role]").forEach((el) => {
        const role = el.getAttribute("data-message-author-role");
        if (role !== "user" && role !== "assistant") return;
        const t = safeText(el.querySelector(".markdown") || el);
        if (t) out.push({ role, text: t });
      });
      return out;
    },
    title(doc) { const t = (doc.title || "").replace(/\s*[-|]\s*ChatGPT\s*$/i, "").trim(); return /^chatgpt$/i.test(t) ? "" : t; },
  };

  const claude = {
    kind: "chat",
    chatId(loc) { const m = loc.pathname.match(/\/chat\/([A-Za-z0-9_-]{6,80})/); return m ? m[1] : ""; },
    temporary(loc) { return /incognito/i.test(loc.search + loc.hash); },
    streaming(doc) { return !!doc.querySelector('[data-is-streaming="true"]'); },
    messages(doc) {
      const out = [];
      doc.querySelectorAll('[data-testid="user-message"], [data-is-streaming]').forEach((el) => {
        if (el.matches('[data-testid="user-message"]')) {
          const t = safeText(el);
          if (t) out.push({ role: "user", text: t });
        } else {
          const t = safeText(el.querySelector(".font-claude-response, .font-claude-message") || el);
          if (t) out.push({ role: "assistant", text: t });
        }
      });
      return out;
    },
    title(doc) { const t = (doc.title || "").replace(/\s*[-|]\s*Claude\s*$/i, "").trim(); return /^claude$/i.test(t) ? "" : t; },
  };

  const gemini = {
    kind: "chat",
    chatId(loc) { const m = loc.pathname.match(/\/app\/([A-Za-z0-9_-]{6,80})/); return m ? m[1] : ""; },
    temporary() { return false; },
    streaming(doc) { return !!doc.querySelector('[aria-label*="Stop" i][aria-busy="true"], .stop-icon'); },
    messages(doc) {
      const out = [];
      doc.querySelectorAll("user-query, model-response").forEach((el) => {
        const t = safeText(el.querySelector(".query-text, message-content") || el);
        if (t) out.push({ role: el.tagName.toLowerCase() === "user-query" ? "user" : "assistant", text: t });
      });
      return out;
    },
    title(doc) { return (doc.title || "").replace(/\s*[-|]\s*Gemini\s*$/i, "").replace(/^Gemini$/i, "").trim(); },
  };

  // Any page the user allowed: one block of its visible text, per address.
  function generic(kind) {
    return {
      kind,
      chatId(loc) { return hashId(loc.hostname + loc.pathname + loc.hash); },
      temporary() { return false; },
      streaming() { return false; },
      messages(doc) {
        const main = doc.querySelector("main, [role=main], article") || doc.body;
        const t = safeText(main);
        return t ? [{ role: "page", text: t }] : [];
      },
      title(doc) { return (doc.title || "").trim(); },
    };
  }

  // Excalidraw keeps the open drawing in localStorage: read just the words on the board.
  const excalidraw = Object.assign(generic("board"), {
    messages(doc) {
      let els = [];
      try { els = JSON.parse(localStorage.getItem("excalidraw") || "[]"); } catch (e) {}
      const words = (Array.isArray(els) ? els : [])
        .filter((e) => e && !e.isDeleted && e.type === "text" && e.text)
        .sort((a, b) => (a.y - b.y) || (a.x - b.x))
        .map((e) => String(e.text).trim());
      const shapes = (Array.isArray(els) ? els : []).filter((e) => e && !e.isDeleted && e.type !== "text").length;
      if (!words.length && !shapes) return [];
      return [{ role: "page", text: `Board with ${shapes} shapes. Text on it:\n` + words.join("\n") }];
    },
    title(doc) { return (doc.title || "Excalidraw").trim(); },
  });

  const SPECIFIC = { "claude.ai": claude, "chatgpt.com": chatgpt, "chat.openai.com": chatgpt,
                     "gemini.google.com": gemini, "excalidraw.com": excalidraw };
  const api = {
    SITES: SPECIFIC,
    forHost: (h) => SPECIFIC[h] || null,
    // kind comes from the user's list ("chat" | "board" | "page") for sites without their own reader
    forKind: (h, kind) => SPECIFIC[h] || generic(kind === "chat" ? "page" : kind || "page"),
    safeText,
    FIELDS,
  };
  if (typeof module !== "undefined") module.exports = api;
  else window.BipSites = api;
})();
