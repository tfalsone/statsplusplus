/* /offseason in-place lazy phase switcher (#142 slice 4c-2). */
(function (root) {
  'use strict';
  const ERR_MSG = 'The request timed out or returned an error. You can retry or pick another offseason stage.';

  function init() {
    const stepper = document.querySelector('.phase-stepper');
    const bodyEl = document.getElementById('offseason-phase-body');
    if (!stepper || !bodyEl || stepper.dataset.offseasonTabsBound) return;
    stepper.dataset.offseasonTabsBound = '1';

    const steps = Array.from(stepper.querySelectorAll('.phase-step')), clearBtn = stepper.querySelector('.phase-clear');
    const hintEl = document.getElementById('offseason-phase-hint'), liveEl = document.getElementById('offseason-live-status');
    let getController = null, postInFlight = false, queued = null, reqSeq = 0;

    const announce = msg => { if (liveEl) { liveEl.textContent = ''; liveEl.textContent = String(msg || ''); } };
    const findBtn = phase => phase ? (steps.find(b => (b.getAttribute('data-phase') || '') === phase) || null) : clearBtn;
    const labelFor = (phase, btn) => { const t = btn || findBtn(phase); return (t && (t.getAttribute('data-phase-label') || t.textContent.trim())) || (phase || 'All panels'); };
    const clearSpring = rm => document.querySelectorAll('#spring, [data-offseason-spring]').forEach(el => { if (rm) el.remove(); else el.hidden = true; });

    function updateStepper(phase) {
      const idx = phase ? steps.findIndex(b => (b.getAttribute('data-phase') || '') === phase) : -1;
      steps.forEach((b, i) => {
        const cur = idx !== -1 && i === idx;
        b.classList.toggle('current', cur);
        b.classList.toggle('done', idx !== -1 && i < idx);
        b.setAttribute('aria-pressed', cur ? 'true' : 'false');
      });
      if (clearBtn) { clearBtn.classList.toggle('active', !phase); clearBtn.setAttribute('aria-pressed', !phase ? 'true' : 'false'); }
      if (!hintEl) return;
      if (!phase) { hintEl.textContent = 'Click where you are in the offseason to focus the page.'; return; }
      hintEl.textContent = '';
      const strong = document.createElement('strong');
      strong.textContent = labelFor(phase, idx !== -1 ? steps[idx] : clearBtn);
      hintEl.append(document.createTextNode('Focused on '), strong, document.createTextNode(' \u2014 click another stage to change, or \u201cAll\u201d.'));
    }

    function showError(phase, btn) {
      const label = labelFor(phase, btn), lt = root.LeagueTabs;
      bodyEl.setAttribute('aria-busy', 'false');
      if (lt && typeof lt.renderError === 'function') {
        lt.renderError(bodyEl, { label, message: ERR_MSG, panel: bodyEl, onRetry: () => switchPhase(phase, btn) });
      }
      announce('Failed to load ' + label + '.');
    }

    function fetchGet(phase, btn, seq) {
      const label = labelFor(phase, btn), controller = new AbortController();
      getController = controller;
      fetch('/api/offseason/phase/' + encodeURIComponent(phase || 'all'), { credentials: 'same-origin', signal: controller.signal })
        .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); })
        .then(html => {
          if (seq !== reqSeq || getController !== controller) return;
          getController = null; clearSpring(true); bodyEl.innerHTML = html; bodyEl.setAttribute('aria-busy', 'false');
          if (root.OffseasonPanels && typeof root.OffseasonPanels.bind === 'function') root.OffseasonPanels.bind(bodyEl);
          announce(label + ' loaded.');
        }).catch(err => {
          if (controller.signal.aborted || seq !== reqSeq || getController !== controller) return;
          getController = null;
          if (err && err.name === 'AbortError') return;
          showError(phase, btn);
        });
    }

    function flushQueue() {
      postInFlight = false;
      if (!queued) return false;
      const next = queued; queued = null; runPost(next.phase, next.btn, next.seq); return true;
    }

    function runPost(phase, btn, seq) {
      postInFlight = true;
      fetch('/api/set-offseason-phase', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phase }), credentials: 'same-origin',
      }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(d => {
          if (flushQueue() || seq !== reqSeq) return;
          if (!d || d.ok !== true) throw new Error((d && d.error) || 'Could not set phase');
          if (phase === 'spring') { root.location.reload(); return; }
          fetchGet(phase, btn, seq);
        }).catch(() => { if (!flushQueue() && seq === reqSeq) showError(phase, btn); });
    }

    function switchPhase(rawPhase, triggerBtn) {
      const phase = String(rawPhase || '').trim().toLowerCase();
      const btn = triggerBtn || findBtn(phase), label = labelFor(phase, btn), lt = root.LeagueTabs, seq = ++reqSeq;
      if (getController) { getController.abort(); getController = null; }
      updateStepper(phase); announce('Loading ' + label + '\u2026'); bodyEl.setAttribute('aria-busy', 'true');
      if (phase !== 'spring') {
        clearSpring(false);
        bodyEl.innerHTML = lt && typeof lt.renderSkeleton === 'function' ? lt.renderSkeleton({ rows: 5 }) : '';
      }
      if (postInFlight) { queued = { phase, btn, seq }; return; }
      runPost(phase, btn, seq);
    }

    stepper.querySelectorAll('.phase-step, .phase-clear').forEach(btn => btn.addEventListener('click', () => switchPhase(btn.getAttribute('data-phase'), btn)));
  }
  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  }
})(typeof window !== 'undefined' ? window : globalThis);
