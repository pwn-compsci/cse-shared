// Observation only. Never authorizes access or changes Honorlock session state.
(() => {
  'use strict';
  try {
    if (window.__cseHonorlockProbe) return;
    window.__cseHonorlockProbe = true;
    const script = document.currentScript;
    if (!script || !script.src) return;
    const endpoint = new URL('../exam_api/honorlock-observation', script.src);
    const allowed = new Set([
      'honorlock:instructions:launchProctoring',
      'honorlock:extension:installedSuccessfully',
      'honorlock:extension:sessionSetupSuccess',
      'honorlock:extension:sessionSetupError',
      'honorlock:extension:beginExam',
      'honorlock:extension:contentScriptInjected',
      'honorlock:extension:removed', 'honorlock:extension:offline',
      'honorlock:extension:installed', 'honorlock:exam:loaded'
    ]);
    let count = 0;
    const last = new Map();
    const report = event => {
      try {
        const now = Date.now();
        if (count >= 24 || now - (last.get(event) || 0) < 10000) return;
        count++; last.set(event, now);
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 2000);
        fetch(endpoint, {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({event}), signal: controller.signal
        }).catch(() => {}).finally(() => clearTimeout(timeout));
      } catch (_) { /* Diagnostics must never affect the editor. */ }
    };
    window.addEventListener('message', event => {
      try {
        if (event.source !== window || event.origin !== window.location.origin) return;
        if (event.data && allowed.has(event.data.message)) report(event.data.message);
      } catch (_) {}
    });
    report('probe_loaded');
    // Deliberately do NOT initialize the SDK. Its default installed callback
    // reloads the page. Passive messages are untrusted observations, not proof.
  } catch (_) {}
})();
