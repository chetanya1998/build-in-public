const main = document.getElementById("main");
const STATIC = ["claude.ai", "chatgpt.com", "chat.openai.com"];
const KIND_LABEL = { chat: "AI chat", board: "Whiteboard or diagram", page: "Doc or page" };

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  Object.entries(attrs || {}).forEach(([k, v]) => (k === "class" ? (e.className = v) : e.setAttribute(k, v)));
  kids.forEach((k) => e.append(k));
  return e;
}
const ask = (msg) => new Promise((res) => chrome.runtime.sendMessage(msg, (r) => res(chrome.runtime.lastError ? { ok: false } : r || { ok: false })));
const button = (label, cls, fn) => { const b = el("button", { class: cls || "" }, label); b.addEventListener("click", fn); return b; };

async function currentTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let host = "";
  try { const u = new URL(tab.url); if (u.protocol === "https:") host = u.hostname; } catch (e) {}
  return { tab, host };
}

async function show(note) {
  const r = await ask({ type: "sync" });
  main.textContent = "";
  if (!r || r.error === "not-connected") {
    main.append(
      el("p", {}, el("span", { class: "dot off" }), "Not connected to Build Your Product in Public yet."),
      el("p", { class: "muted" }, "Open the Build in Public app, or in a terminal run:"),
      el("p", {}, el("code", {}, "buildinpublic ideas connect")));
    return;
  }
  if (!r.enabled) {
    main.append(el("p", {}, el("span", { class: "dot off" }), "Think in Public is switched off."),
      el("p", {}, el("code", {}, "buildinpublic ideas on")));
    return;
  }
  if (note) main.append(el("p", { class: "note" }, note));
  const s = r.stats || {};
  main.append(
    el("p", {}, el("span", { class: r.paused ? "dot off" : "dot" }), r.paused ? "Paused: I'm not reading anything." : "I'm on, and I ask before keeping anything."),
    el("div", { class: "stat" },
      el("div", {}, el("b", {}, String(s.today || 0)), el("span", { class: "muted" }, "kept today")),
      el("div", {}, el("b", {}, String(s.chats || 0)), el("span", { class: "muted" }, "kept in all"))));

  // ---- this tab
  const { tab, host } = await currentTab();
  const sites = r.sites || [];
  const here = sites.find((x) => x.host === host || (host === "chat.openai.com" && x.host === "chatgpt.com"));
  const sec = el("section", {});
  if (!host) {
    sec.append(el("p", { class: "muted" }, "Open a chat, whiteboard or doc to use Bip there."));
  } else if (here) {
    sec.append(el("h2", {}, host), el("p", { class: "muted" }, `On, as ${KIND_LABEL[here.kind] || here.kind}.`));
    if (here.kind !== "chat") sec.append(button("📸 Snap this board", "primary", async () => {
      const x = await ask({ type: "snap" });
      show(x && x.saved ? "Snapped! It's in your dashboard." : (x && x.error) || "Couldn't snap this tab.");
    }), el("p", { class: "muted tiny" }, "Shortcut: Alt+Shift+B"));
    if (!STATIC.includes(host)) sec.append(button("Turn Bip off here", "", async () => {
      await ask({ type: "remove_site", host });
      show(`Bip is off on ${host}.`);
    }));
  } else {
    const st = await ask({ type: "site_status", host });
    if (st.blocked) {
      sec.append(el("h2", {}, host), el("p", { class: "muted" }, "Bip never works on sign-in, email, banking or password sites."));
    } else {
      const select = el("select", { "aria-label": "What kind of site is this?" },
        ...Object.entries(KIND_LABEL).map(([k, v]) => { const o = el("option", { value: k }, v); if (k === (st.kind || "board")) o.selected = true; return o; }));
      sec.append(el("h2", {}, `Use Bip on ${host}?`),
        el("p", { class: "muted" }, "For brainstorming here: whiteboards, diagrams, docs or another AI chat. Bip still asks before keeping each one, and never reads what you type."),
        el("label", { class: "muted" }, "This is a ", select),
        button(`Allow ${host}`, "primary", async () => {
          // The browser shows its own prompt; nothing changes unless you say yes there.
          // The background finishes the job, since this popup may close while the prompt is open.
          await ask({ type: "want_site", host, kind: select.value, name: st.name || host, tabId: tab.id });
          const ok = await chrome.permissions.request({ origins: [`https://${host}/*`] });
          if (!ok) return show("No change: the browser permission wasn't given.");
          setTimeout(() => show(`Bip is on for ${host}.`), 600);
        }));
    }
  }
  main.append(sec);
  main.append(el("p", { class: "muted tiny" }, "Saw a post go viral? On X, LinkedIn, Reddit, Threads or Bluesky, right-click it and choose ",
    el("b", {}, "Save this post as a trend"), "."));

  // ---- sites chosen in the dashboard that still need the browser's OK
  const pending = (r.pending || []).filter((p) => p.host !== host);
  if (pending.length) {
    main.append(el("section", {}, el("h2", {}, "Waiting for your OK"),
      el("p", { class: "muted" }, pending.map((p) => p.name).join(", ")),
      button("Allow in this browser", "", async () => {
        const ok = await chrome.permissions.request({ origins: pending.map((p) => `https://${p.host}/*`) });
        show(ok ? "Done." : "No change.");
      })));
  }

  main.append(el("section", {}, button(r.paused ? "Resume Bip" : "Pause Bip", r.paused ? "primary" : "", async () => {
    await ask({ type: "pause", paused: !r.paused }); show();
  })));
}

show();
