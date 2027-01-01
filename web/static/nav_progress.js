/* Global navigation feedback & guarded no-store intent prefetch (#142 slice 4a). */
(function () {
  "use strict";
  var SCOPE = "header, .org-nav, .breadcrumb, footer, #search-results";
  var TTL_MS = 30000, HOVER_MS = 65, FALLBACK_MS = 10000;
  var warmed = new Map(), inFlight = new Set(), gen = 0;
  var pendingLink = null, fallbackTimer = null, hoverTimer = null, hoverLink = null;

  function leagueSlug() {
    var el = document.getElementById("np-bootstrap");
    if (!el) return "";
    try {
      var d = JSON.parse(el.textContent || "{}");
      return typeof d.active_league_slug === "string" ? d.active_league_slug : "";
    } catch (_e) { return ""; }
  }

  function hasMod(e) { return !!(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey); }
  function isBlockedEvent(e) { return !!(e.defaultPrevented || e.button !== 0 || hasMod(e)); }

  function isExcludedPath(p) {
    return (
      p === "/switch-league" || p.indexOf("/switch-league/") === 0 ||
      p.indexOf("/refresh") === 0 || p === "/api" ||
      p.indexOf("/api/") === 0 || p.indexOf("/onboard") === 0
    );
  }

  function parseUrl(link) {
    var raw = link ? (link.getAttribute("href") || "").trim() : "";
    if (!raw || raw.charAt(0) === "#") return null;
    try {
      var u = new URL(link.href, window.location.href);
      if ((u.protocol !== "http:" && u.protocol !== "https:") || u.origin !== window.location.origin) return null;
      return u;
    } catch (_e) { return null; }
  }

  function isSwitchLink(link) {
    var u = parseUrl(link);
    return !!(u && (u.pathname === "/switch-league" || u.pathname.indexOf("/switch-league/") === 0));
  }

  function eligibleUrl(link) {
    if (!link || link.hasAttribute("download")) return null;
    var tgt = (link.getAttribute("target") || "").trim();
    if (tgt && tgt.toLowerCase() !== "_self") return null;
    var u = parseUrl(link);
    if (!u || isExcludedPath(u.pathname)) return null;
    var loc = window.location;
    if (u.pathname === loc.pathname && u.search === loc.search && (u.hash || u.href === loc.href)) return null;
    return u;
  }

  function clearHover() {
    if (hoverTimer !== null) { clearTimeout(hoverTimer); hoverTimer = null; }
    hoverLink = null;
  }

  function reset() {
    if (fallbackTimer !== null) { clearTimeout(fallbackTimer); fallbackTimer = null; }
    clearHover();
    var bar = document.getElementById("np-bar");
    if (bar) bar.classList.remove("np-active");
    if (pendingLink) { pendingLink.classList.remove("np-pending"); pendingLink = null; }
    var live = document.getElementById("np-live-status");
    if (live) live.textContent = "";
  }

  function clearPrefetchCache() { gen += 1; clearHover(); warmed.clear(); inFlight.clear(); }

  function start(link, url) {
    reset();
    var bar = document.getElementById("np-bar");
    if (bar) bar.classList.add("np-active");
    link.classList.add("np-pending");
    pendingLink = link;
    var live = document.getElementById("np-live-status");
    if (live) {
      var label = (link.textContent || "").replace(/\s+/g, " ").trim() || url.pathname;
      live.textContent = "Loading " + label + "\u2026";
    }
    fallbackTimer = setTimeout(reset, FALLBACK_MS);
  }

  function findLink(t) { return t && typeof t.closest === "function" ? t.closest("a[href]") : null; }
  function findPrefetchLink(t) { var a = findLink(t); return a && a.closest(SCOPE) ? a : null; }

  function prefetch(link) {
    var conn = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
    if (conn && conn.saveData === true) return;
    var url = eligibleUrl(link);
    if (!url) return;
    var key = leagueSlug() + ":" + url.pathname + url.search;
    if (inFlight.has(key)) return;
    var ts = warmed.get(key);
    if (ts && Date.now() - ts < TTL_MS) return;
    inFlight.add(key);
    var myGen = gen;
    fetch(url.href, {
      credentials: "same-origin",
      cache: "no-store",
      priority: "low",
      headers: { "X-SPP-Prefetch": "1" },
    }).then(function (r) {
      if (r && r.ok && myGen === gen) warmed.set(key, Date.now());
    }).catch(function () {}).finally(function () {
      if (myGen === gen) inFlight.delete(key);
    });
  }

  document.addEventListener("click", function (e) {
    if (isBlockedEvent(e)) return;
    var link = findLink(e.target);
    if (!link) return;
    if (isSwitchLink(link)) { clearPrefetchCache(); return; }
    var url = eligibleUrl(link);
    if (url) start(link, url);
  }, false);

  document.addEventListener("pointerenter", function (e) {
    if (e.pointerType === "touch" || hasMod(e)) return;
    var link = findPrefetchLink(e.target);
    if (!link || link === hoverLink) return;
    clearHover();
    hoverLink = link;
    hoverTimer = setTimeout(function () { hoverTimer = null; prefetch(link); }, HOVER_MS);
  }, true);

  document.addEventListener("pointerleave", function (e) {
    if (e.target === hoverLink) clearHover();
  }, true);

  document.addEventListener("pointerdown", function (e) {
    if (isBlockedEvent(e)) return;
    var link = findPrefetchLink(e.target);
    if (link) prefetch(link);
  }, false);

  document.addEventListener("focusin", function (e) {
    var link = findPrefetchLink(e.target);
    if (link) prefetch(link);
  });

  window.addEventListener("pageshow", reset);
  window.addEventListener("pagehide", reset);
  window.addEventListener("load", reset);
  window.NavProgress = { reset: reset, clearPrefetchCache: clearPrefetchCache };
})();
