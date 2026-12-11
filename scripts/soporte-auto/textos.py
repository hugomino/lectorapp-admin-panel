"""Plantillas de las respuestas automáticas, en español e inglés. PARA APROBAR POR EL CEO.

Solo admiten dos tipos de hueco, que el flujo rellena con valores ya validados:
  {libro}  título del libro pasado por seguridad.titulo_seguro (si no es seguro, una expresión genérica)
  {antes} / {ahora}  números de páginas validados
Nunca se copia aquí texto escrito por el usuario.
"""

FIRMA = {'es': 'Un saludo, el equipo de LectorApp.', 'en': 'Best wishes, the LectorApp team.'}
GENERICO = {'es': 'el libro que nos reportaste', 'en': 'the book you reported'}

T = {
    # ── Se ha corregido ────────────────────────────────────────────────────────────
    'corregido_paginas': {
        'es': ('¡Hola! Gracias por avisarnos. Hemos comprobado el número de páginas de {libro} con el ISBN '
               'de la edición y tenías razón: ya aparece con {ahora} páginas en lugar de {antes}. '
               'Si ya lo estabas leyendo, tu progreso no cambia.'),
        'en': ('Hi! Thanks for letting us know. We checked the page count of {libro} against the edition\'s '
               'ISBN and you were right: it now shows {ahora} pages instead of {antes}. '
               'If you were already reading it, your progress stays the same.'),
    },
    'corregido_titulo': {
        'es': ('¡Hola! Gracias por avisarnos. Hemos comprobado el título con el ISBN de la edición y lo hemos '
               'corregido: ahora aparece como {libro}.'),
        'en': ('Hi! Thanks for letting us know. We checked the title against the edition\'s ISBN and '
               'corrected it: it now shows as {libro}.'),
    },
    'corregido_autor': {
        'es': ('¡Hola! Gracias por avisarnos. Hemos comprobado el autor de {libro} con el ISBN de la edición '
               'y lo hemos corregido.'),
        'en': ('Hi! Thanks for letting us know. We checked the author of {libro} against the edition\'s ISBN '
               'and corrected it.'),
    },
    'portada_quitada': {
        'es': ('¡Hola! Gracias por avisarnos. Hemos quitado la portada que se veía en {libro}, así que ya no '
               'aparece. Cuando tengamos la portada correcta de tu edición, la pondremos.'),
        'en': ('Hi! Thanks for letting us know. We removed the cover that was showing on {libro}, so it no '
               'longer appears. Once we have the right cover for your edition, we will add it.'),
    },
    # ── No se corrige, y por qué ──────────────────────────────────────────────────
    'sin_respuesta': {
        'es': ('¡Hola! Como no hemos tenido noticias tuyas, cerramos este aviso sobre {libro} sin cambios, '
               'porque sin más datos no sabemos qué corregir. Si vuelves a ver algo mal, repórtalo de nuevo '
               'desde la ficha del libro y cuéntanos qué has visto.'),
        'en': ('Hi! Since we have not heard back from you, we are closing this report about {libro} without '
               'changes, because without more details we do not know what to fix. If you see something wrong '
               'again, report it from the book page and tell us what you saw.'),
    },
    'sin_cambios_necesarios': {
        'es': ('¡Hola! Gracias por avisarnos sobre {libro}. Lo hemos revisado y el dato que nos indicas ya '
               'está así en la ficha, así que no hay nada que cambiar. Si te referías a otra cosa, '
               'repórtalo de nuevo y cuéntanos qué has visto.'),
        'en': ('Hi! Thanks for telling us about {libro}. We checked it and the detail you mention is already '
               'like that on the book page, so there is nothing to change. If you meant something else, '
               'report it again and tell us what you saw.'),
    },
    # ── Hace falta más información ────────────────────────────────────────────────
    'pedir_detalle': {
        'es': ('¡Hola! Gracias por avisarnos sobre {libro}. El aviso nos llegó sin detalles: ¿qué has visto '
               'mal (la portada, el título, el autor, el número de páginas u otra cosa) y cuál sería el dato '
               'correcto? Respóndenos aquí y lo revisamos.'),
        'en': ('Hi! Thanks for telling us about {libro}. The report reached us without details: what looks '
               'wrong (the cover, title, author, page count or something else) and what would be correct? '
               'Reply here and we will look into it.'),
    },
    'pedir_edicion': {
        'es': ('¡Hola! Gracias por avisarnos sobre {libro}. Para saber qué edición tienes, ¿nos escribes aquí '
               'el ISBN de tu ejemplar? Está en la contraportada, encima del código de barras (empieza por 978 '
               'o 979), o en la página de créditos, al principio del libro. Con él lo revisamos.'),
        'en': ('Hi! Thanks for telling us about {libro}. To know which edition you have, could you reply here '
               'with the ISBN of your copy? It is on the back cover, above the barcode (it starts with 978 or '
               '979), or on the copyright page at the start of the book. With it we will check.'),
    },
    'pedir_detalle_app': {
        'es': ('¡Hola! Gracias por escribirnos. Para poder ayudarte, ¿nos cuentas un poco más? Qué estabas '
               'haciendo, en qué pantalla y qué esperabas que pasara. Respóndenos aquí.'),
        'en': ('Hi! Thanks for writing to us. So we can help, could you tell us a bit more? What you were '
               'doing, on which screen and what you expected to happen. Reply here.'),
    },
    # ── Dudas de uso con respuesta conocida (preguntas frecuentes) ────────────────
    'faq_anadir_manual': {
        'es': ('¡Hola! Gracias por escribirnos. Para añadir un libro a mano: ve a la pestaña «Buscar», escribe '
               'el título o el ISBN y, si no aparece, pulsa «Añadir libro manualmente», al final de los '
               'resultados. Rellena los datos de tu edición (los que llevan * son obligatorios) y, si quieres, '
               'añade una foto de la portada. Si algo no te funciona, respóndenos aquí.'),
        'en': ('Hi! Thanks for writing to us. To add a book by hand: go to the «Search» tab, type the title or '
               'the ISBN and, if it does not show up, tap «Add book manually» at the end of the results. Fill in '
               'your edition\'s details (the ones marked * are required) and, if you like, add a photo of the '
               'cover. If something does not work, reply here.'),
    },
}


AGRUPADOS = {
    'es': 'También hemos cerrado los otros avisos que nos enviaste sobre este libro, porque eran sobre lo mismo.',
    'en': 'We have also closed the other reports you sent about this book, as they were about the same thing.',
}


def mensaje(clave, idioma, libro=None, agrupados=False, **valores):
    idioma = idioma if idioma in ('es', 'en') else 'es'
    if libro:
        libro = f'«{libro}»' if idioma == 'es' else f'"{libro}"'
    texto = T[clave][idioma].format(libro=libro or GENERICO[idioma], **valores)
    if agrupados:
        texto = f'{texto} {AGRUPADOS[idioma]}'
    return f'{texto}\n\n{FIRMA[idioma]}'
