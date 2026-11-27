import test from 'node:test';
import assert from 'node:assert/strict';
import { issueSession, matchesAccessCode, sessionSeconds, validSession } from '../lib/session.js';
import { parseRequest } from '../lib/request.js';

test('sign-in code and cookie integrity use the same server-only secret', () => {
  const code = 'test-code-with-more-than-32-characters';
  const time = Date.now();
  assert.ok(matchesAccessCode(code, code));
  assert.equal(matchesAccessCode('wrong', code), false);
  const cookie = issueSession(code, time);
  assert.ok(validSession(cookie, code, time));
  assert.equal(validSession(cookie.replace(/.$/, cookie.endsWith('f') ? '0' : 'f'), code, time), false);
  assert.equal(validSession(cookie, code, time + sessionSeconds * 1000), false);
});

test('download names and attachments stay within supported inputs', () => {
  assert.equal(parseRequest({ mode: 'note', prompt: 'Write a note' }).filename, 'draft.md');
  assert.equal(parseRequest({ mode: 'file', prompt: 'Write Python', filename: 'sample.py' }).filename, 'sample.py');
  assert.throws(() => parseRequest({ mode: 'file', prompt: 'Write this', filename: '../a.py' }), /filename/);
  assert.throws(() => parseRequest({ mode: 'chat', prompt: 'Describe this', image: 'https://example.com/a.png' }), /image/);
  assert.throws(() => parseRequest({ mode: 'note', prompt: 'Write a note', filename: 'wrong.txt' }), /\.md/);
});
