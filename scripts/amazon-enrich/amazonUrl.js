// La ficha de amazon.es sin etiqueta de afiliado, para leerla sin generar clics propios. null si no se puede saber el
// producto (enlace corto, de otra tienda o vacío). Mismo criterio que lib/amazonUrl.js; lo comprueba su test.
const SPAIN_HOST = /^(www\.|m\.)?amazon\.es$/i;
const ASIN_IN_PATH = /\/(?:dp|gp\/product|gp\/aw\/d)\/([A-Za-z0-9]{10})(?:\/|$)/;
const ASIN = /^(B[A-Z0-9]{9}|\d{9}[\dX])$/;

function untaggedProductUrl(raw) {
  let url;
  try {
    url = new URL((raw || '').toString().trim());
  } catch {
    return null;
  }
  if (!['http:', 'https:'].includes(url.protocol) || !SPAIN_HOST.test(url.hostname)) return null;
  const match = url.pathname.match(ASIN_IN_PATH);
  const asin = match ? match[1].toUpperCase() : null;
  return asin && ASIN.test(asin) ? `https://www.amazon.es/dp/${asin}` : null;
}

module.exports = { untaggedProductUrl };
