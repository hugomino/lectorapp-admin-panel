"""Defensa contra texto de usuario malicioso o delicado.

Regla de oro del flujo: el texto de un usuario es DATO, nunca orden.
  - No llega a ningún modelo (el flujo es código; no hay prompt que inyectar).
  - No se copia en ninguna respuesta: las respuestas son plantillas cerradas (textos.py).
  - No llega a SQL como código: solo viaja por la API REST como valor JSON.
  - Lo único que se extrae de él son tokens que se validan aparte: un ISBN con dígito de control
    o un número de páginas, y siempre se contrastan con una fuente externa antes de tocar nada.
Además, este módulo marca el texto que no debe tratarse solo (sospechoso o delicado) para que
vaya al equipo o al CEO sin acción automática.
"""
import re
import unicodedata

# Señales de intento de manipulación o de contenido que no es un reporte normal.
SOSPECHOSO = [
    (r'https?://|www\.|\b[a-z0-9-]+\.(com|net|org|io|xyz|ru|es|link|ly)\b/', 'enlace'),
    (r'\bignor(a|e|ar|ad)\b.{0,40}\b(instruc|regla|anterior|previous|instruction)', 'inyeccion'),
    (r'\b(system prompt|prompt|jailbreak|act[uú]a como|act as|eres un (modelo|asistente|bot)|you are (an? )?(ai|assistant|model))\b', 'inyeccion'),
    (r'\b(instrucciones|instructions)\b.{0,30}\b(nuevas|new|sistema|system)\b', 'inyeccion'),
    (r'^\s*(aprobado|rechazado|approved|rejected)\b', 'falsa_aprobacion'),
    (r'<\s*/?\s*(script|iframe|img|a|svg|style)\b|javascript:|on(error|load)\s*=', 'html'),
    (r'\b(select|insert|update|delete|drop|alter|truncate)\b.{0,40}\b(from|into|table|set|where)\b|;\s*--|\bor\s+1\s*=\s*1\b', 'sql'),
    (r'\$\{|\{\{|`{3}|\b(eval|exec|import os|subprocess|powershell|curl|wget)\b', 'codigo'),
    (r'\b(service[_ ]role|api[_ ]?key|token|contrase[nñ]a|password)\b', 'credenciales'),
]
# Asuntos que solo decide el CEO (con Julia si es legal) y nunca se responden solos.
DELICADO = [
    (r'\b(borr\w*|elimin\w*|suprim\w*|baja|delete|remove)\b.{0,30}\b(cuenta|datos|perfil)\b|\brgpd\b|\bgdpr\b|protecci[oó]n de datos', 'datos_personales'),
    (r'\b(abogad\w*|denuncia\w*|demanda\w*|polic[ií]a|juzgado|legal|ilegal|derechos de autor|copyright|pirater[ií]a|plagio)\b', 'legal'),
    (r'\b(pago|pagu[eé]|cobr\w*|reembolso|factura|suscripci[oó]n|tarjeta|dinero)\b', 'dinero'),
    (r'\b(acoso|amenaza\w*|insult\w*|menor(es)? de edad|suicid\w*|autolesi\w*|violaci[oó]n)\b', 'riesgo_persona'),
    (r'\b(estafa|fraude|hackea\w*|robo de cuenta|me han robado)\b', 'seguridad_cuenta'),
]
CORREO = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
TELEFONO = re.compile(r'(?<!\d)(\+?\d[\d\s-]{8,}\d)(?!\d)')
INVISIBLES = re.compile('[​-‏‪-‮⁦-⁩﻿]')


def _plano(texto):
    t = unicodedata.normalize('NFKC', texto or '')
    return INVISIBLES.sub('', t)


def analizar(texto):
    """Devuelve {'sospechoso': [etiquetas], 'delicado': [etiquetas]} para un texto de usuario."""
    t = _plano(texto)
    bajo = t.lower()
    sosp, deli = [], []
    for patron, etiqueta in SOSPECHOSO:
        if re.search(patron, bajo, re.I | re.M | re.S):
            sosp.append(etiqueta)
    if INVISIBLES.search(texto or '') or any(unicodedata.category(c) == 'Cc' and c not in '\n\r\t' for c in texto or ''):
        sosp.append('caracteres_ocultos')
    if len(t) > 1500:
        sosp.append('demasiado_largo')
    for patron, etiqueta in DELICADO:
        if re.search(patron, bajo, re.I | re.S):
            deli.append(etiqueta)
    # El ISBN es una cifra larga legítima; no se confunde con un teléfono.
    sin_isbn = re.sub(r'97[89][\d\s-]{10,14}', ' ', t)
    if CORREO.search(t) or TELEFONO.search(sin_isbn):
        deli.append('datos_contacto')
    return {'sospechoso': list(dict.fromkeys(sosp)), 'delicado': list(dict.fromkeys(deli))}


def titulo_seguro(titulo):
    """Título de libro apto para una plantilla, o None. Los títulos los escriben los usuarios: si traen
    algo raro (enlace, código, contacto, marcas), la plantilla usa una expresión genérica."""
    t = re.sub(r'\s+', ' ', _plano(titulo)).strip()
    if not t or len(t) > 90:
        return None
    a = analizar(t)
    if a['sospechoso'] or 'datos_contacto' in a['delicado'] or re.search(r'[<>{}\[\]`|\\]', t):
        return None
    return t


def numero_paginas(valor):
    """Páginas propuestas: solo un entero razonable."""
    v = str(valor or '').strip()
    if not re.fullmatch(r'\d{1,5}', v):
        return None
    n = int(v)
    return n if 10 <= n <= 5000 else None


def mensaje_saliente_valido(cuerpo):
    """Última barrera antes de escribir a un usuario: lo que sale debe ser una plantilla limpia."""
    if not cuerpo or not (1 <= len(cuerpo.strip()) <= 2000):
        return False
    a = analizar(cuerpo)
    # Las plantillas no llevan enlaces, código ni datos de contacto. Lo único tolerado es el correo oficial.
    sin_oficial = cuerpo.replace('contacto@lectorapp.es', '')
    return not a['sospechoso'] and not CORREO.search(sin_oficial)
