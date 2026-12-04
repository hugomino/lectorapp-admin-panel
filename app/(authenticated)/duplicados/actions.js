'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import { supabaseAdmin } from '@/lib/supabaseAdmin';
import {
  parseMergeSelection,
  parsePairSelection,
  parseLogId,
  conflictMessage,
  mergedMessage,
  automergeMessage,
  undoMessage,
  friendlyDbError,
  avisoUrl,
  toIds,
} from '@/lib/duplicates';

// Next oculta los errores lanzados desde acciones de servidor en producción,
// así que cada acción termina en un redirect con el aviso en la URL.
// redirect() lanza internamente: se llama siempre fuera de try/catch.
function finish(message, tipo) {
  revalidatePath('/duplicados');
  redirect(avisoUrl(message, tipo));
}

function parseEditionId(formData) {
  const id = Number(formData.get('editionId'));
  return Number.isInteger(id) && id > 0 ? id : null;
}

// Une con registro (sql/58): toda unión se puede deshacer desde el historial.
async function mergeLogged({ primaryId, duplicateIds }, method, reasons = []) {
  const { data, error } = await supabaseAdmin().rpc('merge_books_logged', {
    p_primary: primaryId,
    p_duplicates: duplicateIds,
    p_method: method,
    p_reasons: reasons,
  });
  if (error) return finish(friendlyDbError(error.message), 'error');
  if (data?.status === 'conflict') return finish(conflictMessage(data), 'error');
  return finish(mergedMessage(data, primaryId), 'ok');
}

// Fusión manual por número de libro.
export async function mergeGroup(formData) {
  let selection;
  try {
    selection = parseMergeSelection({
      primaryId: formData.get('primaryId'),
      bookIds: formData.get('bookIds'),
      include: formData.getAll('include'),
    });
  } catch (e) {
    return finish(e.message, 'error');
  }
  return mergeLogged(selection, 'manual');
}

// Cola de revisión: «Unir» con un clic (se queda el libro del botón pulsado).
export async function mergePair(formData) {
  let selection;
  try {
    selection = parsePairSelection({ pair: formData.get('pair'), primaryId: formData.get('primaryId') });
  } catch (e) {
    return finish(e.message, 'error');
  }
  const reasons = toReasons(formData.get('reasons'));
  return mergeLogged(selection, 'revision', reasons);
}

// Cola de revisión: «No son el mismo libro».
export async function dismissPair(formData) {
  const ids = [...new Set(toIds(formData.get('pair')))];
  if (ids.length !== 2) return finish('Pareja no válida.', 'error');

  const { error } = await supabaseAdmin().rpc('dismiss_edition_pair', { p_book_a: ids[0], p_book_b: ids[1] });
  if (error) return finish(friendlyDbError(error.message), 'error');

  return finish('Descartado: no se volverá a proponer.', 'ok');
}

// Pasada automática a demanda (solo une los grupos de confianza alta).
export async function runAutomerge() {
  const { data, error } = await supabaseAdmin().rpc('run_edition_automerge', { p_apply: true });
  if (error) return finish(friendlyDbError(error.message), 'error');
  const ok = data?.mode === 'aplicado' && !(data.errors?.length > 0);
  return finish(automergeMessage(data), ok ? 'ok' : 'error');
}

// Historial: deshacer una unión.
export async function undoMerge(formData) {
  let logId;
  try {
    logId = parseLogId(formData.get('logId'));
  } catch (e) {
    return finish(e.message, 'error');
  }
  const { data, error } = await supabaseAdmin().rpc('unmerge_books', { p_log_id: logId });
  if (error) return finish(friendlyDbError(error.message), 'error');
  return finish(undoMessage(data), 'ok');
}

function toReasons(value) {
  try {
    const parsed = JSON.parse(String(value ?? '[]'));
    return Array.isArray(parsed) ? parsed.map(String).slice(0, 10) : [];
  } catch {
    return [];
  }
}

export async function markEditionReviewed(formData) {
  const editionId = parseEditionId(formData);
  if (!editionId) return finish('Edición no válida.', 'error');

  const { error } = await supabaseAdmin().rpc('mark_edition_reviewed', { p_edition_id: editionId });
  if (error) return finish(error.message, 'error');

  return finish('Edición marcada como correcta.', 'ok');
}

export async function separateEdition(formData) {
  const editionId = parseEditionId(formData);
  if (!editionId) return finish('Edición no válida.', 'error');
  const title = formData.get('title')?.toString().trim() ?? '';
  const author = formData.get('author')?.toString().trim() ?? '';
  if (!title || !author) return finish('El título y el autor son obligatorios.', 'error');

  const { data, error } = await supabaseAdmin().rpc('separate_edition', {
    p_edition_id: editionId,
    p_title: title,
    p_author: author,
  });
  if (error) return finish(error.message, 'error');

  // El libro nuevo queda sin confirmar: hasta confirmarlo, la RLS se lo oculta
  // a los lectores que se movieron a él (solo lo ve quien añadió la edición).
  return finish(
    `Edición separada en el libro #${data}. Confírmalo en Verificación: hasta entonces solo lo ve quien añadió la edición.`,
    'ok',
  );
}
