const test = require('node:test');
const assert = require('node:assert/strict');
const { validateAttachment } = require('../js/leave-attachments.js');

const file = (prefix, type) => new Blob([Uint8Array.from(prefix)], {type});

test('demo attachments must match their declared type and have an allowed format', async () => {
  const png = file([137,80,78,71,13,10,26,10], 'image/png');
  assert.equal((await validateAttachment(png)).type, 'image/png');
  await assert.rejects(validateAttachment(file([137,80,78,71,13,10,26,10], 'application/pdf')), /match/);
  await assert.rejects(validateAttachment(new Blob(['<svg/>'], {type:'image/svg+xml'})), /PDF, PNG or JPEG/);
});

test('empty and oversized files are rejected before reading their content', async () => {
  await assert.rejects(validateAttachment({size:0,type:'image/png'}), /empty/);
  await assert.rejects(validateAttachment({size:2*1024*1024+1,type:'image/png'}), /2 MB/);
});
