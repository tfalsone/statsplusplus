/* The player page's one-line Statcast teaser (#145). Fills #sc-teaser from /api/player/<pid>/batted-balls?brief=1 (the headline only) and shows
 * it when the route has something; otherwise it stays hidden with no message. textContent only; the endpoint comes from data-endpoint. */
(function () {
  'use strict';
  var root = document.getElementById('sc-teaser');
  if (!root) { return; }
  /* the panel holds its height while the reply is on its way (so Percentile Rankings below does not jump) and gives it back when there is nothing */
  function gone() { root.hidden = true; root.classList.remove('sc-wait'); root.removeAttribute('aria-busy'); }
  fetch(root.getAttribute('data-endpoint'), { headers: { Accept: 'application/json' } })
    .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
    .then(function (d) {
      if (!d || !d.show) { return gone(); }       /* the tab's own gate is any batted-ball row; the route says there is none to show */
      var pit = d.side === 'pitcher';
      if (d.state === 'ok') {
        var q = d.headline.quality ? ', ' + d.headline.quality.toLowerCase() : '';
        root.querySelector('[data-t="what"]').textContent = d.headline.type + q;
      } else {                                     /* under 50 batted balls: the tab says "so far", and so does the teaser */
        root.querySelector('[data-t="what"]').textContent = 'Too few batted balls ' + (pit ? 'allowed ' : '') + 'for a read yet';
      }
      root.querySelector('[data-t="n"]').textContent = d.bip + ' batted balls' + (pit ? ' allowed' : '');
      root.classList.remove('sc-wait');
      root.removeAttribute('aria-busy');
    })
    .catch(gone);
}());
