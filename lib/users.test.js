import test from 'node:test';
import assert from 'node:assert/strict';
import { isUuid, parseUserSearch, usernamePattern, statusChangeError, userUrl, userNoticeUrl } from './users.js';

const ID = '3f2b8c1e-0000-4000-8000-00000000abcd';

test('isUuid acepta un uuid y rechaza lo demás', () => {
  assert.equal(isUuid(ID), true);
  for (const bad of ['', 'abc', `${ID}x`, `${ID},id.neq.x`, null, undefined, 5, [ID]]) assert.equal(isUuid(bad), false);
});

test('parseUserSearch limpia espacios, la @ y el largo', () => {
  assert.equal(parseUserSearch('  @Marta '), 'Marta');
  assert.equal(parseUserSearch(undefined), '');
  assert.equal(parseUserSearch(['a']), '');
  assert.equal(parseUserSearch('a'.repeat(200)).length, 60);
});

test('usernamePattern escapa los comodines', () => {
  assert.equal(usernamePattern('marta'), '%marta%');
  assert.equal(usernamePattern('a_b%c'), '%a\\_b\\%c%');
  assert.equal(usernamePattern('a*b\\'), '%ab\\\\%');
});

test('statusChangeError', () => {
  const user = { id: ID, role: 'user', status: 'active' };
  assert.equal(statusChangeError({ profile: user, status: 'banned' }), null);
  assert.equal(statusChangeError({ profile: user, status: 'active' }), null);
  assert.match(statusChangeError({ profile: user, status: 'admin' }), /no válido/);
  assert.match(statusChangeError({ profile: null, status: 'banned' }), /ya no existe/);
  assert.match(statusChangeError({ profile: { ...user, role: 'admin' }, status: 'banned' }), /administrador/);
  assert.equal(statusChangeError({ profile: { ...user, role: 'admin' }, status: 'active' }), null);
});

test('urls', () => {
  assert.equal(userUrl(ID), `/usuarios?id=${ID}`);
  assert.equal(userNoticeUrl(null, 'a b', 'error'), '/usuarios?aviso=a+b&tipo=error');
  assert.equal(userNoticeUrl(ID, 'ok&x', 'ok'), `/usuarios?id=${ID}&aviso=ok%26x&tipo=ok`);
});
