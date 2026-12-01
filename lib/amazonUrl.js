// Enlaces de Amazon, sin base de datos (se prueba en amazonUrl.test.js). El mismo criterio está en
// scripts/amazon-enrich/amazonUrl.js para el script local: si cambia uno, cambia el otro.

// Enlaces cortos de afiliado. Abrirlos para saber a qué libro llevan cuenta como un clic propio: no se aceptan.
const SHORT_HOST = /(^|\.)(amzn\.(to|eu|com|asia)|a\.co|link\.amazon)$/i;
const ANY_AMAZON_HOST = /(^|\.)amazon\.(com?\.)?[a-z]{2,3}$/i;
const SPAIN_HOST = /^(www\.|m\.)?amazon\.es$/i;
const ASIN_IN_PATH = /\/(?:dp|gp\/product|gp\/aw\/d)\/([A-Za-z0-9]{10})(?:\/|$)/;
const ASIN = /^(B[A-Z0-9]{9}|\d{9}[\dX])$/;
const TAG = /^[a-z0-9-]{1,40}-21$/i;

export const AMAZON_LINK_PLACEHOLDER = 'https://www.amazon.es/dp/XXXXXXXXXX';

function toUrl(raw) {
  try {
    const url = new URL((raw || '').toString().trim());
    return ['http:', 'https:'].includes(url.protocol) ? url : null;
  } catch {
    return null;
  }
}

function asinOf(url) {
  const asin = url.pathname.match(ASIN_IN_PATH)?.[1].toUpperCase();
  return asin && ASIN.test(asin) ? asin : null;
}

// La ficha de amazon.es sin etiqueta, para abrirla sin generar un clic propio. null si no se puede saber el producto
// (enlace corto, de otra tienda o vacío).
export function untaggedProductUrl(raw) {
  const url = toUrl(raw);
  if (!url || !SPAIN_HOST.test(url.hostname)) return null;
  const asin = asinOf(url);
  return asin ? `https://www.amazon.es/dp/${asin}` : null;
}

// Enlace pegado por el admin -> https://www.amazon.es/dp/ASIN?tag=ETIQUETA, o { error }.
// Manda la etiqueta configurada; si aún no hay, se respeta la del enlace pegado.
export function parseAmazonLink(raw, configuredTag) {
  if (!(raw || '').toString().trim()) return { error: 'Pega el enlace de Amazon del libro.' };

  const url = toUrl(raw);
  if (!url) {
    return { error: 'Eso no es un enlace válido. Pega la dirección completa, empezando por https://' };
  }
  if (SHORT_HOST.test(url.hostname)) {
    return {
      error:
        'Los enlaces cortos (amzn.to, link.amazon…) no se pueden guardar. Abre el libro en Amazon.es y copia la dirección del navegador.',
    };
  }
  if (!SPAIN_HOST.test(url.hostname)) {
    return {
      error: ANY_AMAZON_HOST.test(url.hostname)
        ? 'Ese enlace es de otra tienda de Amazon. Pega el de amazon.es.'
        : 'Ese enlace no parece de Amazon.es.',
    };
  }
  const asin = asinOf(url);
  if (!asin) return { error: 'Ese enlace no lleva a la ficha de un libro. Debe contener /dp/ y su código.' };

  const tag = (configuredTag || '').trim() || url.searchParams.get('tag') || '';
  if (!TAG.test(tag)) {
    return { error: 'Falta la etiqueta de afiliado o no es válida (debe terminar en -21).' };
  }
  return { asin, tag, url: `https://www.amazon.es/dp/${asin}?tag=${tag}` };
}
