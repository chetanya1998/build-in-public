// Build in Public dashboard: Posts, the post editor, Calendar, Timeline and Media
// (design/dashboard.md). Nothing here ever posts: you copy, post, then mark it posted.
(() => {
  const B = window.BIP;
  if (!B || B.disabled) return;
  const { api, esc, img, when, toast, main, openModal, closeModal, copy, statusChip } = B;
  const STATUSES = ["suggested", "draft", "approved", "scheduled", "posted", "skipped"];
  const LABEL = { suggested: "Suggested", draft: "Draft", approved: "Approved", scheduled: "Scheduled", posted: "Posted", skipped: "Skipped" };
  let FORMATS = { "x-short": { name: "X · Short", platform: "x", limit: 280 }, "x-long": { name: "X · Long", platform: "x", limit: 25000 },
                  linkedin: { name: "LinkedIn", platform: "linkedin", limit: 3000 } };
  const q = (o) => Object.entries(o).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");

  // ---------------------------------------------------------------- platform rules (from the mockup)
  const URL_RE = /https?:\/\/\S+/g, EMOJI_RE = /\p{Extended_Pictographic}/gu;
  const xLength = (t) => [...t.replace(URL_RE, "").replace(EMOJI_RE, "")].length + (t.match(URL_RE) || []).length * 23 + (t.match(EMOJI_RE) || []).length * 2;
  const words = (t) => (t.trim().match(/\S+/g) || []).length;
  const paragraphs = (t) => t.split(/\n\s*\n/).filter((s) => s.trim()).length;
  const hashtags = (t) => (t.match(/(^|\s)#\w+/g) || []).length;
  const splitThread = (t) => t.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean);
  const num = (n) => Number(n || 0).toLocaleString();

  function measures(fmt, body, imgs) {
    const rows = [], row = (level, label, value, hint, ratio) => rows.push({ level, label, value, hint, ratio });
    if (!body.trim()) return [{ level: "info", label: "Nothing written yet", value: "", hint: "Ask your agent to draft it, or start typing." }];
    const read = Math.max(1, Math.round(words(body) / 230)), tags = hashtags(body);
    if (fmt === "x-short") {
      const parts = splitThread(body), lens = parts.map(xLength), worst = Math.max(...lens);
      row(worst > 280 ? "bad" : worst > 260 ? "warn" : "ok", parts.length > 1 ? "Longest post in the thread" : "Characters", `${worst} / 280`,
        worst > 280 ? "Too long for one post. Shorten it, split it with a blank line, or switch to X · Long." : "Links count as 23, most emoji as 2.", worst / 280);
      row("info", "Thread", parts.length > 1 ? `${parts.length} posts` : "Single post", parts.length > 1 ? "Each blank line starts a new post." : "Add a blank line to split it into a thread.");
      const hook = xLength(parts[0].split("\n")[0]);
      row(hook <= 100 ? "ok" : "warn", "Hook (first line)", `${hook} chars`, hook <= 100 ? "Short enough to read at a glance." : "Guideline: under about 100 characters.", Math.min(1, hook / 100));
      row(tags <= 2 ? "ok" : "warn", "Hashtags", `${tags}`, "Guideline: 0 to 2 on X.");
      row(imgs ? "ok" : "info", "Image", imgs ? `${imgs} of 4` : "None", "Up to 4 images, on the first post.");
    } else if (fmt === "x-long") {
      const len = xLength(body);
      row(len > 25000 ? "bad" : "ok", "Characters", `${num(len)} / 25,000`, "Needs X Premium to post more than 280.", len / 25000);
      row(len <= 280 ? "warn" : "ok", "Before “Show more”", "280 chars", len <= 280 ? "This fits in a short post. X · Short may suit it better." : `Readers see: “${[...body].slice(0, 120).join("").replace(/\s+/g, " ")}…”`);
      row(paragraphs(body) >= 3 ? "ok" : "warn", "Paragraphs", `${paragraphs(body)}`, "Guideline: short paragraphs for phones.");
      row("info", "Reading time", `${read} min`, `${num(words(body))} words`);
      row(tags <= 2 ? "ok" : "warn", "Hashtags", `${tags}`, "Guideline: 0 to 2 on X.");
    } else if (fmt === "linkedin") {
      const len = [...body].length, cut = [...body].slice(0, 210).join("");
      row(len > 3000 ? "bad" : len > 2700 ? "warn" : "ok", "Characters", `${num(len)} / 3,000`, len > 3000 ? "Over LinkedIn's limit. Trim it or move detail to a comment." : "LinkedIn's limit for a post.", len / 3000);
      row(cut.split("\n").length <= 3 ? "ok" : "warn", "Before “…see more”", "~210 chars", `Readers see: “${cut.replace(/\s+/g, " ").slice(0, 110)}…”`);
      row(tags >= 3 && tags <= 5 ? "ok" : "warn", "Hashtags", `${tags}`, "Guideline: 3 to 5 at the end.");
      row(paragraphs(body) >= 3 ? "ok" : "warn", "Paragraphs", `${paragraphs(body)}`, "Guideline: short paragraphs with a blank line between.");
      row("info", "Reading time", `${read} min`, `${num(words(body))} words`);
      row(imgs ? "ok" : "info", "Image", imgs ? "Attached" : "None", "Posts with an image usually stand out more.");
    } else {
      const F = FORMATS[fmt] || { limit: 3000 }, len = [...body].length;
      row(len > F.limit ? "bad" : "ok", "Characters", `${num(len)} / ${num(F.limit)}`, "", len / F.limit);
      row("info", "Reading time", `${read} min`, `${num(words(body))} words`);
    }
    return rows;
  }
  const measuresHTML = (fmt, body, imgs) => `<div class="ms">${measures(fmt, body, imgs).map((r) => `<div class="m-row ${r.level}"><span class="ic"></span><span>${esc(r.label)}</span><span class="v">${esc(r.value)}</span>
    ${r.ratio != null ? `<span class="meter"><i style="width:${Math.min(100, Math.round(r.ratio * 100))}%"></i></span>` : ""}${r.hint ? `<span class="h">${esc(r.hint)}</span>` : ""}</div>`).join("")}</div>`;

  function preview(fmt, body, images) {
    const who = `<div class="whoami"><img class="bipav" src="${img("notebook")}" alt=""><span>You</span></div>`;
    const pic = images[0] ? `<img class="att" src="${esc(images[0].url)}" alt="">` : "";
    if (!body.trim()) return `<div class="tw">${who}<div class="txt muted">Your ${esc((FORMATS[fmt] || {}).name || fmt)} post shows here.</div></div>`;
    if (fmt === "x-short") {
      const parts = splitThread(body);
      return parts.map((t, i) => { const n = xLength(t); return `<div class="tw">${who}<div class="txt">${esc(t)}</div>${i === 0 ? pic : ""}
        <div class="cc ${n > 280 ? "over" : ""}">${parts.length > 1 ? `${i + 1}/${parts.length} · ` : ""}${n}/280</div></div>`; }).join("");
    }
    const cutAt = fmt === "x-long" ? 280 : fmt === "linkedin" ? 210 : 100000, more = fmt === "x-long" ? "Show more" : "…see more";
    const chars = [...body], shown = chars.slice(0, cutAt).join(""), rest = chars.slice(cutAt).join("");
    const len = fmt.startsWith("x-") ? xLength(body) : chars.length, lim = (FORMATS[fmt] || {}).limit || 3000;
    return `<div class="tw">${who}<div class="txt">${esc(shown)}${rest ? ` <span class="more">${more}</span>` : ""}</div>${pic}
      ${rest ? `<div class="cut">Hidden until “${more.replace("…", "")}”</div><div class="txt muted">${esc(rest)}</div>` : ""}
      <div class="cc ${len > lim ? "over" : ""}">${num(len)} / ${num(lim)}</div></div>`;
  }

  // word diff for History
  function wordDiff(a, b) {
    const A = a.split(/(\s+)/), Bw = b.split(/(\s+)/), m = A.length, n = Bw.length;
    if (m * n > 400000) return `<del>${esc(a)}</del>\n<ins>${esc(b)}</ins>`;
    const L = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
    for (let i = m - 1; i >= 0; i--) for (let j = n - 1; j >= 0; j--) L[i][j] = A[i] === Bw[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    let i = 0, j = 0, out = "";
    while (i < m && j < n) {
      if (A[i] === Bw[j]) { out += esc(A[i]); i++; j++; }
      else if (L[i + 1][j] >= L[i][j + 1]) out += `<del>${esc(A[i++])}</del>`;
      else out += `<ins>${esc(Bw[j++])}</ins>`;
    }
    while (i < m) out += `<del>${esc(A[i++])}</del>`;
    while (j < n) out += `<ins>${esc(Bw[j++])}</ins>`;
    return out;
  }

  // ---------------------------------------------------------------- New post
  B.newPost = async function newPost(pre = {}) {
    const projects = (B.projects || []).filter((p) => p.status === "content");
    const s = openModal(`<h1 style="font-size:24px">New post</h1>
      ${pre.hint ? `<p class="muted small">${esc(pre.hint)}</p>` : ""}
      <label class="f">Title<input id="np-title" value="${esc(pre.title || "")}" placeholder="What's it about?"></label>
      ${pre.body ? `<p class="small muted" style="margin-top:-6px">It starts with this outline. Fill each [bracket] with your own story:</p><div class="outline" style="margin-bottom:12px">${esc(pre.body)}</div>` : ""}
      <label class="f">Format<select id="np-fmt">${Object.entries(FORMATS).map(([k, f]) => `<option value="${k}" ${k === (pre.format || "x-short") ? "selected" : ""}>${esc(f.name)}</option>`).join("")}</select></label>
      <label class="f">Project<select id="np-proj"><option value="">No project</option>${projects.map((p) => `<option value="${esc(p.key)}" ${p.key === (pre.project || B.project) ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></label>
      <label class="f">Post on (optional)<input type="datetime-local" id="np-when" value="${esc(pre.scheduled_for || "")}"></label>
      <p class="small muted">Bip never writes or posts for you on its own. You'll get the prompt to give your agent, or you can write it yourself.</p>
      <div class="row"><button class="btn" id="np-go">Create draft</button><button class="btn ghost" id="np-cancel">Cancel</button></div>`);
    s.querySelector("#np-cancel").addEventListener("click", closeModal);
    s.querySelector("#np-go").addEventListener("click", async () => {
      const title = s.querySelector("#np-title").value.trim();
      if (!title) return s.querySelector("#np-title").focus();
      const r = await api("/api/post/new", { title, format: s.querySelector("#np-fmt").value, project: s.querySelector("#np-proj").value,
        scheduled_for: s.querySelector("#np-when").value, session: pre.session || "", body: pre.body || "", attach: pre.attach || [],
        trend: pre.trend || "" });
      closeModal(); toast("Draft created."); B.go("post", r.post.id);
    });
  };

  // ---------------------------------------------------------------- Posts
  let postView = "board", postFmt = "";
  try { postView = localStorage.getItem("bip-postview") || "board"; } catch (e) {}
  B.views.posts = async function posts() {
    const d = await api("/api/posts?" + q({ project: B.project, format: postFmt }));
    FORMATS = d.formats || FORMATS;
    const fmts = [["", "All"], ...Object.entries(FORMATS).filter(([k]) => ["x-short", "x-long", "linkedin"].includes(k) || d.posts.some((p) => p.format === k)).map(([k, f]) => [k, f.name])];
    main.innerHTML = `<div class="row"><h1>Posts</h1><span class="spacer"></span>
        <div class="chips" style="margin:0"><button data-v="board" aria-pressed="${postView === "board"}">Board</button><button data-v="list" aria-pressed="${postView === "list"}">List</button></div>
        <button class="btn" id="newpost">New post</button></div>
      <div class="chips">${fmts.map(([k, l]) => `<button data-fmt="${k}" aria-pressed="${k === postFmt}">${esc(l)}</button>`).join("")}</div>
      ${!d.posts.length ? `<div class="empty"><img class="bipav" src="${img("notebook")}" alt=""><span class="muted">No posts yet. Your daily gist suggests some, or start one with <b>New post</b>.</span></div>`
        : postView === "board" ? board(d.posts) : table(d.posts)}`;
    main.querySelector("#newpost").addEventListener("click", () => B.newPost());
    main.querySelectorAll("[data-v]").forEach((b) => b.addEventListener("click", () => { postView = b.dataset.v; try { localStorage.setItem("bip-postview", postView); } catch (e) {} B.views.posts(); }));
    main.querySelectorAll("[data-fmt]").forEach((b) => b.addEventListener("click", () => { postFmt = b.dataset.fmt; B.views.posts(); }));
    main.querySelectorAll("[data-id]").forEach((el) => el.addEventListener("click", () => B.go("post", el.dataset.id)));
    wireBoard();
  };
  function board(posts) {
    return `<div class="board">${STATUSES.map((s) => { const items = posts.filter((p) => p.status === s);
      return `<div class="col" data-col="${s}"><h3>${LABEL[s]}<span>${items.length}</span></h3>${items.map((p) => `
        <div class="cardp" draggable="true" data-id="${esc(p.id)}" data-mtime="${p.mtime}"><div class="t">${esc(p.title)}</div>
        <div class="fmt">${esc(p.format_name)}${p.scheduled_for && s === "scheduled" ? " · " + when(p.scheduled_for) : ""}${p.posted_at && s === "posted" ? " · " + when(p.posted_at) : ""}</div>
        <div class="x">${esc(p.excerpt)}</div></div>`).join("")}</div>`; }).join("")}</div>
      <p class="muted small">Drag a card to another column to change its status.</p>`;
  }
  function eng(p) { const m = p.metrics || {}; if (!m.impressions) return ""; const sum = ["likes", "reposts", "replies", "bookmarks", "reactions", "comments"].reduce((a, k) => a + (+m[k] || 0), 0);
    return `${num(m.impressions)} · ${(sum / m.impressions * 100).toFixed(1)}%`; }
  function table(posts) {
    return `<table class="posts"><thead><tr><th>Post</th><th>Status</th><th>Format</th><th>Date</th><th>Impressions · engagement</th></tr></thead><tbody>
      ${posts.map((p) => `<tr data-id="${esc(p.id)}"><td><b>${esc(p.title)}</b><div class="muted small">${esc(p.excerpt.slice(0, 90))}</div></td>
        <td>${statusChip(p.status)}</td><td class="fmt">${esc(p.format_name)}</td>
        <td class="small">${when(p.posted_at || p.scheduled_for) || esc(p.date)}</td><td class="small">${eng(p)}</td></tr>`).join("")}</tbody></table>`;
  }
  function wireBoard() {
    main.querySelectorAll(".cardp").forEach((c) => c.addEventListener("dragstart", (e) => {
      e.dataTransfer.setData("text/plain", JSON.stringify({ id: c.dataset.id, mtime: c.dataset.mtime }));
    }));
    main.querySelectorAll(".col").forEach((col) => {
      col.addEventListener("dragover", (e) => { e.preventDefault(); col.classList.add("over"); });
      col.addEventListener("dragleave", () => col.classList.remove("over"));
      col.addEventListener("drop", async (e) => {
        e.preventDefault(); col.classList.remove("over");
        const { id, mtime } = JSON.parse(e.dataTransfer.getData("text/plain") || "{}");
        if (!id) return;
        try { await api("/api/post/status", { id, to: col.dataset.col, mtime });
          toast(col.dataset.col === "posted" ? "Posted. Nice one! Add its numbers later." : `Moved to ${LABEL[col.dataset.col]}.`, col.dataset.col === "posted" ? "excited" : "notebook"); }
        catch (err) { toast(err.status === 409 ? "That post changed on disk. Reloaded it." : err.message, "thinking"); }
        B.views.posts();
      });
    });
  }

  // ---------------------------------------------------------------- Post editor
  let ctxTab = "session";
  B.views.post = async function post(id) {
    const p = await api("/api/post?id=" + encodeURIComponent(id));
    let mtime = p.mtime, histSel = null;
    const projects = (B.projects || []).filter((x) => x.status === "content");
    const pname = (projects.find((x) => x.key === p.project) || {}).name || p.project || "No project";
    main.innerHTML = `
      <div class="crumbs"><a href="#/posts">Posts</a><span>/</span><span>${esc(pname)}</span><span>/</span><span>${esc(p.path.split(/[\\/]/).pop())}</span></div>
      <div class="ed">
        <div>
          <input class="title" id="title" value="${esc(p.title)}" aria-label="Title">
          <div class="props">
            <select id="status" aria-label="Status">${STATUSES.map((s) => `<option value="${s}" ${s === p.status ? "selected" : ""}>${LABEL[s]}</option>`).join("")}</select>
            <select id="fmt" aria-label="Format">${Object.entries(FORMATS).map(([k, f]) => `<option value="${k}" ${k === p.format ? "selected" : ""}>${esc(f.name)}</option>`).join("")}</select>
            <label class="muted">${p.status === "posted" ? "Posted" : "Post on"} <input type="datetime-local" id="when" value="${esc((p.status === "posted" ? p.posted_at : p.scheduled_for || "").slice(0, 16))}"></label>
            ${p.status === "posted" ? `<label class="muted">Link <input id="link" value="${esc(p.link)}" placeholder="https://…" style="width:180px"></label>` : ""}
          </div>
          <textarea class="body" id="body" aria-label="Post text" placeholder="Write it here, or ask your agent to draft it.">${esc(p.body)}</textarea>
          ${!p.body.trim() ? `<div class="card small"><b>Want your agent to draft it?</b> Copy this into Claude Code, Codex or Antigravity:
            <p><code id="prompt">Write my ${esc((FORMATS[p.format] || {}).name)} post “${esc(p.title)}”${p.session_info ? ` from my session ${esc(p.session_info.ref)}` : ""} and save it into ${esc(p.path)}</code></p>
            <button class="btn ghost" id="copyprompt">Copy prompt</button></div>` : ""}
          <div class="row" style="margin-top:10px"><button class="btn" id="save">Save</button>
            <span class="small muted" id="saved"></span><span class="spacer"></span>
            <select id="adapt" aria-label="Adapt for another format"><option value="">Adapt for…</option>${Object.entries(FORMATS).filter(([k]) => k !== p.format).map(([k, f]) => `<option value="${k}">${esc(f.name)}</option>`).join("")}</select></div>
          <div class="tabs2" role="tablist">${[["session", "Session"], ["images", `Images (${p.images.length})`], ["trends", "Trends"], ["history", `History (${p.history.length})`]].map(([k, l]) =>
            `<button role="tab" data-ctx="${k}" aria-selected="${k === ctxTab}">${l}</button>`).join("")}</div>
          <div id="ctx"></div>
        </div>
        <div>
          <div class="panel"><h3>Preview</h3><div id="preview"></div>
            <div class="row"><button class="btn" id="copy">${p.format === "x-short" ? "Copy thread" : "Copy"}</button>
              ${p.status !== "posted" ? `<button class="btn ghost" id="markposted">Mark posted</button>` : ""}</div></div>
          <div class="panel"><h3>Measures</h3><div id="measures"></div></div>
          ${p.status === "posted" ? `<div class="panel"><h3>How it did</h3><p class="muted small" style="margin-top:0">Type the numbers from your analytics. Build in Public never connects to your accounts.</p>
            <div class="perf">${(p.platform === "linkedin" ? ["impressions", "reactions", "comments", "reposts"] : ["impressions", "likes", "reposts", "replies", "bookmarks"]).map((k) =>
              `<label>${k}<input type="number" min="0" data-metric="${k}" value="${esc((p.metrics || {})[k] ?? "")}"></label>`).join("")}</div>
            <p class="small" id="er">${eng(p) ? `<b>${eng(p)}</b> impressions · engagement` : "Add impressions to see the engagement rate."}</p></div>` : ""}
        </div>
      </div>`;
    const $ = (s) => main.querySelector(s);
    const body = $("#body"), fmtSel = $("#fmt");
    const redraw = () => { $("#preview").innerHTML = preview(fmtSel.value, body.value, p.images); $("#measures").innerHTML = measuresHTML(fmtSel.value, body.value, p.images.length); };
    redraw();
    let dirty = false;
    body.addEventListener("input", () => { dirty = true; $("#saved").textContent = "Unsaved changes"; redraw(); });
    $("#title").addEventListener("input", () => { dirty = true; $("#saved").textContent = "Unsaved changes"; });
    fmtSel.addEventListener("change", () => { dirty = true; redraw(); });

    async function save(extra = {}) {
      const fields = { format: fmtSel.value, platform: (FORMATS[fmtSel.value] || {}).platform };
      if (extra.trend) fields.trend = extra.trend;
      const w = $("#when").value;
      if (p.status === "posted") fields.posted_at = w; else fields.scheduled_for = w;
      if ($("#link")) fields.link = $("#link").value.trim();
      const metrics = {}; main.querySelectorAll("[data-metric]").forEach((i) => { if (i.value !== "") metrics[i.dataset.metric] = i.value; });
      if (Object.keys(metrics).length) fields.metrics = metrics;
      try {
        const r = await api("/api/post/save", { id: p.id, mtime, body: body.value, title: $("#title").value, fields: { ...fields, ...extra } });
        mtime = r.post.mtime; dirty = false; $("#saved").textContent = "Saved " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
        return r.post;
      } catch (e) {
        if (e.status === 409) return conflict(e.data.current);
        toast(e.message, "thinking");
      }
    }
    function conflict(cur) {
      const s = openModal(`<h1 style="font-size:22px">This post changed on disk</h1>
        <p class="muted">Your agent (or another window) edited it after you opened it. Nothing was overwritten. Pick which to keep:</p>
        <h3 class="muted small">On disk now</h3><div class="notes">${esc(cur.body)}</div>
        <h3 class="muted small">Your version</h3><div class="notes">${esc(body.value)}</div>
        <div class="row" style="margin-top:12px"><button class="btn" id="mine">Keep mine</button><button class="btn ghost" id="theirs">Use the one on disk</button></div>`, true);
      s.querySelector("#mine").addEventListener("click", async () => { mtime = cur.mtime; closeModal(); await save(); });
      s.querySelector("#theirs").addEventListener("click", () => { closeModal(); B.views.post(p.id); });
    }
    $("#save").addEventListener("click", () => save());
    document.onkeydown = (e) => { if (B.current === "post" && (e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); } };
    $("#status").addEventListener("change", async (e) => {
      if (dirty) await save();
      try { await api("/api/post/status", { id: p.id, to: e.target.value, mtime, at: $("#when").value || null });
        toast(e.target.value === "posted" ? "Posted. Nice one! Add its numbers later." : `Moved to ${LABEL[e.target.value]}.`, e.target.value === "posted" ? "excited" : "notebook");
        B.views.post(p.id); }
      catch (err) { toast(err.status === 409 ? "That post changed on disk. Reloading." : err.message, "thinking"); B.views.post(p.id); }
    });
    $("#copy").addEventListener("click", () => copy(body.value));
    const mp = $("#markposted");
    if (mp) mp.addEventListener("click", async () => { if (dirty) await save(); await api("/api/post/status", { id: p.id, to: "posted" });
      toast("Posted. Nice one! Add its numbers below.", "excited"); B.views.post(p.id); });
    const cp = $("#copyprompt"); if (cp) cp.addEventListener("click", () => copy($("#prompt").textContent));
    $("#adapt").addEventListener("change", async (e) => {
      if (!e.target.value) return;
      if (dirty) await save();
      const r = await api("/api/post/adapt", { id: p.id, format: e.target.value });
      toast(`A ${FORMATS[e.target.value].name} copy is ready to rework.`); B.go("post", r.post.id);
    });
    main.querySelectorAll("[data-metric]").forEach((i) => i.addEventListener("change", () => save()));

    function drawCtx() {
      main.querySelectorAll("[data-ctx]").forEach((b) => b.setAttribute("aria-selected", b.dataset.ctx === ctxTab));
      const box = $("#ctx");
      if (ctxTab === "session") {
        const s = p.session_info;
        box.innerHTML = s ? `<div class="item" id="opensess"><span class="kind">${esc(s.agent)}</span><span><span class="t">${esc(s.title)}</span>
          <span class="muted small">· ${esc(s.project || "")} · ${esc(s.day)} · ${Math.round(s.minutes || 0)} min · ${s.files} files</span></span></div>`
          : `<p class="muted">Not linked to a session.${p.trend ? ` Rides the trend <a href="${esc(p.trend)}" target="_blank" rel="noopener noreferrer">${esc(p.trend)}</a>.` : ""}</p>`;
        const o = box.querySelector("#opensess"); if (o) o.addEventListener("click", () => B.go("timeline", s.ref));
      } else if (ctxTab === "images") {
        box.innerHTML = `${p.images.length ? `<div class="thumbs">${p.images.map((im) => `<figure><img src="${esc(im.url)}" alt=""><button class="x" data-detach="${esc(im.path)}" aria-label="Remove">×</button>
            <figcaption>${esc(im.name)}</figcaption></figure>`).join("")}</div>` : `<p class="muted">No image attached.</p>`}
          ${p.session_info && p.session_info.shots.length ? `<h3 class="muted small">From its session</h3><div class="thumbs">${p.session_info.shots.map((im) =>
            `<figure><img src="${esc(im.url)}" alt=""><button class="btn ghost small" data-attach="${esc(im.path)}" style="margin-top:4px">Attach</button></figure>`).join("")}</div>` : ""}
          <p class="small"><a href="#/media">Pick from Media →</a></p>`;
        box.querySelectorAll("[data-detach]").forEach((b) => b.addEventListener("click", async () => {
          await api("/api/post/detach", { id: p.id, image: b.dataset.detach }); B.views.post(p.id); }));
        box.querySelectorAll("[data-attach]").forEach((b) => b.addEventListener("click", async () => {
          await api("/api/post/attach", { id: p.id, image: b.dataset.attach }); toast("Attached."); B.views.post(p.id); }));
      } else if (ctxTab === "trends") {
        box.innerHTML = `<p class="muted">Loading trends…</p>`;
        api("/api/trends?platform=" + encodeURIComponent(p.platform)).then((t) => {
          if (ctxTab !== "trends") return;
          const pats = t.patterns.slice(0, 3), topics = (t.topics.items || []).slice(0, 4);
          box.innerHTML = `${pats.length ? `<h3 class="muted small">Patterns that went viral on ${esc((t.platforms || {})[p.platform] || p.platform)}</h3>
              ${pats.map((x, i) => `<div class="panel"><b>${esc(x.pattern_name)}</b><div class="muted small">${esc(x.why)} · ${num(x.engagement)} engagement</div>
                <div class="outline" style="margin:8px 0">${esc(x.outline)}</div><button class="btn ghost" data-outline="${i}">${body.value.trim() ? "Copy outline" : "Start from this outline"}</button></div>`).join("")}`
            : `<p class="muted">No patterns saved for this platform yet. Save viral posts from <a href="#/trends">Trends</a>, or right-click a post with the Bip extension.</p>`}
            ${topics.length ? `<h3 class="muted small">Trending in your topics today</h3>${topics.map((x, i) => `<div class="item" style="cursor:default"><span class="kind">${esc(x.source)}</span>
              <span><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a></span>
              <span class="when"><button class="btn ghost small" data-ride="${i}">${p.trend === x.url ? "Linked" : "Link to this post"}</button></span></div>`).join("")}` : ""}`;
          box.querySelectorAll("[data-outline]").forEach((b) => b.addEventListener("click", () => {
            const o = pats[+b.dataset.outline].outline;
            if (body.value.trim()) return copy(o);
            body.value = o; dirty = true; body.dispatchEvent(new Event("input")); body.focus(); toast("Outline in. Fill each [bracket] with your story.", "notebook");
          }));
          box.querySelectorAll("[data-ride]").forEach((b) => b.addEventListener("click", async () => {
            const it = topics[+b.dataset.ride]; await save({ trend: it.url }); p.trend = it.url; toast("Linked. It shows in the gist next to this post."); drawCtx();
          }));
        }).catch((e) => { box.innerHTML = `<p class="err">${esc(e.message)}</p>`; });
      } else {
        const h = p.history;
        box.innerHTML = h.length ? `<div>${h.slice().reverse().map((v, i) => { const k = h.length - 1 - i;
            return `<button class="ver" ${v.text != null ? `data-hist="${k}"` : "disabled"} aria-pressed="${histSel === k}"><span>${when(v.at)}</span>
              <span class="muted">${esc(v.change)}${v.to ? ` → ${esc(v.to)}` : ""}</span><span class="muted small" style="margin-left:auto">${esc(v.by)}</span></button>`; }).join("")}</div>
          ${histSel !== null ? `<div class="diff">${wordDiff(h[histSel].text, body.value)}</div><div class="row"><span class="muted small">That version compared with now</span>
            <span class="spacer"></span><button class="btn" id="restore">Restore it</button></div>` : `<p class="muted small">Pick a version to compare it with now.</p>`}`
          : `<p class="muted">No changes yet. Every save keeps the version before it here.</p>`;
        box.querySelectorAll("[data-hist]").forEach((b) => b.addEventListener("click", () => { histSel = +b.dataset.hist; drawCtx(); }));
        const r = box.querySelector("#restore");
        if (r) r.addEventListener("click", async () => { await api("/api/post/restore", { id: p.id, index: histSel }); toast("Restored. The version before is in History too."); B.views.post(p.id); });
      }
    }
    main.querySelectorAll("[data-ctx]").forEach((b) => b.addEventListener("click", () => { ctxTab = b.dataset.ctx; drawCtx(); }));
    drawCtx();
  };

  // ---------------------------------------------------------------- Calendar
  let calMonth = "";
  B.views.calendar = async function calendar() {
    const d = await api("/api/calendar?" + q({ month: calMonth, project: B.project }));
    calMonth = d.month;
    const [y, m] = d.month.split("-").map(Number);
    const shift = (k) => { const t = new Date(y, m - 1 + k, 1); calMonth = `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}`; B.views.calendar(); };
    const todayIso = new Date().toLocaleDateString("en-CA");
    let cells = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((x) => `<div class="dow">${x}</div>`).join("");
    cells += "<div></div>".repeat(d.first_weekday);
    for (let day = 1; day <= d.days; day++) {
      const iso = `${d.month}-${String(day).padStart(2, "0")}`;
      const items = d.posts.filter((p) => p.day === iso);
      cells += `<div class="day ${iso === todayIso ? "today" : ""}" data-day="${iso}"><span class="n">${day}</span>${d.sessions[iso] ? `<span class="work" title="${d.sessions[iso]} sessions"></span>` : ""}
        ${items.map((p) => `<span class="chip ${esc(p.status)}" data-id="${esc(p.id)}" ${p.status === "scheduled" ? `draggable="true" data-time="${esc(p.time)}"` : ""} title="${esc(p.title)}">${esc(p.time || "")} ${esc(p.title)}</span>`).join("")}</div>`;
    }
    main.innerHTML = `<div class="row"><h1>${esc(d.title)}</h1><span class="spacer"></span>
        <button class="btn ghost" id="prev" aria-label="Previous month">←</button><button class="btn ghost" id="now">Today</button><button class="btn ghost" id="next" aria-label="Next month">→</button>
        <button class="btn" id="newpost">New post</button></div>
      <p class="muted small"><span class="work" style="margin:0 4px 0 0"></span>days you worked · purple: scheduled (drag to another day) · green: posted</p>
      <div class="cal">${cells}</div>`;
    main.querySelector("#prev").addEventListener("click", () => shift(-1));
    main.querySelector("#next").addEventListener("click", () => shift(1));
    main.querySelector("#now").addEventListener("click", () => { calMonth = ""; B.views.calendar(); });
    main.querySelector("#newpost").addEventListener("click", () => B.newPost());
    main.querySelectorAll(".chip").forEach((c) => {
      c.addEventListener("click", () => B.go("post", c.dataset.id));
      c.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", JSON.stringify({ id: c.dataset.id, time: c.dataset.time })));
    });
    main.querySelectorAll(".day").forEach((cell) => {
      cell.addEventListener("dragover", (e) => { e.preventDefault(); cell.classList.add("over"); });
      cell.addEventListener("dragleave", () => cell.classList.remove("over"));
      cell.addEventListener("drop", async (e) => {
        e.preventDefault(); cell.classList.remove("over");
        const { id, time } = JSON.parse(e.dataTransfer.getData("text/plain") || "{}");
        if (!id) return;
        await api("/api/post/save", { id, fields: { scheduled_for: `${cell.dataset.day}T${time || "09:30"}` } });
        toast(`Moved to ${new Date(cell.dataset.day + "T12:00").toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })}.`, "notebook");
        B.views.calendar();
      });
    });
  };

  // ---------------------------------------------------------------- Timeline
  B.views.timeline = async function timeline(open) {
    const d = await api("/api/timeline?" + q({ project: B.project, days: 60 }));
    let html = `<div class="row"><h1>Timeline</h1><span class="spacer"></span><input class="in" id="tq" placeholder="Search sessions" aria-label="Search sessions"></div>
      <p class="muted">Your work log, newest first. Open a session to see what happened and make a post from it.</p>`;
    if (!d.sessions.length) html += `<div class="empty"><img class="bipav" src="${img("sleepy")}" alt=""><span class="muted">No sessions in the last 60 days${B.project ? " for this project" : ""}.</span></div>`;
    let day = "";
    for (const s of d.sessions) {
      if (s.day !== day) { day = s.day; html += `<div class="day-h">${new Date(day + "T12:00").toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" })}</div>`; }
      html += `<div class="sess" data-ref="${esc(s.ref)}" data-q="${esc((s.title + " " + s.project_name).toLowerCase())}"><div class="head"><span class="kind">${esc(s.agent)}</span>
        <b>${esc(s.title)}</b><span class="muted small">${esc(s.project_name || "")} · ${s.started ? new Date(s.started).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : ""} · ${Math.round(s.minutes)} min · ${s.files} files</span>
        <span class="tags">${esc(s.tags.join(" "))}${s.posts.length ? ` · ${s.posts.length} post${s.posts.length > 1 ? "s" : ""}` : ""}</span></div><div class="body"></div></div>`;
    }
    main.innerHTML = html;
    const tq = main.querySelector("#tq");
    tq.addEventListener("input", () => main.querySelectorAll(".sess").forEach((s) => { s.hidden = tq.value && !s.dataset.q.includes(tq.value.toLowerCase()); }));
    main.querySelectorAll(".sess .head").forEach((h) => h.addEventListener("click", () => expand(h.parentElement)));
    if (open) { const el = [...main.querySelectorAll(".sess")].find((s) => s.dataset.ref === open); if (el) { expand(el); el.scrollIntoView({ block: "start" }); } }
  };
  async function expand(el) {
    const box = el.querySelector(".body");
    if (box.innerHTML) { box.innerHTML = ""; return; }
    const s = await api("/api/session?ref=" + encodeURIComponent(el.dataset.ref));
    box.innerHTML = `<div style="padding:10px 0">
      ${s.shots.length ? `<div class="thumbs" style="margin-bottom:10px">${s.shots.map((im) => `<figure><img src="${esc(im.url)}" alt=""></figure>`).join("")}</div>` : ""}
      ${s.summary ? `<pre>${esc(s.summary)}</pre>` : ""}
      ${s.files.length ? `<p class="small"><b>Files:</b> ${s.files.slice(0, 12).map(esc).join(", ")}${s.files.length > 12 ? "…" : ""}</p>` : ""}
      ${s.articles.length ? `<p class="small"><b>Related reading:</b> ${s.articles.slice(0, 4).map((a) => `<a href="${esc(a.url || a.u || "#")}" target="_blank" rel="noopener noreferrer">${esc(a.title || a.t || "article")}</a>`).join(" · ")}</p>` : ""}
      <div class="row"><button class="btn" data-newfrom>New post from this</button></div></div>`;
    box.querySelector("[data-newfrom]").addEventListener("click", () => B.newPost({ title: s.title, session: s.ref,
      hint: `From your ${s.agent} session on ${s.day}`, attach: [] }));
  }

  // ---------------------------------------------------------------- Trends
  let trendPlat = "", openTrend = "";
  const FMT_FOR = (t) => ({ linkedin: "linkedin", threads: "threads", bluesky: "bluesky", reddit: "reddit" })[t.platform] || "x-short";
  B.views.trends = async function trends() {
    const d = await api("/api/trends" + (trendPlat ? "?platform=" + trendPlat : ""));
    const P = d.platforms, t = d.topics || {};
    const chips = [["", "All"], ...Object.entries(P).filter(([k]) => k !== "other")];
    main.innerHTML = `<div class="row"><h1>Trends</h1><span class="spacer"></span><button class="btn ghost" id="refresh">Check sources now</button></div>
      <p class="muted">Posts that went viral, and why. Bip learns each one's pattern (hook, length, structure, ending) so you can use it for <b>your</b> story; it never copies anyone's words into your drafts.</p>
      <div class="two">
        <div>
          <h2 style="margin-top:12px">Save a viral post</h2>
          <form class="tform" id="tform">
            <textarea id="ttext" required placeholder="Paste the whole post here: its text exactly as it appeared." style="min-height:150px"></textarea>
            <div class="row"><select id="tplat" aria-label="Platform" style="flex:1">${Object.entries(P).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select>
              <input id="turl" placeholder="Link to the post (optional)" aria-label="Link" style="flex:2"></div>
            <div class="metrics">${["likes", "reposts", "replies", "views"].map((m) => `<input id="tm-${m}" placeholder="${m}" aria-label="${m}" inputmode="numeric">`).join("")}</div>
            <div class="row"><button class="btn">Save as a trend</button><span class="small err" id="terr"></span></div>
          </form>
          <p class="small muted">Or, with the Bip extension: right-click any post on X, LinkedIn, Reddit, Threads or Bluesky and choose <b>Save this post as a trend</b>.</p>
        </div>
        <div>
          <h2 style="margin-top:12px">Trending in your topics</h2>
          <p class="small muted" style="margin-top:-4px">${t.topics ? `${esc((t.topics || []).join(", "))} · checked ${when(t.checked_at)}` : "Not checked yet today."} From Hacker News, Reddit, GitHub, dev.to and Product Hunt.</p>
          ${(t.items || []).length ? `<div class="list">${t.items.slice(0, 10).map((x, i) => `<div class="item" style="cursor:default"><span class="kind" style="min-width:86px">${esc(x.source)}</span>
              <span><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a><div class="muted small">${esc(x.meta || "")}</div></span>
              <span class="when"><button class="btn ghost small" data-ride="${i}">Write about this</button></span></div>`).join("")}</div>`
            : `<div class="empty"><img class="bipav" src="${img("thinking")}" alt=""><span class="muted">Nothing yet. Press <b>Check sources now</b>.</span></div>`}
        </div>
      </div>
      <h2>Patterns that went viral</h2>
      ${d.patterns.length ? `<div class="two">${d.patterns.map((x, i) => `<div class="panel"><b>${esc(x.pattern_name)}</b>
          <div class="muted small">${esc(P[x.platform] || x.platform)} · ${esc(x.why)} · ${num(x.engagement)} engagement</div>
          <div class="outline" style="margin:8px 0">${esc(x.outline)}</div>
          <button class="btn" data-use="${esc(x.id)}">Use this pattern</button></div>`).join("")}</div>`
        : `<p class="muted">Save a few viral posts and their patterns show up here, best first.</p>`}
      <h2>Saved posts</h2>
      <div class="chips">${chips.map(([k, l]) => `<button data-p="${k}" aria-pressed="${k === trendPlat}">${esc(l)}</button>`).join("")}</div>
      ${d.saved.length ? `<div class="list">${d.saved.map((x) => `<div class="sess" data-tid="${esc(x.id)}"><div class="head">
          <span class="kind">${esc(x.platform_name)}</span><b>${esc(x.pattern_name)}</b>
          <span class="muted small">${num(x.engagement)} engagement · ${esc(x.source)} · ${when(x.saved_at)}</span>
          <div class="muted small" style="flex-basis:100%">${esc(x.text.replace(/\s+/g, " ").slice(0, 140))}${x.text.length > 140 ? "…" : ""}</div></div><div class="body"></div></div>`).join("")}</div>`
        : `<div class="empty"><img class="bipav" src="${img("notebook")}" alt=""><span class="muted">No trends saved${trendPlat ? " for this platform" : ""} yet.</span></div>`}`;
    const byId = Object.fromEntries(d.saved.map((x) => [x.id, x]));
    const use = (x) => B.newPost({ body: x.outline, format: FMT_FOR(x), title: "", hint: `Using the pattern “${x.pattern_name}”` });
    main.querySelector("#refresh").addEventListener("click", async (e) => {
      e.target.disabled = true; e.target.textContent = "Checking…";
      try { await api("/api/trends/refresh", {}); toast("Fresh trends are in."); } catch (err) { toast(err.message, "thinking"); }
      B.views.trends();
    });
    main.querySelector("#tform").addEventListener("submit", async (e) => {
      e.preventDefault();
      const metrics = {}; ["likes", "reposts", "replies", "views"].forEach((m) => { const v = main.querySelector("#tm-" + m).value.trim(); if (v) metrics[m] = v; });
      try {
        const r = await api("/api/trends/add", { text: main.querySelector("#ttext").value, platform: main.querySelector("#tplat").value,
          url: main.querySelector("#turl").value.trim(), metrics });
        openTrend = r.trend.id; toast(`Saved: ${r.trend.pattern_name}.`); B.views.trends();
      } catch (err) { main.querySelector("#terr").textContent = err.message; }
    });
    main.querySelectorAll("[data-ride]").forEach((b) => b.addEventListener("click", () => {
      const x = t.items[+b.dataset.ride];
      B.newPost({ title: x.title, trend: x.url, hint: `Riding the trend: ${x.title} (${x.source}). Tie it to something you built or learned.` });
    }));
    main.querySelectorAll("[data-use]").forEach((b) => b.addEventListener("click", () => use(byId[b.dataset.use] || d.saved.find((s) => s.id === b.dataset.use))));
    main.querySelectorAll("[data-p]").forEach((b) => b.addEventListener("click", () => { trendPlat = b.dataset.p; B.views.trends(); }));
    const expandTrend = (el) => {
      const box = el.querySelector(".body");
      if (box.innerHTML) { box.innerHTML = ""; return; }
      const x = byId[el.dataset.tid], pt = x.pattern;
      box.innerHTML = `<div class="two" style="padding:10px 0"><div>
          <h3 class="muted small">The post (for reference only)</h3><div class="notes">${esc(x.text)}</div>
          ${x.url ? `<p class="small"><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">Open the original ↗</a></p>` : ""}
          <h3 class="muted small">Its numbers</h3><div class="metrics">${["likes", "reposts", "replies", "views"].map((m) =>
            `<input data-m="${m}" value="${esc((x.metrics || {})[m] ?? "")}" placeholder="${m}" aria-label="${m}" inputmode="numeric">`).join("")}</div>
        </div><div>
          <h3 class="muted small">Why it worked</h3>
          <div class="pat"><span>${esc(pt.hook_why)}</span><span>${num(pt.chars)} chars · ${pt.words} words</span><span>${pt.paragraphs} paragraphs</span>
            ${pt.thread ? "<span>thread</span>" : ""}${pt.list_items >= 3 ? `<span>list of ${pt.list_items}</span>` : ""}
            <span>${Math.round(pt.short_line_ratio * 100)}% short lines</span><span>first line ${pt.first_line_chars} chars</span>
            <span>ends with a ${esc(pt.ending)}</span>${pt.emoji ? `<span>${pt.emoji} emoji</span>` : ""}${pt.hashtags ? `<span>${pt.hashtags} hashtags</span>` : ""}${x.media ? "<span>has media</span>" : ""}</div>
          <h3 class="muted small">Outline for your story</h3><div class="outline">${esc(x.outline)}</div>
          <div class="row" style="margin-top:10px"><button class="btn" data-use2>Use this pattern</button><button class="btn ghost" data-rm>Remove</button></div>
        </div></div>`;
      box.querySelector("[data-use2]").addEventListener("click", () => use(x));
      box.querySelector("[data-rm]").addEventListener("click", async () => { await api("/api/trends/remove", { id: x.id }); toast("Removed.", "notebook"); B.views.trends(); });
      box.querySelectorAll("[data-m]").forEach((i) => i.addEventListener("change", async () => {
        const r = await api("/api/trends/metrics", { id: x.id, metrics: { [i.dataset.m]: i.value } }); byId[x.id] = r.trend; toast("Numbers saved.", "notebook");
      }));
    };
    main.querySelectorAll("[data-tid] .head").forEach((h) => h.addEventListener("click", () => expandTrend(h.parentElement)));
    if (openTrend) { const el = main.querySelector(`[data-tid="${openTrend}"]`); openTrend = ""; if (el) { expandTrend(el); el.scrollIntoView({ block: "center" }); } }
  };

  // ---------------------------------------------------------------- Media
  let MEDIA = [];
  B.views.media = async function media() {
    const d = await api("/api/media?" + q({ project: B.project }));
    MEDIA = d.items;
    main.innerHTML = `<h1>Media</h1><p class="muted">Every screenshot and capture: from your agents' sessions, <code>buildinpublic shot</code>, the skill's captures and Bip's board snapshots. Click one to look closer or attach it to a post.</p>
      ${MEDIA.length ? `<div class="grid">${MEDIA.map((m, i) => `<button data-i="${i}"><img loading="lazy" src="${esc(m.url)}" alt=""><div class="cap"><b>${esc(m.caption)}</b>
        <span class="muted">${esc(m.source)} · ${when(m.when)}${m.used_by.length ? ` · in ${m.used_by.length} post${m.used_by.length > 1 ? "s" : ""}` : ""}</span></div></button>`).join("")}</div>`
        : `<div class="empty"><img class="bipav" src="${img("sleepy")}" alt=""><span class="muted">No screenshots yet. They arrive when you approve a capture, your agent tests your app in a browser, or you snap a board.</span></div>`}`;
    main.querySelectorAll("[data-i]").forEach((b) => b.addEventListener("click", () => viewer(+b.dataset.i)));
  };
  async function viewer(i) {
    const m = MEDIA[i];
    const drafts = (await api("/api/posts?" + q({ project: B.project }))).posts.filter((p) => !["posted", "skipped"].includes(p.status));
    const s = openModal(`<div class="viewer"><div class="stage" id="stage"><img id="vimg" src="${esc(m.url)}" alt="${esc(m.caption)}"></div>
      <div><h2 style="margin-top:0">${esc(m.caption)}</h2>
        <p class="small muted">${esc(m.source)}${m.project ? ` · ${esc(m.project)}` : ""}<br>${when(m.when)} · ${Math.round(m.size / 1024)} KB<br><span style="word-break:break-all">${esc(m.name)}</span></p>
        <label class="f small muted">Attach to a post<select id="att"><option value="">Choose a draft…</option>${drafts.map((p) => `<option value="${esc(p.id)}">${esc(p.title)} · ${esc(p.format_name)}</option>`).join("")}</select></label>
        <button class="btn ghost" id="newwith">New post with this image</button>
        ${m.used_by.length ? `<h3 class="muted small" style="margin-top:16px">Used in</h3>${m.used_by.map((p) => `<div class="item" data-post="${esc(p.id)}"><span class="t">${esc(p.title)}</span><span class="when">${statusChip(p.status)}</span></div>`).join("")}` : ""}
        <p class="small muted" style="margin-top:16px">Click to zoom (up to 4×), drag to pan, ← → for the next one, Esc to close.</p></div></div>`, true);
    const stage = s.querySelector("#stage"), im = s.querySelector("#vimg");
    let z = 1, x = 0, y = 0, drag = null;
    const apply = () => { im.style.transform = `translate(${x}px, ${y}px) scale(${z})`; stage.classList.toggle("zoomed", z > 1); };
    stage.addEventListener("click", (e) => { if (drag && drag.moved) return; z = z >= 4 ? 1 : z * 2; if (z === 1) { x = 0; y = 0; } apply(); });
    stage.addEventListener("wheel", (e) => { e.preventDefault(); z = Math.min(4, Math.max(1, z * (e.deltaY < 0 ? 1.2 : 1 / 1.2))); if (z === 1) { x = 0; y = 0; } apply(); }, { passive: false });
    stage.addEventListener("pointerdown", (e) => { if (z > 1) drag = { sx: e.clientX - x, sy: e.clientY - y, moved: false }; });
    stage.addEventListener("pointermove", (e) => { if (!drag) return; x = e.clientX - drag.sx; y = e.clientY - drag.sy; drag.moved = true; apply(); });
    window.addEventListener("pointerup", () => setTimeout(() => { drag = null; }, 0), { once: true });
    s.querySelector("#att").addEventListener("change", async (e) => {
      if (!e.target.value) return;
      await api("/api/post/attach", { id: e.target.value, image: m.path }); toast("Attached to the post."); closeModal(); B.views.media();
    });
    s.querySelector("#newwith").addEventListener("click", () => { closeModal(); B.newPost({ title: m.caption, attach: [m.path], hint: "With the image you picked from Media" }); });
    s.querySelectorAll("[data-post]").forEach((el) => el.addEventListener("click", () => { closeModal(); B.go("post", el.dataset.post); }));
    const keys = (e) => {
      if (!document.getElementById("stage")) return document.removeEventListener("keydown", keys);
      if (e.key === "ArrowRight" && i < MEDIA.length - 1) { document.removeEventListener("keydown", keys); viewer(i + 1); }
      if (e.key === "ArrowLeft" && i > 0) { document.removeEventListener("keydown", keys); viewer(i - 1); }
    };
    document.addEventListener("keydown", keys);
  }
})();
