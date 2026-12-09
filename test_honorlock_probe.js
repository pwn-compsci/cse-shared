// Exercise the injected script without Honorlock, DOM changes, or navigation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
(async () => {
  for (const variant of ['common', 'exam_common']) {
    const source = fs.readFileSync(`${variant}/web/js/honorlock-probe.js`, 'utf8');
    const reports = [];
    const listeners = {};
    const window = {location: {origin: 'https://pwn.college'}};
    const context = {
      window, document: {currentScript: {src: 'https://pwn.college/js/honorlock-probe.js'}},
      URL, Date, Map, Set, AbortController, setTimeout, clearTimeout,
      fetch: (url, options) => { reports.push({url: String(url), options}); return Promise.resolve({status: 204}); }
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
    assert.equal(reports[1].options.body.includes('secret'), false);
    // Missing extension and failed logging do not cause a navigation or throw.
    context.fetch = () => Promise.reject(new Error('offline'));
    listeners.message({source: window, origin: window.location.origin, data: {message: 'honorlock:extension:removed'}});
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(window.location, {origin: 'https://pwn.college'});
  }
  console.log('Passive probe browser checks passed (both templates).');
})().catch(error => { console.error(error); process.exitCode = 1; });
