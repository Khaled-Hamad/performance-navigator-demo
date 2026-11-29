const assert = require('node:assert/strict');
const test = require('node:test');
require('../js/egypt-labor.js');
const law = globalThis.EgyptLabor;

const weekdays = [0, 1, 2, 3, 4];
const shift = {start: '09:00', end: '18:00', breakStart: '13:00', breakEnd: '14:00'};

test('annual bands respect the effective date, service and anniversaries', () => {
  assert.equal(law.annualReference('2015-01-01', '2025-08-31').stage, 'outside');
  assert.equal(law.annualReference('2026-01-31', '2026-07-30').stage, 'under-six-months');
  assert.equal(law.annualReference('2026-01-31', '2026-07-31').stage, 'proration-review');
  assert.equal(law.annualReference('2026-01-31', '2026-07-31').days, 15);
  assert.equal(law.annualReference('2025-01-31', '2026-01-31').days, 21);
  assert.equal(law.annualReference('2016-03-01', '2026-02-28').days, 21);
  assert.equal(law.annualReference('2016-03-01', '2026-03-01').days, 30);
  assert.equal(law.annualReference('2024-02-29', '2026-02-28').days, 21);
  assert.equal(law.annualReference('', '2026-05-01').stage, 'unknown');
});

test('casual leave is capped per occurrence and by calendar year', () => {
  assert.equal(law.casualIssue(['2026-12-31', '2027-01-01'], new Map([[2026, 6], [2027, 0]])), '');
  assert.match(law.casualIssue(['2026-12-31', '2027-01-01'], new Map([[2026, 7]])), /2026/);
  assert.match(law.casualIssue(['2026-01-01', '2026-01-04', '2026-01-05'], new Map()), /two/i);
});

test('ordinary schedules check net hours separately from breaks and rest', () => {
  const sixDays = law.regularPlan(shift, [...weekdays, 5]);
  assert.deepEqual(sixDays.issues, []);
  assert.equal(sixDays.dailyMinutes, 480);
  assert.equal(sixDays.weeklyMinutes, 2880);
  assert.match(law.regularPlan(shift, [...weekdays, 5, 6]).issues.join(' '), /48 hours.*24 consecutive hours/);
  assert.match(law.regularPlan({...shift, breakStart: '14:15', breakEnd: '15:15'}, weekdays).issues.join(' '), /five consecutive hours/);
  assert.match(law.regularPlan({...shift, breakEnd: '13:30'}, weekdays).issues.join(' '), /eight hours.*60 minutes/);
  assert.match(law.regularPlan({...shift, end: '20:00'}, weekdays).issues.join(' '), /ten hours/);
  assert.match(law.regularPlan({...shift, start: '20:00'}, weekdays).issues.join(' '), /same-day/);
});

test('ordinary overtime floors do not replace the presence cap or rest/holiday rules', () => {
  const result = law.overtimeReference(60, 120, 720);
  assert.equal(result.equivalentMinutes, 285);
  assert.equal(result.overPresenceLimit, false);
  assert.equal(law.overtimeReference(60, 120, 721).overPresenceLimit, true);
  assert.equal(law.overtimeReference(60, 0, null).overPresenceLimit, null);
  assert.throws(() => law.overtimeReference(-1, 0, 0), /whole minutes/i);
  assert.throws(() => law.overtimeReference(0, 0, null), /overtime/i);
});
