// Diagnostic only. Session announcement requires explicit root exam-loaded mode.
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
    // These unprefixed names are defined by the SDK's outgoing protocol.
    // A name match alone cannot authenticate the sender or direction.
    const sdkNames = new Set(['platformInit', 'sessionSetup', 'launchCamera',
      'questionLoaded', 'clearExamBrowserHistory', 'examSubmit', 'examLoaded', 'examClosed']);
    const validName = name => typeof name === 'string' && name.length <= 120 &&
      (/^honorlock[:._-][A-Za-z0-9:._-]+$/i.test(name) || sdkNames.has(name));
    const fieldSchema = data => Object.keys(data).slice(0, 16)
      .filter(key => /^[A-Za-z_][A-Za-z0-9_]{0,47}$/.test(key))
      .map(key => ({name: key, type: data[key] === null ? 'null' :
        Array.isArray(data[key]) ? 'array' : typeof data[key]}));
    let count = 0;
    const last = new Map();
    const report = (event, initialized, details = {}) => {
      try {
        const now = Date.now();
        if (count >= 120 || now - (last.get(event + (details.message_name || '')) || 0) < 10000) return;
        count++; last.set(event + (details.message_name || ''), now);
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 2000);
        fetch(endpoint, {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({event, ...details, ...(typeof initialized === 'boolean' ? {initialized} : {})}), signal: controller.signal
        }).catch(() => {}).finally(() => clearTimeout(timeout));
      } catch (_) { /* Diagnostics must never affect the editor. */ }
    };
    window.addEventListener('message', event => {
      try {
        if (event.source !== window || event.origin !== window.location.origin) return;
        const data = event.data;
        if (!data || typeof data !== 'object' || Array.isArray(data)) return;
        const name = validName(data.message) ? data.message : validName(data.type) ? data.type : null;
        if (!name) return;
        report('honorlock_message', undefined, {
          message_name: name,
          protocol: sdkNames.has(name) ? 'sdk_outbound_name' : 'honorlock_prefixed_name',
          fields: fieldSchema(data)
        });
      } catch (_) {}
    });
    report('probe_loaded');
    // Root-gated diagnostics; only exam-loaded mode announces this exam page.
    const initializeSDK = mode => {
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
            return;
          }
          if (mode === 'exam-loaded') {
            try {
              sdk.onExamLoaded(() => report('sdk_exam_loaded_callback', sdk.isInitialized));
              report('sdk_exam_loaded_requested', sdk.isInitialized);
              sdk.examLoaded();
            } catch (_) { report('sdk_exam_loaded_failed', sdk.isInitialized); }
          }
        } catch (_) { report('sdk_probe_failed'); }
      }).catch(() => report('sdk_load_failed'));
    };
    // A missing/old endpoint, timeout, or malformed response leaves us passive.
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 2000);
    fetch(configUrl, {credentials: 'same-origin', cache: 'no-store', signal: controller.signal})
      .then(response => response.ok ? response.json() : null)
      .then(config => { if (config && config.initialize === true) initializeSDK(config.mode); })
      .catch(() => {})
      .finally(() => clearTimeout(timeout));
  } catch (_) {}
})();
