"""Parte AUTOMÁTICA de la regla de portada válida (Cuartel General:
proyectos/lectorapp/soporte/portadas-2026-12-11/regla-portada-valida.md).

Lo que el código no ve (foto de un ejemplar, libro en 3D, pegatina, otra obra, relleno tipográfico)
NO se decide aquí: el libro queda con cover_confirmed_at = NULL y aparece en la pestaña «Portadas»
del panel para un vistazo humano. Así no se gasta suscripción en mirar imágenes.
"""
import io
from urllib.parse import urlparse

import numpy as np
from PIL import Image


def comprobar_bytes(datos):
    """Devuelve dict: ancho, alto, fallos (lista), nivel ('valida'|'aceptable'|'mejorable'|'no_valida')."""
    try:
        im = Image.open(io.BytesIO(datos))
        im.load()
    except Exception:
        return {'ancho': 0, 'alto': 0, 'fallos': ['NO_ES_IMAGEN'], 'nivel': 'no_valida'}
    im = im.convert('RGB')
    w, h = im.size
    fallos = []
    if w < 200:
        fallos.append('INUTIL')
    elif w < 400:
        fallos.append('BAJARES')
    r = w / h if h else 0
    if not 0.5 <= r <= 1.05:
        fallos.append('FORMATO')
    a = np.asarray(im.resize((max(1, w // 2), max(1, h // 2)))).astype(int) if w > 600 else np.asarray(im).astype(int)
    blanco = (np.abs(a - 255).sum(axis=2) < 60)
    if blanco.mean() > 0.92:
        fallos.append('RELLENO')
    ys, xs = np.where(~blanco)
    if len(xs):
        caja = (xs.max() + 1 - xs.min()) * (ys.max() + 1 - ys.min())
        if caja / blanco.size < 0.80 and blanco.mean() > 0.10:
            fallos.append('MARGENES')
    if a.std() < 12:
        fallos.append('SIN_CONTRASTE')
    # Maqueta 3D de tienda (libro de pie con lomo o canto sobre fondo blanco): casi todo el borde de la imagen
    # es blanco. En la prueba del 2026-12-11 atrapó las 5 maquetas de 17 sin marcar ninguna portada plana
    # (una plana de fondo blanco dio 0,76). No ve las fotos de ejemplares: eso sigue siendo del vistazo.
    borde = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    if (np.abs(borde - 255).sum(axis=1) < 45).mean() >= 0.85 and 'RELLENO' not in fallos:
        fallos.append('POSIBLE_3D')
    if 'INUTIL' in fallos or 'NO_ES_IMAGEN' in fallos or 'RELLENO' in fallos or 'SIN_CONTRASTE' in fallos:
        nivel = 'no_valida'
    elif 'BAJARES' in fallos or 'MARGENES' in fallos or 'FORMATO' in fallos:
        nivel = 'mejorable'
    elif w < 500:
        nivel = 'aceptable'
    else:
        nivel = 'valida'
    return {'ancho': w, 'alto': h, 'fallos': fallos, 'nivel': nivel}


ORDEN_NIVEL = {'valida': 3, 'aceptable': 2, 'mejorable': 1, 'no_valida': 0}


def origen(url):
    """Clasifica de dónde viene una portada (para la regla: una foto de usuario nunca es portada oficial)."""
    if not url:
        return 'ninguna'
    host = urlparse(url).netloc
    ruta = urlparse(url).path
    if '/images/I/01GmVhVRioL.' in ruta:
        return 'relleno'          # «No hay imagen disponible» de Amazon
    if 'openlibrary.org' in host or 'archive.org' in host:
        return 'open_library'
    if 'amazon' in host or 'media-amazon' in host or 'ssl-images-amazon' in host:
        return 'amazon'
    if 'penguinrandomhouse' in host:
        return 'editorial'
    if host.endswith('.supabase.co') and '/book-covers/' in ruta:
        partes = ruta.split('/book-covers/', 1)[1].split('/')
        if partes and partes[0] == 'catalog':
            return 'copia_propia'
        return 'usuario'          # book-covers/<uuid del usuario>/... = subida desde el móvil
    if 'googleapis.com' in host or 'books.google' in host:
        return 'google_books'
    return 'otra'
