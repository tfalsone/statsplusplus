/* Feedback drawer & Developer Mode client (privacy-safe: no cookies, no external inputs). */
(() => {
  "use strict";
  const SECRET_RE = /(token|key|secret|auth|password|cookie)/i;
  const errs = [];
  let clicks = [], isDev = false, locked = false, ghOk = false, ghMsg = "";
  let loaded = false, busy = false, lastTrig = null;
  const $ = id => document.getElementById(id);
  const qa = (s, root = document) => root.querySelectorAll(s);
  const txt = (id, s) => { const el = $(id); if (el) el.textContent = s; };
  const on = (id, ev, fn) => $(id)?.addEventListener(ev, fn);

  const post = async (url, body) => {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
    });
    return { ok: r.ok, data: await r.json() };
  };

  const pushErr = (msg, src, lineno = 0, colno = 0) => {
    if (errs.length >= 10) errs.shift();
    let source = "";
    try { source = src ? new URL(String(src), location.origin).pathname : ""; }
    catch { source = String(src || "").split("?")[0].slice(0, 120); }
    errs.push({ message: String(msg || "Error").slice(0, 240), source, lineno, colno });
  };
  addEventListener("error", e => pushErr(e.message || "Script error", e.filename, e.lineno, e.colno));
  addEventListener("unhandledrejection", e => pushErr(`UnhandledRejection: ${e.reason?.message || e.reason || "rejected"}`));

  const safeQuery = () => {
    if (!location.search) return "";
    try {
      const out = new URLSearchParams();
      new URLSearchParams(location.search).forEach((v, k) => { if (!SECRET_RE.test(k)) out.append(k, v); });
      return out.toString();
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

  const pageCtx = () => ({
    path: location.pathname || "/", query: safeQuery(), active_tab: activeTab(),
    viewport: `${innerWidth}x${innerHeight}`, js_errors: errs.slice(),
  });
  const getChip = g => document.querySelector(`.fb-chip-row[data-fb-group="${g}"] .fb-chip.fb-selected`)?.dataset.value || "";
  const setChip = (g, val) => qa(`.fb-chip-row[data-fb-group="${g}"] .fb-chip`).forEach(c => {
    const m = c.dataset.value === val;
    c.classList.toggle("fb-selected", m);
    c.setAttribute("aria-pressed", String(m));
  });
  const payload = () => {
    const chk = id => $(id)?.checked ?? true;
    const p = {
      title: $("fb-title")?.value.trim() || "", description: $("fb-desc")?.value.trim() || "",
      kind: getChip("kind") || "bug", page_context: pageCtx(),
      include: { page: chk("fb-inc-page"), app_league: chk("fb-inc-app"), js_errors: chk("fb-inc-js"), log: chk("fb-inc-log") },
    };
    if (isDev) { p.priority = getChip("priority"); p.area = getChip("area"); }
    return p;
  };
  const updateCount = () => {
    const bs = [...qa(".fb-diag-box")];
    txt("fb-diag-count", `${bs.filter(b => b.checked).length} of ${bs.length} selected`);
  };
  const showStatus = (text, o = {}) => {
    const st = $("fb-status");
    if (!st) return;
    st.textContent = "";
    st.className = `fb-status${text ? " fb-status-show" : ""}${o.err ? " fb-status-err" : ""}`;
    if (!text) return;
    st.append(document.createTextNode(text));
    if (o.url) st.append(" ", Object.assign(document.createElement("a"), { href: o.url, target: "_blank", rel: "noopener noreferrer", className: "fb-status-link", textContent: o.label || o.url }));
    if (o.suffix) st.append(` ${o.suffix}`);
  };
  const setVal = (msg, id) => {
    const al = $("fb-validation");
    if (al) { al.textContent = msg || ""; al.classList.toggle("fb-hidden", !msg); }
    if (id) $(id)?.focus();
  };
  const syncMode = () => {
    qa(".fb-dev-only").forEach(el => el.classList.toggle("fb-hidden", !isDev));
    const b = $("fb-mode-badge");
    if (b) {
      b.className = `fb-badge${!isDev ? " fb-badge-user" : loaded && !ghOk ? " fb-badge-warn" : ""}`;
      b.textContent = !isDev ? "GitHub · Prefilled URL" : !loaded ? "DEV · checking gh…" : ghOk ? "DEV · gh ready" : "DEV · gh unavailable";
    }
    if ($("fb-submit-btn") && !busy) $("fb-submit-btn").textContent = isDev && ghOk ? "Create GitHub Issue" : "Open on GitHub ↗";
  };
  const syncFab = () => {
    const ex = $("fb-fab");
    if (isDev && !ex) {
      const btn = Object.assign(document.createElement("button"), { type: "button", className: "fb-fab", id: "fb-fab" });
      btn.setAttribute("aria-label", "Open Developer Feedback");
      btn.append(
        Object.assign(document.createElement("span"), { textContent: "✦ Dev Feedback" }),
        Object.assign(document.createElement("span"), { className: "fb-kbd", textContent: "Alt+Shift+F" }),
      );
      btn.addEventListener("click", () => openDrawer(btn));
      document.body.append(btn);
    } else if (!isDev && ex) ex.remove();
  };
  const fetchContext = async () => {
    txt("fb-meta-app", "Loading…");
    txt("fb-meta-log", "Loading…");
    try {
      const d = await (await fetch("/api/feedback/context", { headers: { Accept: "application/json" } })).json();
      if (!d?.ok) return;
      loaded = true; isDev = !!d.dev_mode; locked = !!d.env_locked; ghOk = !!d.gh_available; ghMsg = d.gh_status || "";
      syncMode(); syncFab();
      const lg = d.league || {};
      const bits = [`v${d.app_version || "?"}${isDev && d.git_sha ? ` (${d.git_sha})` : ""}`, `Py ${d.python_version || "?"}`];
      if (lg.ratings_scale) bits.push(`scale=${lg.ratings_scale}`);
      if (lg.game_date) bits.push(`game_date=${lg.game_date}`);
      txt("fb-meta-app", bits.join(" · "));
      txt("fb-meta-log", d.log_exists ? `Last ${d.log_lines} lines (scrubbed)` : "No log file yet");
      if (isDev) txt("dev-mode-gh-status", ghOk ? "gh CLI: ready" : `gh CLI: unavailable (${ghMsg || "URL fallback"})`);
    } catch { txt("fb-meta-app", "Unavailable"); txt("fb-meta-log", "Unavailable"); }
  };

  const selectTab = async which => {
    const c = which === "compose", tc = $("fb-tab-compose"), tp = $("fb-tab-preview"), pc = $("fb-pane-compose"), pp = $("fb-pane-preview");
    if (!tc || !tp || !pc || !pp) return;
    [[tc, c], [tp, !c]].forEach(([el, a]) => { el.classList.toggle("fb-tab-active", a); el.setAttribute("aria-selected", String(a)); el.tabIndex = a ? 0 : -1; });
    pc.classList.toggle("fb-hidden", !c); pp.classList.toggle("fb-hidden", c);
    if (!c) {
      txt("fb-md-preview", "Loading preview…");
      try {
        const r = await post("/api/feedback/preview", payload());
        txt("fb-md-preview", r.ok && r.data?.ok ? r.data.markdown : "Preview failed.");
      } catch { txt("fb-md-preview", "Preview failed."); }
    }
  };
  const isOpen = () => !$("fb-backdrop")?.classList.contains("fb-hidden");
  const openDrawer = trig => {
    const bd = $("fb-backdrop");
    if (!bd) return;
    lastTrig = trig || document.activeElement;
    setVal(""); showStatus(""); selectTab("compose");
    const pg = pageCtx();
    setChip("area", pg.path.toLowerCase().startsWith("/api/") ? "area:data" : "area:web-ui");
    txt("fb-meta-page", [pg.path + (pg.query ? `?${pg.query}` : ""), pg.active_tab ? `tab=${pg.active_tab}` : "", pg.viewport].filter(Boolean).join(" · "));
    txt("fb-meta-js", errs.length ? `${errs.length} uncaught error(s)` : "0 uncaught errors");
    txt("fb-area-hint", `(from ${pg.path})`);
    updateCount(); syncMode();
    bd.classList.remove("fb-hidden"); bd.setAttribute("aria-hidden", "false");
    $("fb-title")?.focus();
    fetchContext();
  };
  const closeDrawer = () => {
    const bd = $("fb-backdrop");
    if (!bd || bd.classList.contains("fb-hidden")) return;
    bd.classList.add("fb-hidden"); bd.setAttribute("aria-hidden", "true");
    if (lastTrig?.focus && document.contains(lastTrig)) lastTrig.focus();
    lastTrig = null;
  };
  const trapFocus = e => {
    const vis = [...qa('button:not([disabled]):not([tabindex="-1"]),input:not([disabled]),textarea:not([disabled]),summary,a[href]', $("fb-backdrop"))].filter(el => el.offsetParent !== null);
    if (!vis.length) return;
    if (e.shiftKey && document.activeElement === vis[0]) { e.preventDefault(); vis.at(-1).focus(); }
    else if (!e.shiftKey && document.activeElement === vis.at(-1)) { e.preventDefault(); vis[0].focus(); }
  };

  const copyMd = async () => {
    const btn = $("fb-copy-btn");
    if (btn) btn.disabled = true;
    showStatus("");
    try {
      const r = await post("/api/feedback/preview", payload());
      if (!r.ok || !r.data?.ok) return showStatus("Preview failed.", { err: true });
      const md = r.data.markdown || "";
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(md).then(() => showStatus("✓ Copied markdown")).catch(() => prompt("Copy:", md));
      else prompt("Copy:", md);
    } catch { showStatus("Copy failed.", { err: true }); }
    finally { if (btn) btn.disabled = false; }
  };

  const submit = async () => {
    if (busy) return;
    setVal(""); showStatus("");
    const p = payload();
    if (!p.title) { selectTab("compose"); return setVal("Enter a title.", "fb-title"); }
    if (!p.description) { selectTab("compose"); return setVal("Enter a description.", "fb-desc"); }
    const btn = $("fb-submit-btn");
    busy = true; if (btn) btn.disabled = true;

    try {
      if (isDev && ghOk) {
        if (btn) btn.textContent = "Creating…";
        const { ok, data: d } = await post("/api/feedback/submit", p);
        if (ok && d?.ok && d.issue_url) {
          showStatus("✓ Created:", { url: d.issue_url, label: d.issue_url.replace(/^https:\/\/github\.com\//, "") });
          if ($("fb-title")) $("fb-title").value = "";
          if ($("fb-desc")) $("fb-desc").value = "";
        } else {
          showStatus(`✗ ${d?.error || "gh failed."} Draft kept —`, {
            err: true, url: d?.github_url || "", label: d?.github_url ? "Open on GitHub ↗" : "", suffix: "or Copy Markdown.",
          });
        }
        return;
      }
      if (btn) btn.textContent = "Opening…";
      const { ok, data: d } = await post("/api/feedback/preview", p);
      if (!ok || !d?.ok || !d.github_url) return showStatus("URL build failed.", { err: true });
      open(d.github_url, "_blank", "noopener,noreferrer");
      showStatus("✓ Ready:", {
        url: d.github_url, label: "Open on GitHub ↗",
        suffix: d.url_truncated ? "(Trimmed for URL limit — use Copy Markdown.)" : "",
      });
    } catch { showStatus("✗ Request failed. Draft kept.", { err: true }); }
    finally { busy = false; if (btn) btn.disabled = false; syncMode(); }
  };

  const init = () => {
    try { const b = JSON.parse($("fb-bootstrap")?.textContent || "{}"); isDev = !!b.dev_mode; locked = !!b.env_locked; } catch {}
    ["fb-footer-btn", "fb-fab", "settings-send-feedback-btn"].forEach(id => on(id, "click", () => openDrawer($(id))));
    on("fb-close-btn", "click", closeDrawer);
    on("fb-backdrop", "click", e => { if (e.target === $("fb-backdrop")) closeDrawer(); });
    on("fb-tab-compose", "click", () => selectTab("compose"));
    on("fb-tab-preview", "click", () => selectTab("preview"));
    document.querySelector(".fb-tabs")?.addEventListener("keydown", e => {
      if (!/^(ArrowLeft|ArrowRight|Home|End)$/.test(e.key)) return;
      e.preventDefault();
      const next = e.key === "Home" ? "compose" : e.key === "End" ? "preview" : ($("fb-tab-compose").classList.contains("fb-tab-active") ? "preview" : "compose");
      selectTab(next);
      $(`fb-tab-${next}`)?.focus();
    });
    qa(".fb-chip-row").forEach(r => qa(".fb-chip", r).forEach(c => c.addEventListener("click", () => setChip(r.dataset.fbGroup, c.dataset.value))));
    qa(".fb-diag-box").forEach(b => b.addEventListener("change", updateCount));
    ["fb-title", "fb-desc"].forEach(id => on(id, "input", () => setVal("")));
    on("fb-copy-btn", "click", copyMd);
    on("fb-submit-btn", "click", submit);
    on("footer-version", "click", () => {
      const now = Date.now();
      clicks = clicks.filter(t => now - t <= 3000);
      if (clicks.push(now) < 5) return;
      clicks = [];
      const card = $("dev-tools");
      if (card) { card.scrollIntoView({ behavior: "smooth", block: "center" }); card.focus(); }
      else location.href = "/settings?dev=1#dev-tools";
    });
    const card = $("dev-tools");
    if (card && location.hash === "#dev-tools") card.focus();
    if (card && isDev) fetchContext();
    const tog = $("dev-mode-toggle");
    tog?.addEventListener("change", async () => {
      const want = !!tog.checked;
      tog.disabled = true; txt("dev-mode-status", "Saving…");
      try {
        const { ok, data: d } = await post("/api/dev-mode", { enabled: want });
        if (ok && d?.ok) {
          isDev = !!d.dev_mode; locked = !!d.env_locked; loaded = false;
          txt("dev-mode-toggle-state", isDev ? "On" : "Off");
          txt("dev-mode-status", `Developer Mode ${isDev ? "enabled" : "disabled"}.`);
          syncFab(); syncMode();
          if (isDev) fetchContext();
        } else { tog.checked = !want; txt("dev-mode-status", d?.error || "Update failed."); }
      } catch { tog.checked = !want; txt("dev-mode-status", "Request failed."); }
      finally { if (!locked) tog.disabled = false; }
    });
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && isOpen()) { e.preventDefault(); closeDrawer(); }
      else if (e.key === "Tab" && isOpen()) trapFocus(e);
      else if (isDev && e.altKey && e.shiftKey && (e.key === "F" || e.key === "f")) {
        e.preventDefault();
        isOpen() ? closeDrawer() : openDrawer($("fb-fab") || document.activeElement);
      }
    });
  };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", init) : init();
})();
