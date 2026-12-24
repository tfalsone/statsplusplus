/* Feedback drawer & Dev Mode client (privacy-safe: no cookies, no external inputs). */
(() => {
  "use strict";
  const SECRET_RE = /(token|key|secret|auth|password|cookie)/i, HTTPS_RE = /^https:\/\//i;
  const errs = [];
  let clicks = [], isDev = false, locked = false, ghOk = false, ghMsg = "";
  let loaded = false, busy = false, lastTrig = null, ctxSeq = 0, prevSeq = 0;
  const $ = id => document.getElementById(id);
  const qa = (s, r = document) => r.querySelectorAll(s);
  const txt = (id, s) => { const e = $(id); if (e) e.textContent = s; };
  const ev = (el, k, fn) => el?.addEventListener(k, fn);
  const on = (id, k, fn) => ev($(id), k, fn);
  const mk = (t, p) => Object.assign(document.createElement(t), p);
  const hide = (e, v) => e?.classList.toggle("fb-hidden", v);
  const post = async (u, b) => {
    const r = await fetch(u, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(b) });
    return { ok: r.ok, data: await r.json() };
  };
  const pushErr = (m, s, l = 0, c = 0) => {
    if (errs.length >= 10) errs.shift();
    let src = "";
    try { src = s ? new URL(String(s), location.origin).pathname : ""; } catch { src = String(s || "").split("?")[0].slice(0, 120); }
    errs.push({ message: String(m || "Error").slice(0, 240), source: src, lineno: l, colno: c });
  };
  ev(window, "error", e => pushErr(e.message || "Script error", e.filename, e.lineno, e.colno));
  ev(window, "unhandledrejection", e => pushErr(`UnhandledRejection: ${e.reason?.message || e.reason || "rejected"}`));

  const safeQuery = () => {
    if (!location.search) return "";
    try {
      const o = new URLSearchParams();
      new URLSearchParams(location.search).forEach((v, k) => { if (!SECRET_RE.test(k)) o.append(k, v); });
      return o.toString();
    } catch { return ""; }
  };
  const activeTab = () => {
    const bd = $("fb-backdrop");
    for (const sel of ['[role="tab"][aria-selected="true"]', ".tab.active", ".tab-btn.active", ".subtab-btn.active"]) {
      for (const n of qa(sel)) {
        if (bd?.contains(n)) continue;
        const t = (n.dataset?.tab || n.textContent || n.id || "").trim().replace(/\s+/g, " ").slice(0, 60);
        if (t) return t;
      }
    }
    return "";
  };
  const pageCtx = () => ({ path: location.pathname || "/", query: safeQuery(), active_tab: activeTab(), viewport: `${innerWidth}x${innerHeight}`, js_errors: errs.slice() });
  const getChip = g => document.querySelector(`.fb-chip-row[data-fb-group="${g}"] .fb-selected`)?.dataset.value || "";
  const setChip = (g, v) => qa(`.fb-chip-row[data-fb-group="${g}"] .fb-chip`).forEach(c => { const m = c.dataset.value === v; c.classList.toggle("fb-selected", m); c.setAttribute("aria-pressed", String(m)); });
  const payload = () => {
    const c = id => $(id)?.checked ?? true;
    const p = { title: $("fb-title")?.value.trim() || "", description: $("fb-desc")?.value.trim() || "", kind: getChip("kind") || "bug", page_context: pageCtx(), include: { page: c("fb-inc-page"), app_league: c("fb-inc-app"), js_errors: c("fb-inc-js"), log: c("fb-inc-log") } };
    if (isDev) { p.priority = getChip("priority"); p.area = getChip("area"); }
    return p;
  };
  const updateCount = () => { const bs = [...qa(".fb-diag-box")]; txt("fb-diag-count", `${bs.filter(b => b.checked).length} of ${bs.length} selected`); };
  const updatePageMeta = () => {
    const pg = pageCtx();
    txt("fb-meta-page", [pg.path + (pg.query ? `?${pg.query}` : ""), pg.active_tab && `tab=${pg.active_tab}`, pg.viewport].filter(Boolean).join(" · "));
    return pg;
  };
  const showStatus = (s, o = {}) => {
    const st = $("fb-status");
    if (!st) return;
    st.textContent = ""; st.className = `fb-status${s ? " fb-status-show" : ""}${o.err ? " fb-status-err" : ""}`;
    if (!s) return;
    st.append(document.createTextNode(s));
    if (o.url && HTTPS_RE.test(o.url)) st.append(" ", mk("a", { href: o.url, target: "_blank", rel: "noopener noreferrer", className: "fb-status-link", textContent: o.label || o.url }));
    if (o.suffix) st.append(` ${o.suffix}`);
  };
  const setVal = (m, id) => { txt("fb-validation", m || ""); hide($("fb-validation"), !m); if (id) $(id)?.focus(); };
  const syncMode = () => {
    qa(".fb-dev-only").forEach(e => hide(e, !isDev));
    const b = $("fb-mode-badge"), show = isDev && loaded && !ghOk;
    if (b) { b.className = `fb-badge${!isDev ? " fb-badge-user" : show ? " fb-badge-warn" : ""}`; b.textContent = !isDev ? "GitHub · Prefilled URL" : !loaded ? "DEV · checking gh…" : ghOk ? "DEV · gh ready" : "DEV · gh unavailable"; }
    hide($("fb-gh-hint"), !show); txt("fb-gh-hint", show ? `gh unavailable (${ghMsg || "unauthenticated"}) — using prefilled URL.` : "");
    if ($("fb-submit-btn") && !busy) txt("fb-submit-btn", isDev && (!loaded || ghOk) ? "Create GitHub Issue" : "Open on GitHub ↗");
  };
  const syncFab = () => {
    const ex = $("fb-fab");
    if (isDev && !ex) {
      const b = mk("button", { type: "button", className: "fb-fab", id: "fb-fab" });
      b.setAttribute("aria-label", "Open Developer Feedback");
      b.append(mk("span", { textContent: "✦ Dev Feedback" }), mk("span", { className: "fb-kbd", textContent: "Alt+Shift+F" }));
      ev(b, "click", () => openDrawer(b)); document.body.append(b);
    } else if (!isDev && ex) ex.remove();
  };
  const fetchContext = async () => {
    const seq = ++ctxSeq;
    txt("fb-meta-app", "Loading context…"); txt("fb-meta-log", "Loading context…");
    try {
      const d = await (await fetch("/api/feedback/context", { headers: { Accept: "application/json" } })).json();
      if (seq !== ctxSeq) return;
      if (!d?.ok) { txt("fb-meta-app", "Unavailable"); txt("fb-meta-log", "Unavailable"); return; }
      loaded = true; isDev = !!d.dev_mode; locked = !!d.env_locked; ghOk = !!d.gh_available; ghMsg = d.gh_status || "";
      syncMode(); syncFab();
      const lg = d.league || {}, bits = [`v${d.app_version || "?"}${isDev && d.git_sha ? ` (${d.git_sha})` : ""}`, `Py ${d.python_version || "?"}`, lg.ratings_scale && `scale=${lg.ratings_scale}`, lg.game_date && `game_date=${lg.game_date}`].filter(Boolean);
      txt("fb-meta-app", bits.join(" · "));
      txt("fb-meta-log", d.log_exists ? `Last ${d.log_lines} lines (scrubbed)` : "No log file yet");
      txt("dev-mode-gh-status", isDev ? (ghOk ? "gh CLI: ready" : `gh CLI: unavailable (${ghMsg || "URL fallback"})`) : "");
    } catch { if (seq === ctxSeq) { txt("fb-meta-app", "Unavailable"); txt("fb-meta-log", "Unavailable"); } }
  };
  const selectTab = async w => {
    const c = w === "compose", tc = $("fb-tab-compose"), tp = $("fb-tab-preview");
    if (!tc || !tp) return;
    [[tc, c], [tp, !c]].forEach(([e, a]) => { e.classList.toggle("fb-tab-active", a); e.setAttribute("aria-selected", String(a)); e.tabIndex = a ? 0 : -1; });
    hide($("fb-pane-compose"), !c); hide($("fb-pane-preview"), c);
    if (!c) {
      const seq = ++prevSeq;
      txt("fb-md-preview", "Loading preview…");
      try { const r = await post("/api/feedback/preview", payload()); if (seq === prevSeq) txt("fb-md-preview", r.ok && r.data?.ok ? r.data.markdown : "Preview failed."); }
      catch { if (seq === prevSeq) txt("fb-md-preview", "Preview failed."); }
    }
  };
  const isOpen = () => !$("fb-backdrop")?.classList.contains("fb-hidden");
  const openDrawer = trig => {
    const bd = $("fb-backdrop");
    if (!bd) return;
    lastTrig = trig || document.activeElement;
    setVal(""); showStatus(""); selectTab("compose");
    const pg = updatePageMeta();
    setChip("area", pg.path.toLowerCase().startsWith("/api/") ? "area:data" : "area:web-ui");
    txt("fb-meta-js", errs.length ? `${errs.length} uncaught error(s)` : "0 uncaught errors");
    txt("fb-area-hint", `(from ${pg.path})`);
    updateCount(); syncMode();
    hide(bd, false); bd.setAttribute("aria-hidden", "false");
    $("fb-title")?.focus(); fetchContext();
  };
  const closeDrawer = () => {
    const bd = $("fb-backdrop");
    if (!bd || !isOpen()) return;
    hide(bd, true); bd.setAttribute("aria-hidden", "true");
    if (lastTrig?.focus && document.contains(lastTrig)) lastTrig.focus();
    lastTrig = null;
  };
  const trapFocus = e => {
    const vis = [...qa('button:not([disabled]):not([tabindex="-1"]),input:not([disabled]),textarea:not([disabled]),summary,a[href]', $("fb-backdrop"))].filter(el => el.offsetParent !== null);
    if (!vis.length) return;
    if (!vis.includes(document.activeElement)) { e.preventDefault(); (e.shiftKey ? vis.at(-1) : vis[0]).focus(); return; }
    if (e.shiftKey && document.activeElement === vis[0]) { e.preventDefault(); vis.at(-1).focus(); }
    else if (!e.shiftKey && document.activeElement === vis.at(-1)) { e.preventDefault(); vis[0].focus(); }
  };
  const copyMd = async () => {
    const b = $("fb-copy-btn"); if (b) b.disabled = true; showStatus("");
    try {
      const r = await post("/api/feedback/preview", payload());
      if (!r.ok || !r.data?.ok) return showStatus("Preview failed.", { err: true });
      const md = r.data.markdown || "";
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(md).then(() => showStatus("✓ Copied markdown")).catch(() => prompt("Copy:", md));
      else prompt("Copy:", md);
    } catch { showStatus("Copy failed.", { err: true }); }
    finally { if (b) b.disabled = false; }
  };
  const submit = async () => {
    if (busy) return;
    setVal(""); showStatus("");
    const p = payload();
    if (!p.title) { selectTab("compose"); return setVal("Enter a title.", "fb-title"); }
    if (!p.description) { selectTab("compose"); return setVal("Enter a description.", "fb-desc"); }
    const b = $("fb-submit-btn"); busy = true; if (b) b.disabled = true;
    try {
      if (isDev && !loaded) await fetchContext();
      if (isDev && ghOk) {
        txt("fb-submit-btn", "Creating issue…");
        const { ok, data: d } = await post("/api/feedback/submit", p);
        if (ok && d?.ok && HTTPS_RE.test(d.issue_url || "")) {
          showStatus("✓ Created:", { url: d.issue_url, label: d.issue_url.replace(/^https:\/\/github\.com\//i, "") });
          if ($("fb-title")) $("fb-title").value = ""; if ($("fb-desc")) $("fb-desc").value = "";
        } else showStatus(`✗ ${d?.error || "gh failed."} Draft kept —`, { err: true, url: d?.github_url || "", label: d?.github_url ? "Open on GitHub ↗" : "", suffix: "or Copy Markdown." });
        return;
      }
      txt("fb-submit-btn", "Opening…");
      const { ok, data: d } = await post("/api/feedback/preview", p);
      if (!ok || !d?.ok || !HTTPS_RE.test(d.github_url || "")) return showStatus("URL build failed.", { err: true });
      open(d.github_url, "_blank", "noopener,noreferrer");
      showStatus("✓ Ready:", { url: d.github_url, label: "Open on GitHub ↗", suffix: d.url_truncated ? "(Trimmed — use Copy Markdown.)" : "" });
    } catch { showStatus("✗ Request failed. Draft kept.", { err: true }); }
    finally { busy = false; if (b) b.disabled = false; syncMode(); }
  };
  const init = () => {
    try { const b = JSON.parse($("fb-bootstrap")?.textContent || "{}"); isDev = !!b.dev_mode; locked = !!b.env_locked; } catch {}
    ["fb-footer-btn", "fb-fab", "settings-send-feedback-btn"].forEach(id => on(id, "click", () => openDrawer($(id))));
    on("fb-close-btn", "click", closeDrawer); on("fb-backdrop", "click", e => { if (e.target === $("fb-backdrop")) closeDrawer(); });
    on("fb-tab-compose", "click", () => selectTab("compose")); on("fb-tab-preview", "click", () => selectTab("preview"));
    ev(document.querySelector(".fb-tabs"), "keydown", e => {
      if (!/^(ArrowLeft|ArrowRight|Home|End)$/.test(e.key)) return;
      e.preventDefault();
      const n = e.key === "Home" ? "compose" : e.key === "End" ? "preview" : ($("fb-tab-compose").classList.contains("fb-tab-active") ? "preview" : "compose");
      selectTab(n); $(`fb-tab-${n}`)?.focus();
    });
    qa(".fb-chip-row").forEach(r => qa(".fb-chip", r).forEach(c => ev(c, "click", () => setChip(r.dataset.fbGroup, c.dataset.value))));
    qa(".fb-diag-box").forEach(b => ev(b, "change", updateCount));
    ["fb-title", "fb-desc"].forEach(id => on(id, "input", () => setVal("")));
    on("fb-copy-btn", "click", copyMd); on("fb-submit-btn", "click", submit);
    on("footer-version", "click", () => {
      const now = Date.now();
      clicks = clicks.filter(t => now - t <= 3000);
      if (clicks.push(now) < 5) return;
      clicks = []; const card = $("dev-tools");
      if (card) { card.scrollIntoView({ behavior: "smooth", block: "center" }); card.focus(); } else location.href = "/settings?dev=1#dev-tools";
    });
    const tog = $("dev-mode-toggle"), card = $("dev-tools");
    if (card && location.hash === "#dev-tools") card.focus();
    if (card && isDev) fetchContext();
    ev(tog, "change", async () => {
      const want = !!tog.checked; tog.disabled = true; txt("dev-mode-status", "Saving…"); ctxSeq += 1;
      try {
        const { ok, data: d } = await post("/api/dev-mode", { enabled: want });
        if (ok && d?.ok) {
          isDev = !!d.dev_mode; locked = !!d.env_locked; loaded = false;
          txt("dev-mode-toggle-state", isDev ? "On" : "Off"); txt("dev-mode-status", `Developer Mode ${isDev ? "enabled" : "disabled"}.`);
          if (!isDev) txt("dev-mode-gh-status", "");
          syncFab(); syncMode(); if (isDev) fetchContext();
        } else { if (d?.env_locked) locked = true; tog.checked = !want; txt("dev-mode-status", d?.error || "Update failed."); }
      } catch { tog.checked = !want; txt("dev-mode-status", "Request failed."); }
      finally { if (!locked) tog.disabled = false; }
    });
    ev(window, "resize", () => { if (isOpen()) updatePageMeta(); });
    ev(document, "keydown", e => {
      if (e.key === "Escape" && isOpen()) { e.preventDefault(); closeDrawer(); }
      else if (e.key === "Tab" && isOpen()) trapFocus(e);
      else if (isDev && e.altKey && e.shiftKey && (e.key === "F" || e.key === "f")) { e.preventDefault(); isOpen() ? closeDrawer() : openDrawer($("fb-fab") || document.activeElement); }
    });
  };
  document.readyState === "loading" ? ev(document, "DOMContentLoaded", init) : init();
})();
