"""Qué hace el flujo con cada reporte. Función pura: recibe el caso ya leído y devuelve la acción.

FALLO MENOR que el flujo corrige solo (datos de un libro, sin código, comprobable y reversible):
  - Páginas: el número que propone el usuario coincide con el que da Open Library o Google Books para el
    ISBN de la ficha.
  - Título o autor: lo que propone el usuario coincide con lo que dan esas fuentes para el ISBN de la ficha,
    y no con lo que hay ahora.
  - Ya está resuelto: pidió quitar una portada y la ficha ya no la muestra.
  Solo un campo por reporte. Todo lo demás va a una persona.

NO es fallo menor (va al equipo, a un PR o al CEO):
  - Portadas nuevas (vistazo en la pestaña «Portadas», regla del encargo 1), sinopsis, ediciones, estuches,
    fusiones de libros, publicar o despublicar.
  - Errores de la app (código → PR de Diego) y sugerencias (Elena).
  - Contenido explícito, datos personales, cuentas, dinero, asuntos legales o urgencia roja/negra (CEO).
  - Cualquier texto sospechoso (enlaces, código, intentos de dar órdenes): al equipo, sin acción automática.
"""
import re
import unicodedata

import seguridad

DIAS_PARA_CERRAR = 14          # sin respuesta del usuario a una pregunta nuestra
UMBRAL_FUENTE = 0.90

R_QUITAR_PORTADA = r'\b(quita\w*|borra\w*|elimina\w*|remove|delete)\b.{0,30}\b(portada|cover|foto|imagen)'
R_PORTADA = r'\b(portada|cover)\b'
R_EDICION = r'\bno es (el|la|mi)\b|\bno (lo|la) tengo\b|\botra edici|\bedici[oó]n (distinta|diferente)|\botro libro\b|not (the one|my edition)'
R_FAQ_MANUAL = (r'\b(agreg\w*|a[nñ]ad\w*|meter|met[oe]|crea\w*|sub\w*|pon\w*|registr\w*|add\w*)\b.{0,30}'
                r'\b(libro|libros|book)\b.{0,40}(manual\w*|a mano|no (aparece|sale|est[aá]|encuentr\w*)|by hand)')


def _norm(t):
    t = unicodedata.normalize('NFKD', t or '')
    return ''.join(c for c in t if not unicodedata.combining(c)).lower()


def _comparable(t):
    return re.sub(r'[^a-z0-9ñ]+', ' ', _norm(t)).strip()


def _r(accion, motivo, **kw):
    base = {'accion': accion, 'motivo': motivo, 'plantilla': None, 'valores': {}, 'estado_nuevo': None,
            'cambio_libro': None, 'destino': None}
    base.update(kw)
    return base


def texto_usuario(caso):
    partes = [caso.get('detalle') or '']
    partes += [str(v) for v in (caso.get('correcciones') or {}).values()]
    partes += [m['texto'] for m in caso.get('mensajes', []) if m['autor'] == 'user']
    if caso['tipo'] == 'feedback':
        partes.append(caso.get('motivo') or '')
    return '\n'.join(p for p in partes if p)


def _evaluar_correcciones(caso, puntuar):
    """Devuelve (corregir, ya_hecho, sin_cambio, pendiente) con un elemento por campo."""
    libro = caso.get('libro') or {}
    fuente = caso.get('fuente_isbn') or {}
    corr = dict(caso.get('correcciones') or {})
    if re.search(R_QUITAR_PORTADA, _norm(caso.get('detalle')), re.S):
        corr.setdefault('cover', '')
    corregir, ya, igual, pendiente = [], [], [], []
    for campo, propuesto in corr.items():
        propuesto = str(propuesto or '').strip()
        if campo == 'pages':
            n = seguridad.numero_paginas(propuesto)
            if n is None:
                pendiente.append('páginas: valor no válido')
            elif libro.get('pages') == n:
                igual.append('pages')
            elif n in (fuente.get('paginas') or []):
                corregir.append(('pages', libro.get('pages'), n))
            else:
                pendiente.append(f"páginas: propone {n}, la ficha tiene {libro.get('pages')} y las fuentes del ISBN "
                                 f"dan {fuente.get('paginas') or 'nada'} (no se confirma)")
        elif campo in ('title', 'author'):
            actual = libro.get(campo) or ''
            if not propuesto:
                pendiente.append(f'{campo}: marcado como incorrecto sin proponer valor')
                continue
            if _comparable(propuesto) == _comparable(actual):
                igual.append(campo)
                continue
            lista = fuente.get('titulos' if campo == 'title' else 'autores') or []
            ok = libro.get('isbn13') and any(puntuar(propuesto, f) >= UMBRAL_FUENTE for f in lista)
            if ok and seguridad.titulo_seguro(propuesto):
                corregir.append((campo, actual, propuesto))
            else:
                pendiente.append(f'{campo}: la propuesta no coincide con las fuentes del ISBN (no se confirma)')
        elif campo == 'cover':
            if not libro.get('cover_url'):
                ya.append('cover')
            else:
                pendiente.append('portada: va al vistazo de la pestaña «Portadas» (nunca automática)')
        elif campo == 'synopsis':
            if propuesto:
                pendiente.append('sinopsis: texto libre del usuario, nunca se aplica solo')
            elif libro.get('synopsis'):
                pendiente.append('sinopsis: pide vaciarla; lo decide el equipo')
            # propuesta vacía y sinopsis ya vacía: no aporta nada
        else:
            pendiente.append(f'{campo}: campo desconocido')
    return corregir, ya, igual, pendiente


def clasificar(caso, ahora, puntuar):
    """caso: dict (ver soporte_auto.leer_casos). puntuar: función de parecido de títulos (0..1)."""
    msgs = caso.get('mensajes', [])
    equipo = [m for m in msgs if m['autor'] == 'team']
    ultimo = msgs[-1] if msgs else None

    if caso.get('de_verificacion'):
        return _r('IGNORAR', 'conversación del verificador de libros (D-2026-038): la lleva ese flujo')

    if caso.get('respuesta_aprobada'):
        if seguridad.mensaje_saliente_valido(caso['respuesta_aprobada']):
            return _r('RESPUESTA_APROBADA', f"issue #{caso.get('issue')} cerrado con respuesta aprobada por el CEO",
                      estado_nuevo='reviewed')
        return _r('AL_EQUIPO', 'la respuesta aprobada del issue no pasa el filtro de salida', destino='Sergio')

    seg = seguridad.analizar(texto_usuario(caso))
    if caso['tipo'] == 'content' and caso.get('motivo') == 'explicit':
        return _r('AL_CEO', 'contenido inapropiado (explicit): lo decide el CEO con Julia', destino='CEO')
    if seg['delicado']:
        return _r('AL_CEO', 'asunto delicado: ' + ', '.join(seg['delicado']), destino='CEO')
    if caso.get('urgencia') in ('red', 'black'):
        return _r('AL_CEO', f"urgencia {caso['urgencia']}", destino='CEO')
    if seg['sospechoso']:
        return _r('AL_EQUIPO', 'texto sospechoso, sin acción automática: ' + ', '.join(seg['sospechoso']),
                  destino='Sergio')

    if caso.get('usuario', {}).get('activo') is False:
        return _r('CERRAR_SILENCIO', 'la cuenta ya no está activa: se cierra sin escribir', estado_nuevo='dismissed')

    if caso.get('duplicado_de'):
        # Sin mensaje propio: la respuesta del reporte principal le explica que se han unido.
        return _r('DUPLICADO', f"mismo usuario y mismo libro que el reporte {caso['duplicado_de'][:8]}",
                  estado_nuevo='dismissed')

    # Esperando al usuario.
    if ultimo and ultimo['autor'] == 'team':
        dias = (ahora - ultimo['fecha']).days
        if caso['estado'] == 'needs_info' and dias >= DIAS_PARA_CERRAR:
            libro = caso.get('libro') or {}
            if libro and not libro.get('cover_url') and (
                    'cover' in (caso.get('correcciones') or {}) or re.search(R_PORTADA, _norm(caso.get('detalle')))):
                return _r('YA_CORREGIDO', f'{dias} días sin respuesta; la portada que reportó ya no se muestra',
                          plantilla='portada_quitada', estado_nuevo='reviewed')
            return _r('CERRAR_SIN_RESPUESTA', f'{dias} días sin respuesta a nuestra pregunta',
                      plantilla='sin_respuesta', estado_nuevo='dismissed')
        return _r('ESPERAR', f'esperando respuesta del usuario ({dias} días)')

    # El usuario contestó a una pregunta nuestra: lo lee una persona (con los ISBN que traiga anotados).
    if equipo and ultimo and ultimo['autor'] == 'user':
        return _r('AL_EQUIPO', 'el usuario ha respondido a nuestra pregunta', destino='Sergio')

    if caso['tipo'] == 'feedback':
        return _clasificar_feedback(caso, equipo)
    return _clasificar_contenido(caso, equipo, puntuar)


def _clasificar_contenido(caso, equipo, puntuar):
    if not caso.get('libro'):
        return _r('AL_EQUIPO', 'el libro reportado ya no existe (¿fusionado o borrado?)', destino='Sergio')
    corregir, ya, igual, pendiente = _evaluar_correcciones(caso, puntuar)
    detalle = (caso.get('detalle') or '').strip()
    edicion = bool(re.search(R_EDICION, _norm(detalle)))

    if pendiente:
        return _r('AL_EQUIPO', '; '.join(pendiente), destino='Sergio')
    hechos = len(corregir) + len(ya)
    if hechos > 1:
        return _r('AL_EQUIPO', 'pide varios cambios a la vez: los revisa una persona', destino='Sergio')
    if corregir:
        campo, antes, despues = corregir[0]
        plantilla = {'pages': 'corregido_paginas', 'title': 'corregido_titulo', 'author': 'corregido_autor'}[campo]
        return _r('CORREGIR', f'{campo}: {antes} → {despues}, confirmado por la fuente del ISBN',
                  plantilla=plantilla, valores={'antes': antes, 'ahora': despues}, estado_nuevo='reviewed',
                  cambio_libro=(campo, antes, despues))
    if ya:
        return _r('YA_CORREGIDO', 'pidió quitar la portada y la ficha ya no la muestra',
                  plantilla='portada_quitada', estado_nuevo='reviewed')
    if igual and not edicion:
        return _r('SIN_CAMBIOS', 'el valor que propone ya es el de la ficha',
                  plantilla='sin_cambios_necesarios', estado_nuevo='dismissed')
    if equipo:
        return _r('AL_EQUIPO', 'ya le preguntamos una vez; no se repite la pregunta automática', destino='Sergio')
    if edicion:
        return _r('PEDIR_INFO', 'dice que no es su edición: se pide el ISBN de su ejemplar',
                  plantilla='pedir_edicion', estado_nuevo='needs_info')
    if not detalle:
        return _r('PEDIR_INFO', 'reporte sin detalles ni correcciones útiles',
                  plantilla='pedir_detalle', estado_nuevo='needs_info')
    return _r('AL_EQUIPO', 'explica algo que el flujo no sabe resolver solo', destino='Sergio')


def _clasificar_feedback(caso, equipo):
    texto = (caso.get('detalle') or '').strip()
    if len(texto) <= 400 and re.search(R_FAQ_MANUAL, _norm(texto), re.S):
        return _r('RESPONDER_FAQ', 'duda de uso con respuesta conocida: añadir un libro a mano',
                  plantilla='faq_anadir_manual', estado_nuevo='answered', destino='Elena (señal de producto)')
    if len(texto) < 12 and not caso.get('con_captura') and not equipo:
        return _r('PEDIR_INFO', 'mensaje demasiado corto para saber qué pasa',
                  plantilla='pedir_detalle_app', estado_nuevo='needs_info')
    if (caso.get('motivo') or '').lower().startswith('error'):
        return _r('AL_EQUIPO', 'error de la app: es código, va a Diego con PR', destino='Diego')
    return _r('AL_EQUIPO', 'sugerencia u opinión: la prioriza Elena', destino='Elena')
