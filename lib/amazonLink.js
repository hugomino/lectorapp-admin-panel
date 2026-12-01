import { supabaseAdmin } from '@/lib/supabaseAdmin';
import { parseAmazonLink } from '@/lib/amazonUrl';

// Guarda el enlace que pega el admin y deja el libro "a la espera del proceso": se borran los datos de Amazon
// anteriores (pueden ser de otro libro por un ISBN equivocado) y amazon_lookup_failed = true lo saca de la búsqueda
// por ISBN y de Verificación. El proceso leerá el enlace y, al traer los datos, el libro volverá a Verificación.
export async function saveManualAmazonLink(bookId, raw) {
  const parsed = parseAmazonLink(raw, process.env.AMAZON_AFFILIATE_TAG);
  if (parsed.error) return { error: parsed.error };

  const { data, error } = await supabaseAdmin()
    .from('books')
    .update({
      affiliate_url: parsed.url,
      amazon_title: null,
      amazon_author: null,
      amazon_isbn: null,
      amazon_cover_url: null,
      amazon_lookup_failed: true,
    })
    .eq('id', bookId)
    .select('id, title, confirmed');
  if (error) return { error: error.message };
  if (!data?.length) return { error: 'No se encontró el libro, no se ha guardado nada.' };
  return { ok: true, title: data[0].title, alreadyVerified: data[0].confirmed === true };
}
