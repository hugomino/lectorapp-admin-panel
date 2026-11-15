'use server';

import { revalidatePath } from 'next/cache';
import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { URGENCY_LEVELS } from '@/lib/reportUrgency';

// Lista blanca: el formulario nunca decide el nombre de la tabla.
const TABLES = { content: 'content_reports', feedback: 'feedback_reports' };
const STATUSES = ['pending', 'answered', 'needs_info', 'reviewed', 'dismissed'];
// Estados en los que puede quedar un reporte al responder al usuario.
const REPLY_STATUSES = ['answered', 'needs_info', 'reviewed'];
const KIND_BY_TABLE = { content_reports: 'content', feedback_reports: 'feedback' };

function resolveTable(formData) {
  const table = TABLES[formData.get('kind')];
  if (!table) throw new Error('Tipo de reporte no válido');
  return table;
}

export async function setReportStatus(formData) {
  const table = resolveTable(formData);
  const id = formData.get('id')?.toString();
  const status = formData.get('status')?.toString();
  if (!id || !STATUSES.includes(status)) throw new Error('Datos de reporte no válidos');

  const { error } = await supabaseAdmin()
    .from(table)
    .update({ status, reviewed_at: status === 'pending' ? null : new Date().toISOString() })
    .eq('id', id);
  if (error) throw new Error(error.message);

  revalidatePath('/reportes');
}

// urgency = 'auto' vuelve a la sugerencia automática (columna a null).
export async function setReportUrgency(formData) {
  const table = resolveTable(formData);
  const id = formData.get('id')?.toString();
  const value = formData.get('urgency')?.toString();
  if (!id || !(value === 'auto' || URGENCY_LEVELS.includes(value))) {
    throw new Error('Datos de reporte no válidos');
  }

  const { error } = await supabaseAdmin()
    .from(table)
    .update({ urgency: value === 'auto' ? null : value })
    .eq('id', id);
  if (error) throw new Error(error.message);

  revalidatePath('/reportes');
}

// Respuesta del equipo: se guarda en report_messages (el usuario la ve en
// "Mis reportes" de la app) y el reporte pasa al estado elegido con el botón.
export async function replyToReport(formData) {
  const table = resolveTable(formData);
  const id = formData.get('id')?.toString();
  const body = formData.get('body')?.toString().trim() ?? '';
  const next = formData.get('next')?.toString();
  if (!id || !REPLY_STATUSES.includes(next)) throw new Error('Datos de respuesta no válidos');
  if (body.length === 0 || body.length > 2000) throw new Error('La respuesta debe tener entre 1 y 2000 caracteres');

  const supabase = supabaseAdmin();
  const { error: msgError } = await supabase
    .from('report_messages')
    .insert({ report_kind: KIND_BY_TABLE[table], report_id: id, author: 'team', body });
  if (msgError) throw new Error(msgError.message);

  const { error } = await supabase
    .from(table)
    .update({ status: next, reviewed_at: new Date().toISOString() })
    .eq('id', id);
  if (error) throw new Error(error.message);

  revalidatePath('/reportes');
}
