'use server';

import { revalidatePath } from 'next/cache';
import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { parseMergeSelection } from '@/lib/duplicates';

function parseIds(value) {
  const ids = (value?.toString() ?? '')
    .split(',')
    .map((v) => Number(v.trim()))
    .filter((n) => Number.isInteger(n) && n > 0);
  return [...new Set(ids)];
}

function parseEditionId(formData) {
  const id = Number(formData.get('editionId'));
  if (!Number.isInteger(id) || id <= 0) throw new Error('Edición no válida');
  return id;
}

// Fusiona el principal con las fichas marcadas (un grupo puede mezclar
// duplicados reales con libros distintos, así que no se fusiona todo el grupo).
export async function mergeGroup(formData) {
  const { primaryId, duplicateIds } = parseMergeSelection({
    primaryId: formData.get('primaryId'),
    bookIds: formData.get('bookIds'),
    include: formData.getAll('include'),
  });

  const { data, error } = await supabaseAdmin().rpc('merge_books', {
    p_primary: primaryId,
    p_duplicates: duplicateIds,
  });
  if (error) throw new Error(error.message);
  if (data?.status === 'conflict') {
    throw new Error(
      `${data.open_reading_users?.length ?? 0} lector(es) tienen dos lecturas abiertas de este libro: resuélvelo a mano antes de fusionar.`,
    );
  }

  revalidatePath('/duplicados');
}

export async function dismissGroup(formData) {
  const bookIds = parseIds(formData.get('bookIds'));
  if (bookIds.length < 2) throw new Error('Grupo no válido');

  const { error } = await supabaseAdmin().rpc('dismiss_duplicate_group', { p_book_ids: bookIds });
  if (error) throw new Error(error.message);

  revalidatePath('/duplicados');
}

export async function markEditionReviewed(formData) {
  const editionId = parseEditionId(formData);

  const { error } = await supabaseAdmin().rpc('mark_edition_reviewed', { p_edition_id: editionId });
  if (error) throw new Error(error.message);

  revalidatePath('/duplicados');
}

export async function separateEdition(formData) {
  const editionId = parseEditionId(formData);
  const title = formData.get('title')?.toString().trim() ?? '';
  const author = formData.get('author')?.toString().trim() ?? '';
  if (!title || !author) throw new Error('El título y el autor son obligatorios');

  const { error } = await supabaseAdmin().rpc('separate_edition', {
    p_edition_id: editionId,
    p_title: title,
    p_author: author,
  });
  if (error) throw new Error(error.message);

  revalidatePath('/duplicados');
}
