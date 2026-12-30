/* Season stepper for the league Advanced tab (#145). Initialized via window.AdvSeason.init(data) when /api/league/scatter loads, asks
   /api/league/advanced for one season at a time and hands the reply to the chart (window.AdvChart.apply, defined by league.html).
   Only the chart and this bar change; the tab, its filters and the page scroll stay. The newest request wins; a failed one
   leaves the shown season as it was and offers Try again.

   Focus: the buttons use aria-disabled (never disabled) so the pressed one keeps focus while a season loads; after the reply focus
   is put back on the pressed button, or on the other one when the pressed one is now at the end of the list; Try again hands focus
   back the same way. The season now on the chart is spoken through #advs-live ("Showing 2033 batted-ball season"). */
(function () {
  'use strict';
  var bar = document.getElementById('adv-season-bar');
  if (!bar) return;
  var seasons = [];                                       // newest first
  var shown = null;                                       // the season on the chart now
  var prev = document.getElementById('advs-prev'), next = document.getElementById('advs-next');
  var yearEl = document.getElementById('advs-year'), status = document.getElementById('advs-status');
  var noteEl = document.getElementById('advs-note'), infoEl = document.getElementById('advs-info');
  var live = document.getElementById('advs-live');
  var ticket = 0, busy = false;
  yearEl.tabIndex = -1;

  function atEnd(btn) {
    var i = seasons.indexOf(shown);
    return btn === prev ? (i < 0 || i >= seasons.length - 1) : (i <= 0);   // earlier = further down the list
  }
  function setButtons() {
    [prev, next].forEach(function (b) { b.setAttribute('aria-disabled', (busy || atEnd(b)) ? 'true' : 'false'); });
  }
  function show(data) {
    noteEl.hidden = !seasons.length || shown === seasons[0]; // the note only matters when a past season is on the chart
    var bits = [];
    if (data && !data.stats_season) bits.push('No stat line for ' + shown + ' in this league, so only the batted-ball metrics are shown.');
    if (data && data.bb && !data.bb.has_data) bits.push('No batted-ball data for ' + shown + ' yet, so only the stat metrics are shown.');
    infoEl.textContent = bits.join(' ');
    infoEl.hidden = !bits.length;
  }
  function say(text, retry) {
    status.textContent = text || '';
    status.hidden = !text;
    if (retry) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'advs-retry'; b.textContent = 'Try again';
      b.addEventListener('click', function () { go(retry.season, retry.btn); });
      status.appendChild(b);
    }
  }
  function refocus(btn) {
    var target = atEnd(btn) ? (btn === prev ? next : prev) : btn;
    if (target.getAttribute('aria-disabled') === 'true') target = yearEl;
    target.focus();
  }
  function go(season, btn) {
    var mine = ++ticket;
    var hadFocus = btn === document.activeElement || (status.contains(document.activeElement));
    busy = true;
    bar.setAttribute('aria-busy', 'true');
    setButtons();
    say('Loading ' + season + '\u2026');
    fetch(bar.dataset.endpoint + '?season=' + encodeURIComponent(season), { headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (data) {
        if (mine !== ticket) return;
        shown = season;
        yearEl.textContent = season;
        window.AdvChart.apply(data);
        show(data);
        say('');
        live.textContent = 'Showing ' + season + ' batted-ball season';
      })
      .catch(function () {
        if (mine !== ticket) return;
        say('Could not load ' + season + '. The chart still shows ' + shown + '.', { season: season, btn: btn });
      })
      .then(function () {
        if (mine !== ticket) return;
        busy = false;
        bar.removeAttribute('aria-busy');
        setButtons();
        var retry = status.querySelector('.advs-retry');
        if (retry) { if (hadFocus) retry.focus(); }       // a failed step: focus goes to Try again
        else if (hadFocus) refocus(btn);                  // a good one: back on the button (or the other, at the end of the list)
      });
  }
  function press(btn, step) {
    if (busy || atEnd(btn)) return;
    var i = seasons.indexOf(shown);
    if (i >= 0 && seasons[i + step] != null) go(seasons[i + step], btn);
  }
  function cancel() {
    ticket++; busy = false;
    bar.removeAttribute('aria-busy');
    say('');
    bar.hidden = true;
    setButtons();
  }
  function init(data) {
    cancel();
    var bb = data && data.bb;
    seasons = (bb && Array.isArray(bb.seasons)) ? bb.seasons.slice() : [];
    shown = (bb && bb.season != null) ? bb.season : (seasons.length ? seasons[0] : null);
    yearEl.textContent = shown != null ? String(shown) : '';
    live.textContent = '';
    bar.hidden = seasons.length < 2;
    if (seasons.length >= 2) show(data || { stats_season: true });
    else { noteEl.hidden = true; infoEl.hidden = true; infoEl.textContent = ''; }
    setButtons();
  }
  prev.addEventListener('click', function () { press(prev, 1); });
  next.addEventListener('click', function () { press(next, -1); });
  window.AdvSeason = { init: init, cancel: cancel };
  if (window.AdvChart && window.AdvChart.loaded) init(window.AdvChart.data);
})();
