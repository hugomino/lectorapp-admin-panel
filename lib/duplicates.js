// Lógica pura de la pestaña «Duplicados» (sin acceso a la base de datos).

// Ficha que se propone como principal: la primera confirmada con más lectores;
// si ninguna está confirmada, la de más lectores. En empate, el id más bajo.
export function defaultPrincipal(books) {
  const confirmed = books.filter((b) => b.confirmed);
  const pool = confirmed.length > 0 ? confirmed : books;
  const best = [...pool].sort((a, b) => b.readers - a.readers || a.id - b.id)[0];
  return best.id;
}

export function groupNotes(group, principalId) {
  const notes = [];
  let blocking = false;

  if (group.open_reading_users > 0) {
    blocking = true;
    notes.push(`${openReadingMessage(group.open_reading_users)} (en el grupo entero; si no marcas esas fichas, puede que sí se pueda fusionar)`);
  }
  if (group.reread_users > 0) {
    notes.push(
      `${group.reread_users} lector(es) lo terminaron en una edición y lo tienen abierto en otra: al fusionar quedará como relectura.`,
    );
  }
  const principal = group.books.find((b) => b.id === principalId);
  if (principal && !principal.has_synopsis && group.books.some((b) => b.id !== principalId && b.has_synopsis)) {
    notes.push('El principal no tiene sinopsis: se copia la de otra ficha del grupo.');
  }
  if (notes.length === 0) {
    notes.push('Sin conflictos: nadie tiene este libro en dos ediciones.');
  }
  return { blocking, notes };
}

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

// merge_books devuelve open_reading_users como un número (cuántos lectores).
export function conflictMessage(data) {
  return openReadingMessage(Number(data?.open_reading_users) || 0);
}

// Redirección de las acciones: el resultado viaja en la URL porque Next oculta
// los errores lanzados desde acciones de servidor en producción.
export function avisoUrl(message, tipo) {
  return `/duplicados?aviso=${encodeURIComponent(message)}&tipo=${tipo === 'ok' ? 'ok' : 'error'}`;
}
