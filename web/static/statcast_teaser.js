/* The player page's one-line Statcast teaser (#145). Fills #sc-teaser from /api/player/<pid>/batted-balls?brief=1 (the headline only) and shows
 * it when the route has something; otherwise it stays hidden with no message. textContent only; the endpoint comes from data-endpoint. */
(function () {
  'use strict';
  var root = document.getElementById('sc-teaser');
  if (!root) { return; }
  fetch(root.getAttribute('data-endpoint'), { headers: { Accept: 'application/json' } })
    .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
    .then(function (d) {
      if (!d || !d.show || d.state !== 'ok') { return; }
      var q = d.headline.quality ? ', ' + d.headline.quality.toLowerCase() : '';
      root.querySelector('[data-t="what"]').textContent = d.headline.type + q;
      root.querySelector('[data-t="n"]').textContent = d.bip + ' batted balls' + (d.side === 'pitcher' ? ' allowed' : '');
      root.hidden = false;
    })
    .catch(function () { /* the teaser stays hidden: the Statcast tab is one click away in the tab bar */ });
}());
