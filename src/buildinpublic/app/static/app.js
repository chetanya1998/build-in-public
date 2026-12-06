// Build in Public dashboard: core, routing, Today, Ideas, Sites, Settings and updates.
// Screens for posts, calendar, timeline and media are in screens.js.
(() => {
  // ---------------------------------------------------------------- token + api
  const fromHash = new URLSearchParams(location.hash.replace(/^#\/?/, "").split("?")[0].includes("t=")
    ? location.hash.slice(1) : "").get("t");
  try { if (fromHash) sessionStorage.setItem("bip-token", fromHash); } catch (e) {}
  let TOKEN = fromHash; try { TOKEN = TOKEN || sessionStorage.getItem("bip-token"); } catch (e) {}
  if (fromHash) history.replaceState(null, "", location.pathname + "#/today");   // token out of the address bar

  async function api(path, body) {
    const r = await fetch(path, { method: body ? "POST" : "GET",
      headers: { "X-Bip-Token": TOKEN || "", "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(j.message || j.error || r.statusText); e.status = r.status; e.data = j; throw e; }
    return j;
  }
  const img = (mood) => `/static/img/bip-${mood}.png`;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const main = document.getElementById("main");
  function when(iso) {
    if (!iso) return "";
    const d = new Date(iso.length === 16 ? iso + ":00" : iso), now = new Date();
    if (isNaN(d)) return esc(iso);
    const t = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    if (d.toDateString() === now.toDateString()) return "Today " + t;
    const y = new Date(now); y.setDate(now.getDate() - 1);
    if (d.toDateString() === y.toDateString()) return "Yesterday " + t;
    const tm = new Date(now); tm.setDate(now.getDate() + 1);
    if (d.toDateString() === tm.toDateString()) return "Tomorrow " + t;
    return d.toLocaleDateString([], { month: "short", day: "numeric" }) + " " + t;
  }
  function toast(text, mood = "excited") {
    const t = document.getElementById("toast");
    t.querySelector("img").src = img(mood); t.querySelector("span").textContent = text;
    t.style.display = "flex"; clearTimeout(toast.h); toast.h = setTimeout(() => (t.style.display = "none"), 3200);
  }
  const modal = document.getElementById("modal"), sheet = document.getElementById("sheet");
  function openModal(html, big) {
    sheet.className = "sheet" + (big ? " big" : ""); sheet.innerHTML = html; modal.classList.add("on");
    const f = sheet.querySelector("input, select, textarea, button"); if (f) f.focus();
    return sheet;
  }
  function closeModal() { modal.classList.remove("on"); sheet.innerHTML = ""; if (closeModal.after) { const a = closeModal.after; closeModal.after = null; a(); } }
  modal.addEventListener("click", (e) => { if (e.target === modal) closeModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && modal.classList.contains("on")) closeModal(); });
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); toast("Copied. Paste it into the app and post it yourself."); }
    catch (e) { toast("Couldn't copy: select the text and copy it instead.", "thinking"); }
  }
  const statusChip = (s) => `<span class="st ${esc(s)}">${esc(s)}</span>`;

  const B = window.BIP = { api, esc, img, when, toast, main, openModal, closeModal, copy, statusChip, views: {},
    project: "", TOKEN: () => TOKEN };

  if (!TOKEN) {
    main.innerHTML = `<div class="empty"><img class="bipav" src="${img("sleepy")}" alt=""><div><h1>Open me from the app</h1>
      <p class="muted">Double-click <b>Build in Public</b> in your Applications folder or Start menu, or run <code>buildinpublic app</code>.</p></div></div>`;
    B.disabled = true;
    return;
  }

  // ---------------------------------------------------------------- routing: #/tab or #/post/<id>
  function route() {
    const [, name = "today", arg = ""] = (location.hash.match(/^#\/([a-z]+)(?:\/(.+))?/) || []);
    const view = B.views[name] ? name : "today";
    const navName = view === "post" ? "posts" : view === "sites" ? "ideas" : view;
    document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-current", b.dataset.tab === navName ? "page" : "false"));
    main.className = ["posts", "post", "calendar", "media", "trends"].includes(view) ? "wide" : "";
    B.current = view;
    Promise.resolve(B.views[view](decodeURIComponent(arg))).catch((e) => {
      main.innerHTML = `<div class="empty"><img class="bipav" src="${img("thinking")}" alt=""><div><h1>Hmm.</h1><p class="err">Couldn't load this: ${esc(e.message)}</p></div></div>`;
    });
    window.scrollTo(0, 0);
  }
  B.go = (name, arg) => { const h = `#/${name}${arg ? "/" + encodeURIComponent(arg) : ""}`; if (location.hash === h) route(); else location.hash = h; };
  window.addEventListener("hashchange", route);
  document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => B.go(b.dataset.tab)));

  // ---------------------------------------------------------------- project switcher
  const projSel = document.getElementById("project");
  try { B.project = localStorage.getItem("bip-project") || ""; } catch (e) {}
  api("/api/projects").then((d) => {
    const content = d.projects.filter((p) => p.status === "content");
    projSel.innerHTML = `<option value="">All projects</option>` + content.map((p) => `<option value="${esc(p.key)}">${esc(p.name)}</option>`).join("");
    if (!content.some((p) => p.key === B.project)) B.project = "";
    projSel.value = B.project;
    B.projects = d.projects;
  }).catch(() => {});
  projSel.addEventListener("change", () => { B.project = projSel.value; try { localStorage.setItem("bip-project", B.project); } catch (e) {} route(); });

  // ---------------------------------------------------------------- pause pill
  const pauseBtn = document.getElementById("pause");
  let ideasState = { enabled: false, paused: false };
  function drawPause() {
    const [dot, label] = pauseBtn.children;
    dot.className = "dot " + (!ideasState.enabled ? "grey" : ideasState.paused ? "off" : "");
    label.textContent = !ideasState.enabled ? "Bip: chats off" : ideasState.paused ? "Bip paused" : "Bip listening";
  }
  pauseBtn.addEventListener("click", async () => {
    if (!ideasState.enabled) return B.go("sites");
    const r = await api("/api/pause", { paused: !ideasState.paused });
    ideasState.paused = r.paused; drawPause();
    toast(r.paused ? "Paused. I won't read anything until you resume." : "I'm back, and I'll still ask first.", r.paused ? "sleepy" : "excited");
  });

  // ---------------------------------------------------------------- updates
  const upBtn = document.getElementById("update");
  function drawUpdate(u) {
    B.update = u;
    upBtn.hidden = !u.available;
    if (u.available) upBtn.textContent = `Update ready · ${u.latest}`;
  }
  upBtn.addEventListener("click", () => updateSheet(B.update));
  function updateSheet(u) {
    const notes = u.notes ? `<h3 class="muted small" style="margin:14px 0 6px">What's new</h3><div class="notes">${esc(u.notes)}</div>` : "";
    const source = u.method === "source";
    const s = openModal(`<div class="row" style="align-items:center;gap:12px"><img class="bipav" src="${img("excited")}" alt="" style="width:64px;height:64px">
        <div><h1 style="font-size:24px">A new Bip is ready</h1><p class="muted" style="margin:0">You have ${esc(u.current)}. The latest is <b>${esc(u.latest)}</b>.</p></div></div>
      ${notes}
      <p class="small muted">Updating keeps everything you've made: posts, chats, notes, settings and the journal all stay in your Build in Public folder.
        ${source ? "This copy runs from a git checkout, so update it with <code>git pull</code>." : "Bip closes for a moment and opens again with the new version."}</p>
      <p class="small err" id="uperr"></p>
      <div class="row"><button class="btn" id="go" ${source ? "disabled" : ""}>Update now</button>
        <button class="btn ghost" id="later">Later</button>
        <a class="small muted" href="${esc(u.url || "#")}" target="_blank" rel="noopener noreferrer" style="margin-left:auto">See it on GitHub ↗</a></div>`);
    s.querySelector("#later").addEventListener("click", closeModal);
    s.querySelector("#go").addEventListener("click", async (e) => {
      e.target.disabled = true; e.target.textContent = "Updating… this can take a minute";
      try {
        const r = await api("/api/update/apply", {});
        s.innerHTML = `<div class="empty"><img class="bipav" src="${img("excited")}" alt=""><div><h1>${esc(r.message)}</h1>
          <p class="muted">Bip is reopening with the new version in a new window. You can close this one.</p></div></div>`;
      } catch (err) { s.querySelector("#uperr").textContent = err.message; e.target.disabled = false; e.target.textContent = "Try again"; }
    });
  }
  B.updateSheet = updateSheet;
  // the top bar on any screen: Bip's state and whether an update is ready
  api("/api/header").then((h) => { ideasState = h.ideas; drawPause(); drawUpdate(h.update); }).catch(() => {});

  // ---------------------------------------------------------------- Today
  B.views.today = async function today() {
    const d = await api("/api/today");
    ideasState = d.ideas; drawPause(); drawUpdate(d.update);
    const s = d.stats, n = d.needs;
    const askMore = d.ask_record ? `<button class="btn ghost" data-later="60">Not now</button><button class="btn ghost" data-later="720">Not today</button>` : "";
    const needRow = (p, actions) => `<div class="item" data-post="${esc(p.id)}"><span class="fmt" style="min-width:70px">${esc(p.format_name)}</span>
      <span class="t">${esc(p.title)}</span><span class="when muted small">${actions}</span></div>`;
    const needs = [
      ...n.due.map((p) => needRow(p, `<span class="err">due ${when(p.scheduled_for)}</span> <button class="btn" data-copy="${esc(p.id)}">Copy</button> <button class="btn ghost" data-posted="${esc(p.id)}">Mark posted</button>`)),
      ...n.to_approve.map((p) => needRow(p, `${statusChip(p.status)} <span>to review</span>`)),
      ...n.to_schedule.map((p) => needRow(p, `${statusChip(p.status)} <span>pick a day</span>`)),
    ];
    main.innerHTML = `
      <section class="hello" aria-live="polite">
        <img class="bipav" src="${img(d.mood)}" alt="Bip">
        <div class="say">
          <h1>${esc(d.greeting)}.</h1>
          <p>${esc(d.line)}</p>
          <div class="record">
            <label class="muted small" for="note">What are you thinking about? A line is enough.</label>
            <textarea id="note" placeholder="e.g. Thinking of a free tier for indie hackers, paid automation on top"></textarea>
            <div class="row"><button class="btn" id="keep">Keep this thought</button>${askMore}</div>
          </div>
        </div>
      </section>
      <div class="stats">
        <div><b>${s.sessions_today}</b><span class="muted small">coding sessions today</span></div>
        <div><b>${s.kept_today}</b><span class="muted small">chats &amp; boards today</span></div>
        <div><b>${s.notes_today}</b><span class="muted small">notes today</span></div>
        <div><b>${s.days_since_post}</b><span class="muted small">days since you posted</span></div>
      </div>
      ${needs.length ? `<h2>What needs you</h2><div class="list">${needs.join("")}</div>` : ""}
      ${!d.ai.writes || ["signed_out", "error", "missing"].includes(d.ai.last) ? `<div class="card"><b>${!d.ai.writes ? "Connect your AI to get drafts written for you." : "Your AI needs you for a second."}</b>
        <p class="muted" style="margin:4px 0 10px">${!d.ai.writes ? "Drafts are written by your own Claude Code or Codex, on your own plan. Without one, they're written from your sessions and commits." : "The last test didn't work, so tonight's drafts may be written without AI."}</p>
        <button class="btn" id="toai">Open Your AI</button></div>` : ""}
      ${!d.ideas.enabled ? `<div class="card"><b>Let Bip keep your brainstorming too.</b>
        <p class="muted" style="margin:4px 0 10px">Chats on Claude and ChatGPT, whiteboards like Excalidraw, and any site you allow. Bip asks before keeping anything.</p>
        <button class="btn" id="turnon">Set it up</button></div>` : ""}
      <h2>Recently kept</h2>
      ${list(d.recent, d.notes)}
      <p class="muted small" style="margin-top:28px">Everything here stays on this computer, in your Build in Public folder. Bip never posts for you.</p>`;
    const note = document.getElementById("note");
    document.getElementById("keep").addEventListener("click", async () => {
      if (!note.value.trim()) return note.focus();
      await api("/api/note", { text: note.value });
      note.value = ""; toast("Kept! It's in your Ideas."); B.views.today();
    });
    note.addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") document.getElementById("keep").click(); });
    main.querySelectorAll("[data-later]").forEach((b) => b.addEventListener("click", async () => {
      await api("/api/record/later", { minutes: +b.dataset.later }); toast("Okay, I'll ask later.", "sleepy"); B.views.today();
    }));
    main.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async (e) => {
      e.stopPropagation(); const p = await api("/api/post?id=" + encodeURIComponent(b.dataset.copy)); copy(p.body);
    }));
    main.querySelectorAll("[data-posted]").forEach((b) => b.addEventListener("click", async (e) => {
      e.stopPropagation(); await api("/api/post/status", { id: b.dataset.posted, to: "posted" });
      toast("Posted. Nice one! Add its numbers later.", "excited"); B.views.today();
    }));
    main.querySelectorAll("[data-post]").forEach((el) => el.addEventListener("click", () => B.go("post", el.dataset.post)));
    const on = document.getElementById("turnon"); if (on) on.addEventListener("click", () => B.go("sites"));
    const ta = document.getElementById("toai"); if (ta) ta.addEventListener("click", () => B.go("settings"));
    bindItems();
  };

  function list(items, notes) {
    const rows = [...items.map((r) => ({ at: r.updated, html: row(r) })),
                  ...(notes || []).map((n) => ({ at: n.at, html: `<div class="item" style="cursor:default"><span class="kind">note</span>
                    <span>${esc(n.text.slice(0, 160))}</span><span class="when muted small">${when(n.at)}</span></div>` }))]
      .sort((a, b) => (a.at < b.at ? 1 : -1));
    if (!rows.length) return `<div class="empty list"><img class="bipav" src="${img("sleepy")}" alt=""><span class="muted">Nothing kept yet. Brainstorm on Claude or ChatGPT, or jot a thought above.</span></div>`;
    return `<div class="list">${rows.map((r) => r.html).join("")}</div>`;
  }
  function row(r) {
    const extra = r.kind === "chat" ? `${r.messages} messages` : r.images ? `${r.images} snapshot${r.images > 1 ? "s" : ""}` : "text";
    return `<div class="item" tabindex="0" data-site="${esc(r.site)}" data-id="${esc(r.id)}"><span class="kind">${esc(r.kind)}</span>
      <span><span class="t">${esc(r.title)}</span> <span class="muted small">· ${esc(r.app)} · ${extra}</span></span>
      <span class="when muted small">${when(r.updated)}</span></div>`;
  }
  function bindItems() {
    main.querySelectorAll(".item[data-id]").forEach((el) => {
      const open = () => { B.go("ideas"); setTimeout(() => showIdea(el.dataset.site, el.dataset.id), 80); };
      el.addEventListener("click", open);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
    });
  }

  // ---------------------------------------------------------------- Ideas
  let ideaFilter = "";
  B.views.ideas = async function ideas() {
    const d = await api("/api/ideas" + (ideaFilter && ideaFilter !== "note" ? "?kind=" + ideaFilter : ""));
    const chips = [["", "All"], ["chat", "Chats"], ["board", "Boards"], ["page", "Pages"], ["note", "Notes"]];
    main.innerHTML = `<div class="row"><h1>Ideas</h1><span class="spacer"></span><button class="btn ghost" id="sites">Sites Bip can use</button></div>
      <p class="muted">Everything Bip kept from your brainstorming. Open one to read it, turn it into a post, or forget it for good.</p>
      <div class="chips">${chips.map(([k, l]) => `<button data-f="${k}" aria-pressed="${k === ideaFilter}">${l}</button>`).join("")}</div>
      ${ideaFilter === "note" ? list([], d.notes) : list(d.items, ideaFilter ? [] : d.notes)}<div id="detail"></div>`;
    document.getElementById("sites").addEventListener("click", () => B.go("sites"));
    main.querySelectorAll("[data-f]").forEach((b) => b.addEventListener("click", () => { ideaFilter = b.dataset.f; B.views.ideas(); }));
    main.querySelectorAll(".item[data-id]").forEach((el) => {
      el.addEventListener("click", () => showIdea(el.dataset.site, el.dataset.id));
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") showIdea(el.dataset.site, el.dataset.id); });
    });
  };
  async function showIdea(site, id) {
    const r = await api(`/api/idea?site=${encodeURIComponent(site)}&id=${encodeURIComponent(id)}`);
    const box = document.getElementById("detail");
    if (!box) return;
    const who = (m) => m.role === "user" ? "You" : m.role === "assistant" ? r.app : "On the page";
    box.innerHTML = `<div class="detail"><div class="row"><h2 style="margin:0">${esc(r.title)}</h2><span class="spacer"></span>
        <a class="muted small" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">Open on ${esc(r.app)} ↗</a></div>
      <p class="muted small">Kept ${when(r.first_seen)} · updated ${when(r.updated)}</p>
      ${(r.images || []).length ? `<div class="shots">${r.images.map((p) => `<img alt="Snapshot of the board" src="/api/board-img?path=${encodeURIComponent(p)}&t=${encodeURIComponent(TOKEN)}">`).join("")}</div>` : ""}
      ${(r.messages || []).map((m) => `<div class="msg"><div class="who">${esc(who(m))}</div>${esc(m.text)}</div>`).join("")}
      <div class="row" style="margin-top:14px"><button class="btn" id="topost">Make a post from this</button><button class="btn ghost" id="forget">Forget this ${esc(r.kind || "chat")}</button></div></div>`;
    box.scrollIntoView({ behavior: "smooth", block: "start" });
    document.getElementById("topost").addEventListener("click", () => B.newPost({ title: r.title,
      body: "", hint: `From my ${r.app} ${r.kind || "chat"} “${r.title}”` }));
    document.getElementById("forget").addEventListener("click", async () => {
      if (!confirm("Forget this for good? Bip won't keep it again.")) return;
      await api("/api/idea/forget", { site, id }); toast("Forgotten.", "notebook"); B.views.ideas();
    });
  }

  // ---------------------------------------------------------------- Sites
  B.views.sites = async function sites() {
    const d = await api("/api/sites");
    const groups = [["chat", "AI chats"], ["board", "Whiteboards & diagrams"], ["page", "Docs & other pages"]];
    const setup = !d.enabled || !d.browsers.length;
    main.innerHTML = `<div class="crumbs"><a href="#/ideas">Ideas</a><span>/</span><span>Sites</span></div><h1>Sites</h1>
      <p class="muted">Where Bip may help you brainstorm. On each one it asks before keeping a chat or board, never reads what you type or any password, and steps away on sign-in and payment pages. Sign-in, email, banking and password sites can't be added.</p>
      ${setup ? `<div class="card" id="setup"><b>${d.enabled ? "Connect your browser" : "Turn on Think in Public"}</b>
        <ol class="steps"><li>Press the button below: it links Bip's browser extension to this app.</li>
        <li>In Chrome, Edge or Brave open <code>chrome://extensions</code> and turn on <b>Developer mode</b>.</li>
        <li>Click <b>Load unpacked</b> and choose the folder shown below.</li></ol>
        <div class="row" style="margin-top:10px"><button class="btn" id="enable">${d.enabled ? "Connect again" : "Turn on"}</button></div>
        <p class="small muted" id="extpath" style="margin-bottom:0"></p></div>`
        : `<p class="small"><span class="dot"></span> Connected to ${esc(d.browsers.join(", "))}. After switching a new site on, click the Bip button in your browser and choose <b>Allow</b> so the browser lets Bip in too.</p>`}
      ${groups.map(([k, label]) => `<h2>${label}</h2><div class="list">${d.sites.filter((s) => s.kind === k).map((s) => `
        <div class="site"><div><div class="n">${esc(s.name)}</div><div class="h">${esc(s.host)}${s.custom ? " · added by you" : ""}</div></div>
        <label class="switch" title="${s.on ? "On" : "Off"}"><input type="checkbox" data-host="${esc(s.host)}" data-kind="${esc(s.kind)}" ${s.on ? "checked" : ""}
          aria-label="Bip on ${esc(s.name)}"><span></span></label></div>`).join("") || `<p class="muted small">None yet.</p>`}</div>`).join("")}
      <h2>Add a site</h2>
      <form class="add" id="addform"><input id="newhost" placeholder="e.g. app.mural.co or a link to your board" aria-label="Website address" required>
        <select id="newkind" aria-label="Kind of site"><option value="board">Whiteboard or diagram</option><option value="page">Doc or page</option><option value="chat">AI chat</option></select>
        <button class="btn">Add</button></form><p class="small" id="adderr"></p>`;
    main.querySelectorAll("[data-host]").forEach((i) => i.addEventListener("change", async () => {
      try { await api("/api/sites", { host: i.dataset.host, on: i.checked, kind: i.dataset.kind });
        toast(i.checked ? "On. Now click the Bip button in your browser to allow it there." : "Off. Bip won't run there.", i.checked ? "excited" : "notebook"); }
      catch (e) { i.checked = !i.checked; toast(e.message, "thinking"); }
    }));
    document.getElementById("addform").addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await api("/api/sites", { host: document.getElementById("newhost").value, on: true, kind: document.getElementById("newkind").value });
        toast("Added. Click the Bip button in your browser to allow it there."); B.views.sites(); }
      catch (err) { const p = document.getElementById("adderr"); p.className = "small err"; p.textContent = err.message; }
    });
    const en = document.getElementById("enable");
    if (en) en.addEventListener("click", async () => {
      const r = await api("/api/ideas/enable", { on: true });
      document.getElementById("extpath").innerHTML = `Extension folder: <code>${esc(r.extension_folder)}</code><br>` +
        (r.browsers.length ? `Linked to ${esc(r.browsers.join(", "))}.` : `<span class="err">No Chrome, Edge or Brave found.</span>`);
      ideasState.enabled = true; drawPause(); toast("Think in Public is on!");
    });
  };

  // ---------------------------------------------------------------- Settings
  B.views.settings = async function settings() {
    const [s, u, pj, ai] = await Promise.all([api("/api/settings"), api("/api/update"), api("/api/projects"), api("/api/agents")]);
    drawUpdate(u);
    const chip = (t) => !t ? `<span class="st">not tested</span>`
      : `<span class="st ${t.status === "ok" ? "posted" : t.status === "usage" ? "suggested" : "skipped"}" style="${t.status === "ok" ? "" : "color:var(--warn)"}">${
        { ok: "works", signed_out: "signed out", usage: "out of usage", missing: "not installed", error: "didn't work" }[t.status] || t.status}</span>`;
    const yourAI = `<h2 style="margin-top:8px">Your AI</h2>
      <p class="muted small">Drafts are written by your own agent, signed in as you, on your own plan. Build in Public never sees your password or sign-in: each tool signs in through its own window.</p>
      ${ai.forgot_claude_token ? `<div class="card small">An earlier version had saved a Claude sign-in token. It's deleted now: Anthropic keeps subscription sign-in inside its own apps, so Claude Code signs in by itself.</div>` : ""}
      <div class="list">${ai.agents.map((a) => `<div class="set" data-agent="${esc(a.key)}"><div class="l">
          <b>${esc(a.name)}</b> <span class="muted small">by ${esc(a.maker)}</span>
          ${a.installed ? (a.drafts ? ` ${chip(a.last_test)}` : ` <span class="st">journal only</span>`) : ` <span class="st">not installed</span>`}
          <div class="muted small">${a.drafts ? `Uses ${esc(a.plans)}.` : esc(a.note)}${a.version ? ` · ${esc(a.version)}` : ""}</div>
          ${a.problem ? `<div class="small err">${esc(a.problem)}</div>` : a.last_test && a.last_test.status !== "ok" ? `<div class="small err">${esc(a.last_test.message)}</div>` : ""}
          <div class="small muted" data-msg></div></div>
        ${a.installed && a.drafts ? `<button class="btn ghost" data-signin="${esc(a.key)}">Sign in</button><button class="btn" data-test="${esc(a.key)}">Test</button>`
          : !a.installed ? `<a class="btn ghost" href="${esc(a.install)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">How to install ↗</a>` : ""}</div>`).join("")}
        <div class="set"><div class="l"><b>Write drafts with</b><div class="muted small">${ai.writes_drafts
            ? `Right now: <b>${esc((ai.agents.find((x) => x.key === ai.writes_drafts) || {}).name)}</b>.` : "No agent: drafts are written without AI, from your sessions and commits."}</div></div>
          <select id="useai" aria-label="Agent that writes drafts">${[["auto", "Automatic"], ["claude", "Claude Code"], ["codex", "Codex"], ["none", "No AI"]].map(([k, l]) =>
            `<option value="${k}" ${ai.draft_agent === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="set"><div class="l"><b>Your own Anthropic API key</b> <span class="muted small">optional</span>
          <div class="muted small">${ai.api_key.saved ? `Saved in ${esc(ai.api_key.store)}. Claude Code uses it instead of your sign-in, billed to you per use.`
            : "For scheduled drafts that never depend on a sign-in. Billed to you per use, from platform.claude.com. Kept in your system's secret store."}</div>
          <form id="keyform" class="row" style="margin-top:8px" ${ai.api_key.saved ? "hidden" : ""}><input type="password" id="apikey" placeholder="sk-ant-api…" autocomplete="off" aria-label="Anthropic API key" style="flex:1;min-width:180px">
            <button class="btn ghost">Save key</button></form><div class="small err" id="keyerr"></div></div>
          ${ai.api_key.saved ? `<button class="btn ghost" id="rmkey">Remove key</button>` : ""}</div>
      </div>`;
    main.innerHTML = `<h1>Settings</h1>${yourAI}
      <h2>Updates</h2>
      <div class="list"><div class="set"><div class="l"><b>Build in Public ${esc(u.current)}</b>
        <div class="muted small">${u.available ? `<b>${esc(u.latest)}</b> is ready.` : u.latest ? "You're up to date." : "Not checked yet."}
        Bip checks GitHub once a week${u.checked_at ? `, last on ${when(u.checked_at)}` : ""}.${u.error ? ` <span class="err">Last check failed: ${esc(u.error)}</span>` : ""}</div></div>
        ${u.available ? `<button class="btn" id="upd">Update</button>` : ""}<button class="btn ghost" id="chk">Check now</button></div></div>
      <h2>Bip</h2>
      <div class="list">
        <div class="set"><div class="l"><b>Ask me to jot something down</b><div class="muted small">When nothing's been kept for this many minutes and you're at your computer. 0 = never.</div></div>
          <input type="number" min="0" max="1440" id="idle" value="${s.idle_ask_minutes}" aria-label="Minutes"></div>
        <div class="set"><div class="l"><b>Quiet hours</b><div class="muted small">Bip doesn't ask during these hours.</div></div>
          <input type="text" id="quiet" value="${esc(s.quiet_hours)}" placeholder="22:00-08:00" aria-label="Quiet hours"></div>
        <div class="set"><div class="l"><b>Start Bip when I log in</b><div class="muted small">Bip waits quietly in the background: reminders for scheduled posts, the weekly update check, and the occasional nudge.</div></div>
          <label class="switch"><input type="checkbox" id="login" ${s.start_at_login ? "checked" : ""} aria-label="Start at login"><span></span></label></div>
      </div>
      <div class="row" style="margin-top:14px"><button class="btn" id="save">Save</button><span class="small err" id="saveerr"></span></div>
      <h2>Projects</h2>
      <p class="muted small">Content projects make posts. Journal-only projects are recorded but never used for posts. Ignored ones aren't recorded.</p>
      <div class="list">${pj.projects.map((p) => `<div class="set"><div class="l"><b>${esc(p.name)}</b><div class="muted small">${esc(p.path)}</div></div>
        <select data-proj="${esc(p.key)}" aria-label="Mode for ${esc(p.name)}">${["content", "journal", "ignored"].map((m) =>
          `<option value="${m}" ${p.status === m ? "selected" : ""}>${m === "content" ? "Content" : m === "journal" ? "Journal only" : "Ignored"}</option>`).join("")}</select></div>`).join("") || `<p class="muted small">No projects yet.</p>`}</div>
      <h2>Where things are</h2>
      <p class="small">Your data: <code>${esc(s.data_folder)}</code></p>
      <p class="small">Browser extension: <code>${esc(s.extension_folder)}</code></p>
      <p class="small">App: <code>${esc(s.app_installed || "not installed (run buildinpublic app install)")}</code></p>
      <h2>Leave Bip</h2>
      <p class="muted small">Quitting stops reminders and the background check. Your data stays; open the app again any time.</p>
      <button class="btn ghost" id="quit">Quit Bip</button>`;
    main.querySelectorAll("[data-test]").forEach((b) => b.addEventListener("click", async () => {
      const row = b.closest("[data-agent]"); b.disabled = true; b.textContent = "Testing…";
      row.querySelector("[data-msg]").textContent = "Sending one tiny prompt. This can take up to a minute.";
      try { const r = await api("/api/agents/test", { agent: b.dataset.test });
        toast(r.status === "ok" ? "It works. Drafts can be written with it." : r.message, r.status === "ok" ? "excited" : "thinking"); }
      catch (e) { toast(e.message, "thinking"); }
      B.views.settings();
    }));
    main.querySelectorAll("[data-signin]").forEach((b) => b.addEventListener("click", async () => {
      const row = b.closest("[data-agent]");
      try { const r = await api("/api/agents/signin", { agent: b.dataset.signin });
        row.querySelector("[data-msg]").innerHTML = r.opened ? `${esc(r.message)} Then press <b>Test</b>.`
          : r.command ? `Open a terminal and run <code>${esc(r.command)}</code>, follow its sign-in, then press <b>Test</b>.` : esc(r.message); }
      catch (e) { toast(e.message, "thinking"); }
    }));
    document.getElementById("useai").addEventListener("change", async (e) => {
      const r = await api("/api/agents/use", { choice: e.target.value });
      toast(r.writes_drafts ? "Saved." : "Saved. Drafts will be written without AI.", "notebook"); B.views.settings();
    });
    const kf = document.getElementById("keyform");
    if (kf) kf.addEventListener("submit", async (e) => {
      e.preventDefault();
      const inp = document.getElementById("apikey");
      try { await api("/api/agents/key", { key: inp.value }); inp.value = ""; toast("Key saved in your system's secret store."); B.views.settings(); }
      catch (err) { inp.value = ""; document.getElementById("keyerr").textContent = err.message; }
    });
    const rk = document.getElementById("rmkey");
    if (rk) rk.addEventListener("click", async () => { await api("/api/agents/key", { remove: true }); toast("Removed. Drafts use your agent's own sign-in.", "notebook"); B.views.settings(); });
    document.getElementById("chk").addEventListener("click", async (e) => {
      e.target.disabled = true; e.target.textContent = "Checking…";
      try { const r = await api("/api/update/check", {}); drawUpdate(r);
        toast(r.available ? `${r.latest} is ready!` : r.error ? "Couldn't reach GitHub. I'll try again later." : "You're up to date.", r.available ? "excited" : "notebook");
      } finally { B.views.settings(); }
    });
    const upd = document.getElementById("upd"); if (upd) upd.addEventListener("click", () => updateSheet(B.update));
    main.querySelectorAll("[data-proj]").forEach((sel) => sel.addEventListener("change", async () => {
      await api("/api/project", { key: sel.dataset.proj, status: sel.value }); toast("Saved.");
    }));
    document.getElementById("save").addEventListener("click", async () => {
      try { await api("/api/settings", { idle_ask_minutes: +document.getElementById("idle").value,
        quiet_hours: document.getElementById("quiet").value, start_at_login: document.getElementById("login").checked });
        toast("Saved."); document.getElementById("saveerr").textContent = ""; }
      catch (e) { document.getElementById("saveerr").textContent = e.message; }
    });
    document.getElementById("quit").addEventListener("click", async () => {
      await api("/api/quit", {}).catch(() => {});
      main.innerHTML = `<div class="empty"><img class="bipav" src="${img("sleepy")}" alt=""><div><h1>See you soon.</h1>
        <p class="muted">Bip is asleep. Open Build in Public again whenever you like. You can close this window.</p></div></div>`;
    });
  };

  // Bip checks in every minute: "been quiet, want to note something?" and new updates
  let asked = false;
  setInterval(async () => {
    if (B.current !== "today" || document.activeElement?.id === "note" || modal.classList.contains("on")) return;
    try { const d = await api("/api/today"); drawUpdate(d.update); if (d.ask_record && !asked) B.views.today(); asked = d.ask_record; } catch (e) {}
  }, 60000);
  B.route = route;
  // first draw once screens.js has registered its views too
  if (document.readyState === "loading") window.addEventListener("DOMContentLoaded", route); else setTimeout(route, 0);
})();
