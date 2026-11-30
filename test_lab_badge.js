const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

test("lab badge displays identity, moves, and stays inside the editor", async () => {
  const handlers = {};
  const storage = new Map();
  const badge = {
    style: {}, offsetWidth: 160, offsetHeight: 25,
    addEventListener(type, fn) { handlers[type] = fn; },
    setPointerCapture(id) { assert.equal(id, 1); },
  };
  const document = {
    currentScript: { src: "https://workspace.example/session/8080/cse240-lab/badge.js" },
    body: { append: (element) => assert.equal(element, badge) },
    querySelector: () => null,
    createElement: () => badge,
  };
  const context = {
    document, URL, innerWidth: 320, innerHeight: 200,
    window: { addEventListener(type, fn) { handlers[type] = fn; } },
    localStorage: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) },
    fetch(url) {
      assert.equal(url.pathname, "/session/8080/cse240-lab/identity.json");
      return Promise.resolve({ ok: true, json: () => ({ challenge: "lab-02", displayName: "Example User", pwnId: "42" }) });
    },
  };
  vm.runInNewContext(fs.readFileSync(__dirname + "/common/lab-web/badge.js", "utf8"), context);
  await new Promise(setImmediate);
  assert.equal(badge.textContent, "Class Lab 02 · Example User · pwn.college #42");
  assert.equal(badge.style.left, "6px");
  assert.equal(badge.style.top, "6px");
  handlers.pointerdown({ isPrimary: true, button: 0, pointerId: 1, clientX: 10, clientY: 10 });
  handlers.pointermove({ pointerId: 1, clientX: 400, clientY: 400 });
  handlers.pointerup({ pointerId: 1 });
  assert.equal(badge.style.left, "160px");
  assert.equal(badge.style.top, "175px");
  assert.deepEqual(JSON.parse(storage.get("cse240-lab-badge-position")), { x: 160, y: 175 });
  handlers.keydown({ key: "Home", preventDefault() {} });
  assert.equal(badge.style.left, "6px");
  assert.equal(badge.style.top, "6px");
});
