const {readFileSync} = require('node:fs');
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');

test('a rejected local write leaves the previous record intact and reports the storage error', async () => {
  let saved, full = false;
  const localStorage = {
    getItem: () => saved || null,
    setItem: (_, value) => {
      if (full) throw Object.assign(new Error('Storage full'), {name:'QuotaExceededError'});
      saved = value;
    },
  };
  const window = {addEventListener: () => {}};
  vm.runInNewContext(readFileSync(require.resolve('../js/local-db.js'), 'utf8'), {window,localStorage,setTimeout,console});
  const db = await window.claude.use('db');
  const doc = db.doc('growthNotes/manager/employees/employee');
  await doc.set({comments:'Existing fictional note'});
  full = true;
  await assert.rejects(doc.update({comments:'A later fictional note'}), {code:'quota_exceeded'});
  assert.equal((await doc.get()).data().comments,'Existing fictional note');
  assert.equal(JSON.parse(saved)[doc.path].comments,'Existing fictional note');
});
