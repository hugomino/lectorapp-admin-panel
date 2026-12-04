import test from 'node:test';
import assert from 'node:assert/strict';
import {
  parseMergeSelection,
  parseManualMerge,
  conflictMessage,
  avisoUrl,
  parsePairSelection,
  parseLogId,
  mergedMessage,
  automergeMessage,
  undoMessage,
  friendlyDbError,
} from './duplicates.js';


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

// --- Ediciones automáticas -----------------------------------------------------------

test('parsePairSelection: se queda uno y se une el otro', () => {
  assert.deepEqual(parsePairSelection({ pair: '1087,1058', primaryId: '1058' }), { primaryId: 1058, duplicateIds: [1087] });
});

test('parsePairSelection: el principal tiene que ser de la pareja', () => {
  assert.throws(() => parsePairSelection({ pair: '1,2', primaryId: '3' }), /no es de esta pareja/);
  assert.throws(() => parsePairSelection({ pair: '1,1', primaryId: '1' }), /pareja no es válida/);
  assert.throws(() => parsePairSelection({ pair: '1,2,3', primaryId: '1' }), /pareja no es válida/);
});

test('parseLogId: solo enteros positivos', () => {
  assert.equal(parseLogId('12'), 12);
  assert.throws(() => parseLogId('x'), /no válida/);
  assert.throws(() => parseLogId('-1'), /no válida/);
});

test('mergedMessage: lecturas movidas y cómo deshacer', () => {
  assert.equal(
    mergedMessage({ status: 'merged', moved_readings: 2, log_id: 4 }, 10),
    'Unido en #10: 2 lectura(s) movida(s). Se puede deshacer en «Historial de uniones».',
  );
});

test('automergeMessage: aplicado, sin nada, con errores y frenado', () => {
  assert.equal(automergeMessage({ mode: 'aplicado', merged: [{}, {}], errors: [] }), 'Pasada automática: 2 grupo(s) unido(s).');
  assert.equal(automergeMessage({ mode: 'aplicado', merged: [], errors: [] }), 'No había nada que unir.');
  assert.match(automergeMessage({ mode: 'aplicado', merged: [{}], errors: [{}] }), /1 no se pudieron unir/);
  assert.equal(automergeMessage({ mode: 'frenado', message: 'Hay 30 grupos' }), 'Hay 30 grupos');
  assert.equal(automergeMessage({ mode: 'simulacro' }), 'La pasada no se ha aplicado.');
});

test('undoMessage: fichas, lecturas y valoraciones', () => {
  assert.equal(
    undoMessage({ restored_books: [5, 6], moved_back_readings: 1, moved_back_ratings: 1, restored_ratings: 1 }),
    'Unión deshecha: vuelven #5, #6 con 1 lectura(s) y 2 valoración(es). No se volverá a proponer.',
  );
});

test('friendlyDbError: quita el prefijo de la función y traduce el bloqueo', () => {
  assert.equal(friendlyDbError('unmerge_books: la unión 3 ya se deshizo'), 'La unión 3 ya se deshizo.');
  assert.match(friendlyDbError('canceling statement due to lock timeout'), /ocupada/);
  assert.equal(friendlyDbError('otra cosa'), 'otra cosa');
});
