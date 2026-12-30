/* The player page's one Statcast line (#145). Fills #sc-line, the last row of the season's Stats panel, from /api/player/<pid>/batted-balls?brief=1
 * (the headline and, for a hitter, the words of the results verdict; no ball is read). The row's height is held by its invisible sizer (see
 * _statcast_line.html), so nothing below it moves when the words arrive. When there is nothing to show (an empty, so-far or failed reply, or no reply
 * within 4 s) the row is removed from the page, no message. textContent only; the endpoint comes from data-endpoint. */
(function () {
  'use strict';
  var root = document.getElementById('sc-line');
  if (!root) { return; }
  var live = root.querySelector('.sc-line-live');
  var control = new AbortController();
  var timer = setTimeout(function () { control.abort(); }, 4000);
  function gone() { clearTimeout(timer); root.remove(); }
  function put(key, text) {
    var e = live.querySelector('[data-t="' + key + '"]');
    if (!e) { return; }
    if (text) { e.textContent = text; e.hidden = false; } else { e.hidden = true; }
  }
  fetch(root.getAttribute('data-endpoint'), { headers: { Accept: 'application/json' }, signal: control.signal })
    .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
    .then(function (d) {
      if (!d || !d.show || d.state !== 'ok' || !d.headline) { return gone(); }
      clearTimeout(timer);
      put('type', d.headline.type);
      put('q', d.headline.quality);
      if (d.headline.quality) { live.querySelector('[data-t="q"]').style.setProperty('--t', String(d.headline.tone / 100)); }
      put('chip', d.results && d.results.word);
      root.classList.remove('sc-wait');
      root.removeAttribute('aria-busy');
    })
    .catch(gone);
}());
