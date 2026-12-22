// Exercise the injected script without Honorlock, DOM changes, or navigation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
(async () => {
  for (const variant of ['common', 'exam_common']) {
    const source = fs.readFileSync(`${variant}/web/js/honorlock-probe.js`, 'utf8');
    const reports = [];
    const listeners = {};
    const window = {location: {origin: 'https://pwn.college', href: 'https://pwn.college/'}};
    const context = {
      window, document: {currentScript: {src: 'https://pwn.college/js/honorlock-probe.js'}},
      URL, Date, Map, Set, AbortController, setTimeout, clearTimeout,
      fetch: (url, options) => { if (String(url).endsWith('honorlock-probe-config')) return Promise.resolve({ok: true, json: async () => ({initialize: false})}); reports.push({url: String(url), options}); return Promise.resolve({status: 204}); }
    };
    window.addEventListener = (name, callback) => { listeners[name] = callback; };
    vm.runInNewContext(source, context);
    assert.equal(reports.length, 1);
    assert.equal(JSON.parse(reports[0].options.body).event, 'probe_loaded');
    assert.equal(reports[0].url, 'https://pwn.college/exam_api/honorlock-observation');
    vm.runInNewContext(source, context);
    assert.equal(reports.length, 1, 'duplicate injection is harmless');
    listeners.message({source: window, origin: 'https://other.example', data: {message: 'honorlock:extension:offline'}});
    assert.equal(reports.length, 1);
    listeners.message({source: window, origin: window.location.origin, data: null});
    listeners.message({source: window, origin: window.location.origin, data: {message: 'honorlock:extension:offline', secret: 'never log'}});
    assert.equal(reports.length, 2);
    assert.equal(reports[1].options.body.includes('never log'), false);
    listeners.message({source: window, origin: window.location.origin, data: {
      type: 'honorlock:session:previouslyUnknown', session_id: 'DO-NOT-LOG', state: {token: 'DO-NOT-LOG'}
    }});
    const observation = JSON.parse(reports[2].options.body);
    assert.equal(observation.message_name, 'honorlock:session:previouslyUnknown');
    assert.equal(observation.event, 'honorlock_message');
    assert.equal(reports[2].options.body.includes('DO-NOT-LOG'), false);
    assert.deepEqual(observation.fields.find(field => field.name === 'session_id'), {name: 'session_id', type: 'string'});

    // Missing extension and failed logging do not cause a navigation or throw.
    context.fetch = () => Promise.reject(new Error('offline'));
    listeners.message({source: window, origin: window.location.origin, data: {message: 'honorlock:extension:removed'}});
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(window.location, {origin: 'https://pwn.college', href: 'https://pwn.college/'});
  }
  for (const variant of ['common', 'exam_common']) {
    for (const mode of ['observe', 'exam-loaded', 'unknown', undefined]) {
    for (const succeeds of [false, true]) {
      const reports = [];
      let calls = 0;
      let loaded = 0;
      let registered = false;
      class Honorlock {
        constructor() { this.isInitialized = false; }
        onExamLoaded() { registered = true; }
        examLoaded() { assert.ok(registered); assert.ok(this.isInitialized); loaded++; }
        onExtensionOffline() {}
        onExtensionRemoved() {}
        onExtensionVerified() {}
        async init() { calls++; if (!succeeds) throw Error('absent'); this.isInitialized = true; }
      }
      const window = {location: {origin: 'https://pwn.college', href: 'https://pwn.college/?honorlock_probe=init'}, addEventListener() {}};
      const source = fs.readFileSync(`${variant}/web/js/honorlock-probe.js`, 'utf8').replace('import(sdkUrl.href)', 'loadSDK(sdkUrl.href)');
      vm.runInNewContext(source, {
        window, document: {currentScript: {src: 'https://pwn.college/js/honorlock-probe.js'}},
        URL, Date, Map, Set, AbortController, setTimeout, clearTimeout,
        loadSDK: async url => { assert.ok(url.endsWith('/vendor/honorlock-probe-1.5.2.js')); return {Honorlock}; },
        fetch: (url, options) => { if (String(url).endsWith('honorlock-probe-config')) return Promise.resolve({ok: true, json: async () => ({initialize: true, mode})}); reports.push(JSON.parse(options.body)); return Promise.resolve({status: 204}); }
      });
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(calls, 1);
      assert.equal(loaded, succeeds && mode === 'exam-loaded' ? 1 : 0);
      assert.ok(reports.some(r => r.event === (succeeds ? 'sdk_init_succeeded' : 'sdk_init_failed') && r.initialized === succeeds));
    }
    }
    const vendor = fs.readFileSync(`${variant}/web/js/vendor/honorlock-probe-1.5.2.js`, 'utf8');
    assert.equal(vendor.includes('window.location.reload()'), false);
    assert.equal(vendor.includes('globalThis.Honorlock ='), false);
  }
  console.log('Passive and opt-in SDK probe browser checks passed (both templates).');
})().catch(error => { console.error(error); process.exitCode = 1; });
