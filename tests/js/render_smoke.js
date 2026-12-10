// Runs app/static/app.js in Node with a minimal fake DOM and renders real /api/plan responses.
// Any ReferenceError / TypeError in the page code (e.g. a variable removed in a refactor) fails the run.
//   node tests/js/render_smoke.js <app.js> <responses.json>
// responses.json: {"meta": {...}, "accounts": [...], "plans": [<api/plan response>, ...]}
"use strict";
const fs = require("fs");
const vm = require("vm");

const [appPath, responsesPath] = process.argv.slice(2);
const responses = JSON.parse(fs.readFileSync(responsesPath, "utf8"));

// A fake element: any property read returns another fake (callable, iterable as empty), so method calls
// (append, setAttribute, addEventListener, ...) and child lists never throw; written properties are kept.
function fakeElement() {
  const store = { value: "", dataset: {}, style: {}, classList: { add() {}, remove() {}, toggle() {} } };
  const self = new Proxy(function () {}, {
    apply() { return self; },
    get(_t, key) {
      if (key in store) return store[key];
      if (key === Symbol.iterator) return function* () {};
      if (key === Symbol.toPrimitive) return () => 0;
      if (key === "then") return undefined; // not a promise
      if (key === "getBoundingClientRect") return () => ({ left: 0, top: 0, width: 800, height: 400 });
      if (key === "offsetWidth" || key === "offsetHeight" || key === "length") return 0;
      return (store[key] = fakeElement());
    },
    set(_t, key, value) { store[key] = value; return true; },
  });
  return self;
}

const elements = new Map();
const errors = [];
const documentMethods = {
  getElementById(id) { if (!elements.has(id)) elements.set(id, fakeElement()); return elements.get(id); },
  querySelectorAll: () => [],
};
// Any other document method (createElement, createElementNS, createTextNode, ...) returns a fake element.
const document = new Proxy(documentMethods, {
  get: (t, key) => (key in t ? t[key] : () => fakeElement()),
});
let currentPlan = responses.plans[0];
function fetch(url) {
  const body = url.startsWith("/api/meta") ? responses.meta
    : url.startsWith("/api/accounts") ? responses.accounts
    : currentPlan;
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
}
const context = vm.createContext({
  document, fetch, console,
  window: { print() {} },
  localStorage: { getItem: () => null, setItem() {} },
  setTimeout, clearTimeout, Math, Number, String, Object, Array, JSON, Promise, Intl,
});

process.on("unhandledRejection", (e) => { errors.push(`unhandled: ${e && e.stack || e}`); });

(async () => {
  vm.runInContext(fs.readFileSync(appPath, "utf8"), context, { filename: appPath });
  await new Promise((r) => setTimeout(r, 50)); // let init() and its first load() finish
  // The page reports problems through showError -> #error-msg; anything shown there is a failure here.
  const shown = () => elements.has("error-msg") && elements.get("error-msg").textContent;
  if (shown()) errors.push(`page showed an error during init: ${shown()}`);
  for (const plan of responses.plans) {
    for (const view of ["bars", "lines"]) {
      try {
        currentPlan = plan;
        context.setChartView(view);
        context.render(plan);
      } catch (e) {
        errors.push(`account ${plan.account_id} (${plan.shock.description}, ${view}): ${e.stack}`);
      }
    }
  }
  if (errors.length) {
    console.error(errors.join("\n\n"));
    process.exit(1);
  }
  console.log(`rendered ${responses.plans.length} responses x 2 chart views without errors`);
})();
