'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { isUuid, statusChangeError, userNoticeUrl } from '@/lib/users';

// Como en Duplicados: cada acción termina en un redirect con el aviso en la URL,
// porque Next oculta en producción los errores lanzados desde acciones.
function finish(id, message, tipo) {
  revalidatePath('/usuarios');
  redirect(userNoticeUrl(id, message, tipo));
}

// Suspender o reactivar. Basta con profiles.status: un trigger (sql/55 de la app)
// lo aplica en el servidor y lo conserva aunque la persona borre la cuenta y vuelva.
export async function setUserStatus(formData) {
  const id = formData.get('id')?.toString();
  const status = formData.get('status')?.toString();
  if (!isUuid(id)) return finish(null, 'Usuario no válido.', 'error');

  const supabase = supabaseAdmin();
  const { data: profile, error: readError } = await supabase
    .from('profiles')
    .select('id, username, role, status')
    .eq('id', id)
    .maybeSingle();
  if (readError) return finish(id, readError.message, 'error');

  const problem = statusChangeError({ profile, status });
  if (problem) return finish(profile ? id : null, problem, 'error');

  // Se vuelve a exigir en la propia escritura, por si el rol cambia entre medias.
  let query = supabase.from('profiles').update({ status }).eq('id', id);
  if (status === 'banned') query = query.neq('role', 'admin');
  const { data: updated, error } = await query.select('id');
  if (error) return finish(id, error.message, 'error');
  if (!updated?.length) return finish(id, 'No se ha podido cambiar el estado.', 'error');

  return finish(
    id,
    status === 'banned' ? `@${profile.username} está suspendido.` : `@${profile.username} vuelve a estar activo.`,
    'ok',
  );
}
