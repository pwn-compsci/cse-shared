// Observation only. Never authorizes access or changes Honorlock session state.
(() => {
  'use strict';
  try {
    if (window.__cseHonorlockProbe) return;
    window.__cseHonorlockProbe = true;
    const script = document.currentScript;
    if (!script || !script.src) return;
    const sdkUrl = new URL('vendor/honorlock-probe-1.5.2.js', script.src);
    const configUrl = new URL('../exam_api/honorlock-probe-config', script.src);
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
    const report = (event, initialized) => {
      try {
        const now = Date.now();
        if (count >= 24 || now - (last.get(event) || 0) < 10000) return;
        count++; last.set(event, now);
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 2000);
        fetch(endpoint, {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({event, ...(typeof initialized === 'boolean' ? {initialized} : {})}), signal: controller.signal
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
    // Explicit per-page opt-in; never changes exam access or session lifecycle.
    const initializeSDK = () => {
      report('sdk_load_started');
      import(sdkUrl.href).then(async ({Honorlock}) => {
        try {
          const sdk = new Honorlock();
          sdk.onExtensionOffline(() => report('sdk_extension_offline', sdk.isInitialized));
          sdk.onExtensionRemoved(() => report('sdk_extension_removed', sdk.isInitialized));
          sdk.onExtensionVerified(() => report('sdk_extension_verified', sdk.isInitialized));
          report('sdk_init_started', sdk.isInitialized);
          try {
            await sdk.init();
            report('sdk_init_succeeded', sdk.isInitialized);
          } catch (_) {
            report('sdk_init_failed', sdk.isInitialized);
          }
        } catch (_) { report('sdk_probe_failed'); }
      }).catch(() => report('sdk_load_failed'));
    };
    // A missing/old endpoint, timeout, or malformed response leaves us passive.
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 2000);
    fetch(configUrl, {credentials: 'same-origin', cache: 'no-store', signal: controller.signal})
      .then(response => response.ok ? response.json() : null)
      .then(config => { if (config && config.initialize === true) initializeSDK(); })
      .catch(() => {})
      .finally(() => clearTimeout(timeout));
  } catch (_) {}
})();
