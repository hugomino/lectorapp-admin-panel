'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { parseMergeSelection, conflictMessage, avisoUrl, toIds } from '@/lib/duplicates';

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

// Fusiona el principal con las fichas marcadas (un grupo puede mezclar
// duplicados reales con libros distintos, así que no se fusiona todo el grupo).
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
  const { primaryId, duplicateIds } = selection;

  const { data, error } = await supabaseAdmin().rpc('merge_books', {
    p_primary: primaryId,
    p_duplicates: duplicateIds,
  });
  if (error) return finish(error.message, 'error');
  if (data?.status === 'conflict') return finish(conflictMessage(data), 'error');

  return finish(`Fusionado en #${primaryId}: ${data?.moved_readings ?? 0} lecturas movidas.`, 'ok');
}

export async function dismissGroup(formData) {
  const bookIds = toIds(formData.get('bookIds'));
  if (bookIds.length < 2) return finish('Grupo no válido.', 'error');

  const { error } = await supabaseAdmin().rpc('dismiss_duplicate_group', { p_book_ids: bookIds });
  if (error) return finish(error.message, 'error');

  return finish('Grupo descartado.', 'ok');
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
