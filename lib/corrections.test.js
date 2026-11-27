import test from 'node:test';
import assert from 'node:assert/strict';
import { correctionRows } from './corrections.js';

test('correctionRows: sin correcciones no hay filas', () => {
  assert.deepEqual(correctionRows(null, { title: 'Y' }), []);
  assert.deepEqual(correctionRows(undefined, null), []);
  assert.deepEqual(correctionRows('x', null), []);
});

test('correctionRows: orden fijo, valor actual y propuesto', () => {
  const rows = correctionRows({ pages: '288', title: 'X' }, { title: 'Y', pages: 320 });
  assert.deepEqual(rows, [
    { key: 'title', label: 'Título', current: 'Y', proposed: 'X' },
    { key: 'pages', label: 'Páginas', current: '320', proposed: '288' },
  ]);
});

test('correctionRows: propuesto vacío se muestra como —', () => {
  const [row] = correctionRows({ cover: '' }, { cover_url: 'https://x/c.jpg' });
  assert.equal(row.key, 'cover');
  assert.equal(row.label, 'Portada');
  assert.equal(row.current, 'https://x/c.jpg');
  assert.equal(row.proposed, '—');
});

test('correctionRows: libro que ya no existe → actual —', () => {
  const [row] = correctionRows({ title: 'X' }, null);
  assert.equal(row.current, '—');
  assert.equal(row.proposed, 'X');
});

test('correctionRows: la sinopsis actual se recorta a 140 caracteres', () => {
  const [row] = correctionRows({ synopsis: '' }, { synopsis: 'a'.repeat(200) });
  assert.equal(row.current.length, 141);
  assert.ok(row.current.endsWith('…'));
});

test('correctionRows: claves desconocidas se ignoran', () => {
  assert.deepEqual(correctionRows({ isbn: '1' }, { title: 'Y' }), []);
});
