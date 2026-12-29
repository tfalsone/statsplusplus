/* Season stepper for the league Advanced tab (#145). Reads the seasons from the #advs-seasons data island, asks
   /api/league/advanced for one season at a time and hands the reply to the chart (window.AdvChart.apply, defined by league.html).
   Only the chart and this bar change; the tab, its filters and the page scroll stay. The newest request wins; a failed one
   leaves the shown season as it was and offers Try again. */
(function () {
  'use strict';
  var bar = document.getElementById('adv-season-bar');
  var island = document.getElementById('advs-seasons');
  if (!bar || !island) return;
  var info;
  try { info = JSON.parse(island.textContent); } catch (e) { return; }
  var seasons = info.seasons || [];                       // newest first
  var shown = info.season;                                // the season on the chart now
  var prev = document.getElementById('advs-prev'), next = document.getElementById('advs-next');
  var yearEl = document.getElementById('advs-year'), status = document.getElementById('advs-status');
  var noteEl = document.getElementById('advs-note');
  var baseNote = noteEl.textContent;
  var ticket = 0;

  function setButtons(busy) {
    var i = seasons.indexOf(shown);
    prev.disabled = busy || i < 0 || i >= seasons.length - 1;     // earlier = further down the list
    next.disabled = busy || i <= 0;
  }
  function say(text, retryFor) {
    status.textContent = text || '';
    status.hidden = !text;
    if (retryFor != null) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'advs-retry'; b.textContent = 'Try again';
      b.addEventListener('click', function () { go(retryFor); });
      status.appendChild(b);
      b.focus();
    }
  }
  function go(season) {
    var mine = ++ticket;
    bar.setAttribute('aria-busy', 'true');
    setButtons(true);
    say('Loading ' + season + '\u2026');
    fetch(bar.dataset.endpoint + '?season=' + encodeURIComponent(season), { headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (data) {
        if (mine !== ticket) return;
        shown = season;
        yearEl.textContent = season;
        window.AdvChart.apply(data);
        noteEl.textContent = data.stats_season ? baseNote
          : baseNote + ' No stat line for ' + season + ' in this league, so only the batted-ball metrics are shown.';
        say('');
      })
      .catch(function () {
        if (mine !== ticket) return;
        say('Could not load ' + season + '. The chart still shows ' + shown + '.', season);
      })
      .then(function () {
        if (mine !== ticket) return;
        bar.removeAttribute('aria-busy');
        setButtons(false);
      });
  }
  prev.addEventListener('click', function () { var i = seasons.indexOf(shown); if (i >= 0 && i < seasons.length - 1) go(seasons[i + 1]); });
  next.addEventListener('click', function () { var i = seasons.indexOf(shown); if (i > 0) go(seasons[i - 1]); });
  setButtons(false);
})();
