// Correcciones propuestas en un reporte de «Datos incorrectos»
// (content_reports.corrections, sql/44 de la app): una fila por campo marcado,
// con el valor actual del libro y el que propone el usuario.

const FIELDS = [
  { key: 'cover', label: 'Portada', current: (b) => b.cover_url },
  { key: 'title', label: 'Título', current: (b) => b.title },
  { key: 'author', label: 'Autor', current: (b) => b.author },
  { key: 'pages', label: 'Páginas', current: (b) => (b.pages == null ? null : String(b.pages)) },
  { key: 'synopsis', label: 'Sinopsis', current: (b) => clip(b.synopsis, 140) },
];

const EMPTY = '—';

function clip(text, max) {
  if (!text) return null;
  return text.length > max ? `${text.slice(0, max)}…` : text;
}

export function correctionRows(corrections, book) {
  if (!corrections || typeof corrections !== 'object' || Array.isArray(corrections)) return [];
  return FIELDS
    .filter((f) => Object.prototype.hasOwnProperty.call(corrections, f.key))
    .map((f) => {
      const proposed = String(corrections[f.key] ?? '').trim();
      return {
        key: f.key,
        label: f.label,
        current: (book && f.current(book)) || EMPTY,
        proposed: proposed || EMPTY,
      };
    });
}
