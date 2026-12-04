// Lógica pura de la pestaña «Duplicados» (sin acceso a la base de datos).

export function toIds(value) {
  if (value == null || value === '') return [];
  const list = Array.isArray(value) ? value : String(value).split(',');
  return list.map((v) => Number(String(v).trim())).filter((n) => Number.isInteger(n) && n > 0);
}

// Valores del formulario: primaryId, bookIds (CSV con todo el grupo) e include
// (ids de las fichas marcadas). Fusiona el principal + las marcadas del grupo.
export function parseMergeSelection({ primaryId, bookIds, include }) {
  const groupIds = toIds(bookIds);
  if (groupIds.length < 2) throw new Error('El grupo no es válido.');
  const primary = Number(primaryId);
  if (!Number.isInteger(primary) || !groupIds.includes(primary)) {
    throw new Error('El libro principal no es válido para este grupo.');
  }
  const duplicateIds = [...new Set(toIds(include))].filter((id) => id !== primary && groupIds.includes(id));
  if (duplicateIds.length === 0) {
    throw new Error('Marca al menos otra ficha para fusionarla con el principal.');
  }
  return { primaryId: primary, duplicateIds };
}

// Fusión manual por número: «keep» es el libro que se queda y «merge» una lista
// de números separados por comas o espacios.
export function parseManualMerge({ keep, merge }) {
  const primaryId = Number(String(keep ?? '').trim());
  if (!Number.isInteger(primaryId) || primaryId <= 0) {
    throw new Error('El número del libro que se queda no es válido.');
  }
  const tokens = String(merge ?? '').split(/[\s,]+/).filter(Boolean);
  if (tokens.length === 0) throw new Error('Indica al menos un número de libro para fusionar.');
  const ids = tokens.map(Number);
  if (ids.some((n) => !Number.isInteger(n) || n <= 0)) {
    throw new Error('Los números de los libros a fusionar no son válidos.');
  }
  if (ids.includes(primaryId)) {
    throw new Error('El libro que se queda no puede fusionarse consigo mismo: son el mismo libro.');
  }
  return { primaryId, duplicateIds: [...new Set(ids)] };
}

function openReadingMessage(count) {
  return `${count} lector(es) tienen dos lecturas abiertas de este libro: resuélvelo a mano antes de fusionar.`;
}

// --- Ediciones automáticas (sql/58) ------------------------------------------------

export const METHOD_LABELS = { auto: 'Automática', revision: 'Revisada', manual: 'Manual' };

// Pareja de la cola de revisión: «pair» es "a,b" y «primaryId» uno de los dos.
export function parsePairSelection({ pair, primaryId }) {
  const ids = [...new Set(toIds(pair))];
  if (ids.length !== 2) throw new Error('La pareja no es válida.');
  const primary = Number(primaryId);
  if (!Number.isInteger(primary) || !ids.includes(primary)) {
    throw new Error('El libro que se queda no es de esta pareja.');
  }
  return { primaryId: primary, duplicateIds: ids.filter((id) => id !== primary) };
}

export function parseLogId(value) {
  const id = Number(value);
  if (!Number.isInteger(id) || id <= 0) throw new Error('Unión no válida.');
  return id;
}

// Resultado de merge_books_logged.
export function mergedMessage(data, primaryId) {
  const readings = Number(data?.moved_readings) || 0;
  return `Unido en #${primaryId}: ${readings} lectura(s) movida(s). Se puede deshacer en «Historial de uniones».`;
}

// Resultado de run_edition_automerge(true).
export function automergeMessage(data) {
  if (data?.mode === 'frenado') return data.message || 'Pasada frenada: demasiados grupos de golpe.';
  if (data?.mode !== 'aplicado') return 'La pasada no se ha aplicado.';
  const merged = Array.isArray(data.merged) ? data.merged.length : 0;
  const errors = Array.isArray(data.errors) ? data.errors.length : 0;
  if (merged === 0 && errors === 0) return 'No había nada que unir.';
  const base = `Pasada automática: ${merged} grupo(s) unido(s).`;
  return errors > 0 ? `${base} ${errors} no se pudieron unir (pasan a revisión).` : base;
}

// Resultado de unmerge_books.
export function undoMessage(data) {
  const books = Array.isArray(data?.restored_books) ? data.restored_books : [];
  const readings = Number(data?.moved_back_readings) || 0;
  const ratings = (Number(data?.moved_back_ratings) || 0) + (Number(data?.restored_ratings) || 0);
  return (
    `Unión deshecha: vuelven ${books.map((id) => `#${id}`).join(', ') || 'las fichas'} ` +
    `con ${readings} lectura(s) y ${ratings} valoración(es). No se volverá a proponer.`
  );
}

// Errores de la base de datos con un texto más claro para el panel.
export function friendlyDbError(message) {
  const text = String(message || '');
  if (/lock timeout|canceling statement due to lock timeout/i.test(text)) {
    return 'La base de datos estaba ocupada. Vuelve a intentarlo en unos segundos.';
  }
  const m = text.match(/(?:merge_books_logged|unmerge_books|merge_books): (.*)$/);
  return m ? m[1].charAt(0).toUpperCase() + m[1].slice(1) + '.' : text;
}

// merge_books devuelve open_reading_users como un número (cuántos lectores).
export function conflictMessage(data) {
  return openReadingMessage(Number(data?.open_reading_users) || 0);
}

// Redirección de las acciones: el resultado viaja en la URL porque Next oculta
// los errores lanzados desde acciones de servidor en producción.
export function avisoUrl(message, tipo) {
  return `/duplicados?aviso=${encodeURIComponent(message)}&tipo=${tipo === 'ok' ? 'ok' : 'error'}`;
}

// --- Comparación lado a lado de una pareja de la cola de revisión ----------------

const CONFIRMATION_LABELS = {
  manual: 'a mano',
  manual_admin: 'en el panel',
  merge: 'por unión',
  auto_isbn_ol: 'automática, ISBN en Open Library',
  open_library: 'Open Library',
  openlibrary: 'Open Library',
  auto: 'automática',
};

function text(value) {
  if (value == null) return '';
  return String(value).trim();
}

// Para comparar: sin mayúsculas, tildes ni signos («Eloy moreno» = «Eloy Moreno»).
export function normalizeForCompare(value) {
  return text(value)
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

function pagesValue(book) {
  return book?.pages ? `${book.pages}` : '';
}

function pagesDiffer(a, b) {
  const pa = Number(a?.pages) || 0;
  const pb = Number(b?.pages) || 0;
  if (!pa || !pb) return pa !== pb;
  return Math.max(pa, pb) > 1.15 * Math.min(pa, pb);
}

function ratingValue(book) {
  const n = Number(book?.ratings) || 0;
  if (n === 0) return '0';
  const avg = book?.avg_rating != null ? Number(book.avg_rating) : null;
  return avg != null && Number.isFinite(avg) ? `${n} (media ${avg.toLocaleString('es-ES')})` : `${n}`;
}

function confirmedValue(book) {
  if (!book?.confirmed) return 'Sin confirmar';
  const how = CONFIRMATION_LABELS[book.confirmation_method] || book.confirmation_method;
  return how ? `Sí (${how})` : 'Sí';
}

function seriesValue(book) {
  const s = text(book?.series);
  if (!s) return '';
  return book.series_index != null ? `${s} #${Number(book.series_index)}` : s;
}

// Filas de la tabla comparativa. «differs» marca lo que no coincide, para que
// se vea de un vistazo qué separa a las dos fichas. «info» = fila solo
// informativa (lectores, notas…), que no se resalta.
export function comparisonRows(a, b) {
  const row = (label, va, vb, { differs, info = false } = {}) => {
    const x = text(va);
    const y = text(vb);
    const d = differs ?? normalizeForCompare(x) !== normalizeForCompare(y);
    return { label, a: x || '—', b: y || '—', differs: info ? false : d, info };
  };
  return [
    row('Título', a?.title, b?.title),
    row('Autor', a?.author, b?.author),
    row('Páginas', pagesValue(a), pagesValue(b), { differs: pagesDiffer(a, b) }),
    row('ISBN', a?.isbn13 || a?.isbn, b?.isbn13 || b?.isbn),
    row('Editorial', a?.publisher, b?.publisher),
    row('Año', a?.year, b?.year),
    row('Idioma', a?.language, b?.language),
    row('Saga', seriesValue(a), seriesValue(b)),
    row('Título en Amazon', a?.amazon_title, b?.amazon_title),
    row('Ediciones', a?.editions, b?.editions, { info: true }),
    row('Lectores', a?.readers, b?.readers, { info: true }),
    row('Terminadas', a?.finished, b?.finished, { info: true }),
    row('Valoraciones', ratingValue(a), ratingValue(b), { info: true }),
    row('Confirmada', confirmedValue(a), confirmedValue(b), { info: true }),
  ];
}
