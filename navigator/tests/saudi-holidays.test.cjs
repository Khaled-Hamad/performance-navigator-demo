const assert = require('node:assert/strict');
const test = require('node:test');
require('../js/saudi-holidays.js');
const holidays = globalThis.SaudiHolidays;

test('includes the announced four-day 2026 private-sector Eid breaks', () => {
  for (const day of [19,20,21,22]) assert.equal(holidays.on(`2026-03-${day}`), 'Eid al-Fitr');
  for (const day of [26,27,28,29]) assert.equal(holidays.on(`2026-05-${day}`), 'Eid al-Adha');
  for (const date of ['2026-03-18','2026-03-23','2026-05-25','2026-05-30']) assert.equal(holidays.on(date), null);
});

test('shows fixed holidays without guessing future Eid or substitute dates', () => {
  assert.equal(holidays.on('2026-02-22'), 'Saudi Founding Day');
  assert.equal(holidays.on('2027-09-23'), 'Saudi National Day');
  assert.equal(holidays.on('2027-03-09'), null);
  assert.equal(holidays.on('2028-09-24'), null);
  assert.equal(holidays.on('2027-01-01'), null);
  assert.equal(holidays.hasConfirmedEids(2026), true);
  assert.equal(holidays.hasConfirmedEids(2027), false);
});
