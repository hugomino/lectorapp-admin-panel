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
