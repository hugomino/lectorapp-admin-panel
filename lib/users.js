// Ayudas de la pestaña Usuarios (sin base de datos, para poder probarlas).

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const USER_STATUSES = ['active', 'banned'];

export function isUuid(value) {
  return typeof value === 'string' && UUID_RE.test(value);
}

// Lo que se busca: sin espacios alrededor, sin la @ inicial y con un tope de largo.
export function parseUserSearch(value) {
  if (typeof value !== 'string') return '';
  return value.trim().replace(/^@/, '').slice(0, 60);
}

// Patrón para ilike: los comodines que escriba el admin se buscan tal cual.
// PostgREST trata * como %, y no se puede escapar, así que se quita.
export function usernamePattern(search) {
  return `%${search.replace(/\*/g, '').replace(/[\\%_]/g, '\\$&')}%`;
}

// Aviso para un cambio de estado, o null si se puede hacer.
export function statusChangeError({ profile, status }) {
  if (!USER_STATUSES.includes(status)) return 'Estado no válido.';
  if (!profile) return 'Ese usuario ya no existe.';
  if (status === 'banned' && profile.role === 'admin') return 'No se puede suspender a un administrador.';
  return null;
}

export function userUrl(id) {
  return `/usuarios?${new URLSearchParams({ id })}`;
}

export function userNoticeUrl(id, aviso, tipo) {
  const params = new URLSearchParams(id ? { id, aviso, tipo } : { aviso, tipo });
  return `/usuarios?${params}`;
}
