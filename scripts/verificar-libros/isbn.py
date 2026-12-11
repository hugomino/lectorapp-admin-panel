"""ISBN: limpiar, validar el dígito de control y convertir entre ISBN-10 e ISBN-13.

En Amazon, el ASIN de un libro impreso es su ISBN-10. Comprobado el 2026-12-11 con
los libros verificados de LectorApp: en 751 de 756 libros con ISBN 978 y enlace
/dp/<número>, el ASIN que sacó el robot es exactamente el ISBN-10 del ISBN-13.
Los ISBN 979 no tienen ISBN-10, así que no tienen ASIN deducible.
"""
import re


def limpiar(valor):
    """Quita guiones, espacios y prefijos. Devuelve '' si no queda nada útil."""
    if not valor:
        return ''
    s = re.sub(r'(?i)^\s*isbn(-1[03])?:?\s*', '', str(valor))
    s = re.sub(r'[\s\-‐-―.]', '', s).upper()
    return s


def valido10(s):
    if not re.fullmatch(r'\d{9}[\dX]', s or ''):
        return False
    total = sum((10 - i) * int(c) for i, c in enumerate(s[:9]))
    total += 10 if s[9] == 'X' else int(s[9])
    return total % 11 == 0


def valido13(s):
    if not re.fullmatch(r'97[89]\d{10}', s or ''):
        return False
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s[:12]))
    return (10 - total % 10) % 10 == int(s[12])


def a13(s):
    """ISBN-10 válido -> ISBN-13 (978). Si ya es un 13 válido, lo devuelve igual."""
    if valido13(s):
        return s
    if not valido10(s):
        return None
    base = '978' + s[:9]
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base))
    return base + str((10 - total % 10) % 10)


def a10(s):
    """ISBN-13 978 válido -> ISBN-10. Los 979 no tienen ISBN-10 (devuelve None)."""
    if valido10(s):
        return s
    if not valido13(s) or not s.startswith('978'):
        return None
    base = s[3:12]
    total = sum((10 - i) * int(c) for i, c in enumerate(base))
    control = (11 - total % 11) % 11
    return base + ('X' if control == 10 else str(control))


def analizar(isbn, isbn13):
    """Mira los dos campos de la ficha y devuelve el ISBN-13 a usar y los problemas.

    Devuelve dict: isbn13 (o None), isbn10 (o None), problemas (lista de etiquetas):
      SIN_ISBN, ISBN_INVALIDO (no pasa el dígito de control), ISBN_INCOHERENTE (isbn e isbn13 son libros distintos)
    """
    a, b = limpiar(isbn), limpiar(isbn13)
    problemas = []
    candidatos = []
    for v in (b, a):
        if not v:
            continue
        trece = a13(v)
        if trece:
            candidatos.append(trece)
        else:
            problemas.append('ISBN_INVALIDO')
    if not a and not b:
        problemas.append('SIN_ISBN')
    unicos = list(dict.fromkeys(candidatos))
    if len(unicos) > 1:
        problemas.append('ISBN_INCOHERENTE')
    elegido = unicos[0] if unicos else None
    return {
        'isbn13': elegido,
        'isbn10': a10(elegido) if elegido else None,
        'problemas': list(dict.fromkeys(problemas)),
    }


def buscar_en_texto(texto):
    """ISBN válidos que aparezcan en un texto libre (respuesta de un usuario). Devuelve ISBN-13."""
    encontrados = []
    for m in re.finditer(r'(?<![\dX])(?:97[89][\s\-]?)?(?:\d[\s\-]?){9}[\dXx](?![\dX])', texto or ''):
        trece = a13(limpiar(m.group(0)))
        if trece and trece not in encontrados:
            encontrados.append(trece)
    return encontrados
