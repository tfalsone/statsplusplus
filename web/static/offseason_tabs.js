/* /offseason in-place lazy phase switcher (#142 slice 4c-2). */
(function (root) {
  'use strict';
  const ERR_MSG = 'The request timed out or returned an error. You can retry or pick another offseason stage.';

  function init() {
    const stepper = document.querySelector('.phase-stepper');
    const bodyEl = document.getElementById('offseason-phase-body');
    if (!stepper || !bodyEl || stepper.dataset.offseasonTabsBound) return;
    stepper.dataset.offseasonTabsBound = '1';

    const steps = Array.from(stepper.querySelectorAll('.phase-step'));
    const clearBtn = stepper.querySelector('.phase-clear');
    const hintEl = document.getElementById('offseason-phase-hint');
    const liveEl = document.getElementById('offseason-live-status');
    let activeController = null, reqSeq = 0;

    const announce = msg => { if (liveEl) { liveEl.textContent = ''; liveEl.textContent = String(msg || ''); } };
    const findButton = phase => phase ? (steps.find(b => (b.getAttribute('data-phase') || '') === phase) || null) : clearBtn;
    const labelFor = (phase, btn) => {
      const t = btn || findButton(phase);
      return (t && (t.getAttribute('data-phase-label') || t.textContent.trim())) || (phase || 'All panels');
    };
    const clearSpring = rm => document.querySelectorAll('#spring, [data-offseason-spring]').forEach(el => { if (rm) el.remove(); else el.hidden = true; });

    function updateHint(phase, btn) {
      if (!hintEl) return;
      if (!phase) { hintEl.textContent = 'Click where you are in the offseason to focus the page.'; return; }
      hintEl.textContent = '';
      const strong = document.createElement('strong');
      strong.textContent = labelFor(phase, btn);
      hintEl.append(document.createTextNode('Focused on '), strong, document.createTextNode(' \u2014 click another stage to change, or \u201cAll\u201d.'));
    }

    function updateStepper(phase) {
      const idx = phase ? steps.findIndex(b => (b.getAttribute('data-phase') || '') === phase) : -1;
      steps.forEach((b, i) => {
        const isCur = idx !== -1 && i === idx;
        b.classList.toggle('current', isCur);
        b.classList.toggle('done', idx !== -1 && i < idx);
        b.setAttribute('aria-pressed', isCur ? 'true' : 'false');
      });
      if (clearBtn) { clearBtn.classList.toggle('active', !phase); clearBtn.setAttribute('aria-pressed', !phase ? 'true' : 'false'); }
      updateHint(phase, idx !== -1 ? steps[idx] : clearBtn);
    }

    function switchPhase(rawPhase, triggerBtn) {
      const phase = String(rawPhase || '').trim().toLowerCase();
      const btn = triggerBtn || findButton(phase), label = labelFor(phase, btn), lt = root.LeagueTabs;
      if (activeController) { activeController.abort(); activeController = null; }
      const controller = new AbortController();
      activeController = controller;
      const mySeq = ++reqSeq;
      const isCurrent = () => reqSeq === mySeq && activeController === controller;

      updateStepper(phase);
      announce('Loading ' + label + '\u2026');
      bodyEl.setAttribute('aria-busy', 'true');
      if (phase !== 'spring') {
        clearSpring(false);
        bodyEl.innerHTML = lt && typeof lt.renderSkeleton === 'function' ? lt.renderSkeleton({ rows: 5 }) : '';
      }

      fetch('/api/set-offseason-phase', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phase }), credentials: 'same-origin', signal: controller.signal,
      }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(d => {
          if (!isCurrent()) return null;
          if (!d || d.ok !== true) throw new Error((d && d.error) || 'Could not set phase');
          if (phase === 'spring') { activeController = null; root.location.reload(); return null; }
          return fetch('/api/offseason/phase/' + encodeURIComponent(phase || 'all'), {
            credentials: 'same-origin', signal: controller.signal,
          }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); });
        }).then(html => {
          if (html == null || !isCurrent()) return;
          clearSpring(true);
          bodyEl.innerHTML = html;
          bodyEl.setAttribute('aria-busy', 'false');
          if (root.OffseasonPanels && typeof root.OffseasonPanels.bind === 'function') root.OffseasonPanels.bind(bodyEl);
          if (typeof root.initSort === 'function') bodyEl.querySelectorAll('table.sortable').forEach(t => root.initSort(t));
          activeController = null;
          announce(label + ' loaded.');
        }).catch(err => {
          if (controller.signal.aborted || !isCurrent()) return;
          activeController = null;
          if (err && err.name === 'AbortError') return;
          bodyEl.setAttribute('aria-busy', 'false');
          if (lt && typeof lt.renderError === 'function') {
            lt.renderError(bodyEl, { label, message: ERR_MSG, panel: bodyEl, onRetry: () => switchPhase(phase, btn) });
          }
          announce('Failed to load ' + label + '.');
        });
    }

    stepper.querySelectorAll('.phase-step, .phase-clear').forEach(btn => {
      btn.addEventListener('click', () => switchPhase(btn.getAttribute('data-phase'), btn));
    });
  }

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  }
})(typeof window !== 'undefined' ? window : globalThis);
