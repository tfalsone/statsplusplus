/* The player page's one Statcast line (#145). Fills #sc-line, the last row of the season's Stats panel, from /api/player/<pid>/batted-balls?brief=1
 * (the headline and, for a hitter, the words of the results verdict; no ball is read). The row holds its height while the reply is on its way and keeps
 * that height when the words arrive (so nothing below moves); when there is nothing to show (an empty, so-far or failed reply) it is removed from the
 * page, no message. textContent only; the endpoint comes from data-endpoint. */
(function () {
  'use strict';
  var root = document.getElementById('sc-line');
  if (!root) { return; }
  var held = root.getBoundingClientRect().height;
  function gone() { root.remove(); }
  function put(key, text) {
    var e = root.querySelector('[data-t="' + key + '"]');
    if (!e) { return; }
    if (text) { e.textContent = text; e.hidden = false; } else { e.hidden = true; }
  }
  fetch(root.getAttribute('data-endpoint'), { headers: { Accept: 'application/json' } })
    .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
    .then(function (d) {
      if (!d || !d.show || d.state !== 'ok' || !d.headline) { return gone(); }
      put('type', d.headline.type);
      put('q', d.headline.quality);
      if (d.headline.quality) { root.querySelector('[data-t="q"]').style.setProperty('--t', String(d.headline.tone / 100)); }
      put('chip', d.results && d.results.word);
      root.style.minHeight = held + 'px';           /* the placeholder's height, so a shorter reply leaves what is below where it was */
      root.classList.remove('sc-wait');
      root.removeAttribute('aria-busy');
    })
    .catch(gone);
}());
