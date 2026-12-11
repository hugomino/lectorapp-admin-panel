"""¿El libro que devuelve una fuente es el que escribió el usuario? Comparación de título y autor."""
import re
import unicodedata
from difflib import SequenceMatcher

VACIAS = {
    'el', 'la', 'los', 'las', 'un', 'una', 'de', 'del', 'y', 'e', 'en', 'a', 'o', 'the', 'of', 'and', 'an',
    'le', 'les', 'des', 'il', 'lo', 'di', 'da', 'por', 'para', 'con', 'to', 'in',
}
AUTOR_COMODIN = {'', 'varios', 'varios autores', 'anonimo', 'sin especificar', 'desconocido', 'autor', 'n/a', 'na'}


def normalizar(texto):
    t = unicodedata.normalize('NFKD', texto or '')
    t = ''.join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', t)          # (edición especial), [Spanish edition]
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def palabras(texto):
    return [p for p in normalizar(texto).split() if p not in VACIAS]


def puntuar_titulo(usuario, fuente):
    """0..1. Combina parecido de cadena y cuántas palabras del más corto están en el otro.
    Tiene en cuenta subtítulos: «Dune» frente a «Dune: Las crónicas de Dune 1» puntúa alto."""
    a, b = normalizar(usuario), normalizar(fuente)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = SequenceMatcher(None, a, b).ratio()
    pa, pb = set(palabras(usuario)), set(palabras(fuente))
    if not pa or not pb:
        return ratio
    corto, largo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
    contenido = len(corto & largo) / len(corto)
    # Si el título de una fuente empieza por el del usuario (o al revés), es el mismo con subtítulo.
    prefijo = 1.0 if (b.startswith(a) or a.startswith(b)) and min(len(a), len(b)) >= 4 else 0.0
    return round(max(ratio, contenido * 0.95, prefijo * 0.95), 3)


def numeros(texto):
    """Números de volumen del título («Bridgerton 3», «Torres de Malory 4»)."""
    # Sin quitar paréntesis: «(Bridgerton 4)» o «(Dímelo 2)» dicen el tomo.
    t = unicodedata.normalize('NFKD', texto or '').lower()
    return set(re.findall(r'(?<![\d.,])\d{1,2}(?![\d.,])', t))


def autor_comodin(autor):
    return normalizar(autor) in AUTOR_COMODIN


def puntuar_autor(usuario, autores_fuente):
    """1.0 si comparten un apellido (palabra de 3+ letras), 0.0 si no, None si no hay con qué comparar."""
    if autor_comodin(usuario) or not autores_fuente:
        return None
    pu = {p for p in palabras(usuario) if len(p) >= 3}
    pf = set()
    for a in autores_fuente:
        pf |= {p for p in palabras(a) if len(p) >= 3}
    if not pu or not pf:
        return None
    if pu & pf:
        return 1.0
    # Errores de tecleo: «Hazelwod» frente a «Hazelwood».
    for x in pu:
        for y in pf:
            if len(x) >= 5 and SequenceMatcher(None, x, y).ratio() >= 0.85:
                return 0.8
    return 0.0
