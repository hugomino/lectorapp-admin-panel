import { untaggedProductUrl } from '@/lib/amazonUrl';

// Enseña el enlace guardado, pero abre la ficha sin etiqueta: abrirlo desde el panel sería un clic propio.
// Los enlaces cortos no se pueden abrir sin generar ese clic, así que se muestran sin enlace.
export default function AmazonProductLink({ url }) {
  const href = untaggedProductUrl(url);
  if (!href) return <span>{url}</span>;
  return (
    <a href={href} target="_blank" rel="noreferrer" className="text-blue-600 underline">
      {url}
    </a>
  );
}
