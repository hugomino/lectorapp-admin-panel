import test from 'node:test';
import assert from 'node:assert/strict';
import { defaultPrincipal, groupNotes, parseMergeSelection, parseManualMerge, conflictMessage, avisoUrl } from './duplicates.js';

const book = (id, readers, confirmed = false, has_synopsis = false) => ({ id, readers, confirmed, has_synopsis });

test('defaultPrincipal: confirmada con 1 lector antes que sin confirmar con 2', () => {
  assert.equal(defaultPrincipal([book(5, 2, false), book(9, 1, true)]), 9);
});

test('defaultPrincipal: sin confirmadas elige la de más lectores', () => {
  assert.equal(defaultPrincipal([book(5, 1), book(9, 3), book(7, 2)]), 9);
});

test('defaultPrincipal: en empate, el id más bajo', () => {
  assert.equal(defaultPrincipal([book(9, 2), book(5, 2), book(7, 2)]), 5);
  assert.equal(defaultPrincipal([book(9, 2, true), book(5, 2, true), book(3, 9, false)]), 5);
});

const group = (over = {}) => ({
  books: [book(1, 1, true, true), book(2, 0, false, false)],
  open_reading_users: 0,
  reread_users: 0,
  ...over,
});

test('groupNotes: sin conflictos', () => {
  assert.deepEqual(groupNotes(group(), 1), {
    blocking: false,
    notes: ['Sin conflictos: nadie tiene este libro en dos ediciones.'],
  });
});

test('groupNotes: lecturas abiertas bloquean', () => {
  const r = groupNotes(group({ open_reading_users: 2 }), 1);
  assert.equal(r.blocking, true);
  assert.deepEqual(r.notes, [
    '2 lector(es) tienen dos lecturas abiertas de este libro: resuélvelo a mano antes de fusionar. (en el grupo entero; si no marcas esas fichas, puede que sí se pueda fusionar)',
  ]);
});

test('groupNotes: relectura no bloquea', () => {
  const r = groupNotes(group({ reread_users: 1 }), 1);
  assert.equal(r.blocking, false);
  assert.deepEqual(r.notes, [
    '1 lector(es) lo terminaron en una edición y lo tienen abierto en otra: al fusionar quedará como relectura.',
  ]);
});

test('groupNotes: principal sin sinopsis y otra ficha con ella', () => {
  const r = groupNotes(group(), 2);
  assert.equal(r.blocking, false);
  assert.deepEqual(r.notes, ['El principal no tiene sinopsis: se copia la de otra ficha del grupo.']);
});

test('groupNotes: sin sinopsis en ninguna no avisa', () => {
  const g = group({ books: [book(1, 1), book(2, 0)] });
  assert.deepEqual(groupNotes(g, 1).notes, ['Sin conflictos: nadie tiene este libro en dos ediciones.']);
});

test('groupNotes: varias notas juntas, sin la de sin conflictos', () => {
  const r = groupNotes(group({ open_reading_users: 1, reread_users: 3 }), 2);
  assert.equal(r.blocking, true);
  assert.equal(r.notes.length, 3);
});

test('parseMergeSelection: principal + marcadas', () => {
  assert.deepEqual(
    parseMergeSelection({ primaryId: '5', bookIds: '5,6,7,8', include: ['5', '6', '8'] }),
    { primaryId: 5, duplicateIds: [6, 8] },
  );
});

test('parseMergeSelection: include como un solo valor', () => {
  assert.deepEqual(
    parseMergeSelection({ primaryId: '5', bookIds: '5,6', include: '6' }),
    { primaryId: 5, duplicateIds: [6] },
  );
});

test('parseMergeSelection: ignora ids fuera del grupo y duplicados', () => {
  assert.deepEqual(
    parseMergeSelection({ primaryId: '5', bookIds: '5,6', include: ['6', '6', '99'] }),
    { primaryId: 5, duplicateIds: [6] },
  );
});

test('parseMergeSelection: sin ninguna marcada, error claro', () => {
  assert.throws(
    () => parseMergeSelection({ primaryId: '5', bookIds: '5,6,7', include: ['5'] }),
    /Marca al menos otra ficha/,
  );
  assert.throws(() => parseMergeSelection({ primaryId: '5', bookIds: '5,6' }), /Marca al menos otra ficha/);
});

test('parseMergeSelection: principal fuera del grupo o inválido', () => {
  assert.throws(() => parseMergeSelection({ primaryId: '9', bookIds: '5,6', include: ['6'] }), /principal/);
  assert.throws(() => parseMergeSelection({ primaryId: 'x', bookIds: '5,6', include: ['6'] }), /principal/);
  assert.throws(() => parseMergeSelection({ primaryId: '5', bookIds: '', include: ['6'] }), /grupo/);
});

test('conflictMessage: usa el número de lectores', () => {
  assert.equal(
    conflictMessage({ status: 'conflict', open_reading_users: 2 }),
    '2 lector(es) tienen dos lecturas abiertas de este libro: resuélvelo a mano antes de fusionar.',
  );
});

test('groupNotes: la nota de bloqueo aclara que es del grupo entero', () => {
  const r = groupNotes(group({ open_reading_users: 2 }), 1);
  assert.match(r.notes[0], /en el grupo entero/);
});

test('avisoUrl: codifica el mensaje y el tipo', () => {
  assert.equal(avisoUrl('Hola & adiós', 'ok'), '/duplicados?aviso=Hola%20%26%20adi%C3%B3s&tipo=ok');
  assert.match(avisoUrl('x', 'otro'), /tipo=error$/);
});

test('parseManualMerge: acepta comas y espacios', () => {
  assert.deepEqual(parseManualMerge({ keep: '1050', merge: '1876, 1283 1284' }), {
    primaryId: 1050,
    duplicateIds: [1876, 1283, 1284],
  });
});

test('parseManualMerge: el que se queda no puede estar entre los fusionados', () => {
  assert.throws(() => parseManualMerge({ keep: '1050', merge: '1050' }), /el mismo libro/);
});

test('parseManualMerge: el número que se queda tiene que ser válido', () => {
  assert.throws(() => parseManualMerge({ keep: 'abc', merge: '12' }), Error);
});

test('parseManualMerge: hay que indicar qué fusionar', () => {
  assert.throws(() => parseManualMerge({ keep: '1050', merge: '' }), Error);
});

test('parseManualMerge: quita repetidos', () => {
  assert.deepEqual(parseManualMerge({ keep: '5', merge: '12,12' }).duplicateIds, [12]);
});
