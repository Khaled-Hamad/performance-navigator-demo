const assert = require('node:assert/strict');
const test = require('node:test');
require('../data/dashboard-catalog.js');

const catalog = globalThis.PN_DASHBOARD_CATALOG;
const builders = catalog.flatMap(({name, builders}) => builders.map(([id, title, variants]) => ({name, id, title, variants})));

test('the snapshot contains all published builders and variant references, without popular-card duplicates', () => {
  assert.equal(builders.length, 130);
  assert.equal(builders.reduce((n, b) => n + b.variants.length, 0), 498);
  assert.equal(new Set(builders.map(b => b.id)).size, builders.length);
  for (const {id, title, variants} of builders) {
    assert.match(id, /^[A-Za-z0-9][A-Za-z0-9-]*$/);
    assert.ok(title.trim());
    assert.equal(new Set(variants).size, variants.length, id);
    assert.ok(variants.every(key => /^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(key)), id);
  }
});

test('staffing and KPI references retain their distinct source variants', () => {
  assert.deepEqual(builders.find(b => b.id === 'Workforce-Dashboard')?.variants, [
    'workforce-overview', 'employee-demographics', 'staffing-shifts', 'turnover-analysis',
  ]);
  assert.ok(builders.find(b => b.id === 'KPI-Dashboard')?.variants.includes('balanced-scorecard'));
});
