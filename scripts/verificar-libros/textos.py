"""Mensajes al usuario que añadió el libro. PARA APROBAR POR EL CEO (D-2026-006: ninguna respuesta
automática a usuarios sin una decisión que la autorice; propuesta D-2026-038).

Llegan dentro de la app, en «Ayuda y soporte → Mis reportes», con el aviso de mensaje nuevo en Inicio y
en Ajustes (sql/33 de la app). El usuario contesta escribiendo en la misma conversación.
Sin enlaces (tampoco de Amazon), sin datos personales: solo el título del libro.
"""

PIDE_ISBN = {
    'es': ('¿Nos escribes aquí el ISBN de tu ejemplar? Está en la contraportada, encima del código de barras '
           '(empieza por 978 o 979), o en la página de créditos, al principio del libro. Si no tiene, dinos la '
           'editorial y el año que aparecen en esa página.'),
    'en': ('Could you reply here with the ISBN of your copy? You will find it on the back cover, above the barcode '
           '(it starts with 978 or 979), or on the copyright page at the start of the book. If there is none, tell us '
           'the publisher and year shown on that page.'),
}
CONFIRMA_ISBN = {
    'es': ('¿Nos confirmas aquí el ISBN de tu ejemplar, la editorial y el año? Están en la página de créditos, '
           'al principio del libro (el ISBN también está en la contraportada, encima del código de barras).'),
    'en': ('Could you confirm here the ISBN of your copy, the publisher and the year? They are on the copyright '
           'page at the start of the book (the ISBN is also on the back cover, above the barcode).'),
}
PIDE_FOTO = {
    'es': ('Si te resulta más fácil, mándanos una foto de la portada desde «Ayuda y soporte» → «Contactar con '
           'soporte», con la opción «Añadir una captura», y menciona el título del libro.'),
    'en': ('If it is easier, send us a photo of the cover from "Help and support" → "Contact support" using '
           '"Add a screenshot", and mention the book title.'),
}

MOTIVOS = {
    'ISBN_INVALIDO': {
        'es': 'Gracias por añadir «{titulo}» a LectorApp. Antes de mostrarlo a todos los lectores lo comprobamos, y el ISBN que tiene no parece correcto (puede que falte o sobre algún número).',
        'en': 'Thanks for adding "{titulo}" to LectorApp. We check every book before showing it to all readers, and its ISBN does not seem right (a digit may be missing or extra).',
    },
    'ISBN_DE_OTRO_LIBRO': {
        'es': 'Gracias por añadir «{titulo}» a LectorApp. Antes de mostrarlo a todos los lectores lo comprobamos, y su ISBN nos lleva a otro libro, así que no sabemos qué edición tienes.',
        'en': 'Thanks for adding "{titulo}" to LectorApp. We check every book before showing it to all readers, and its ISBN points to a different book, so we are not sure which edition you have.',
    },
    'SIN_COINCIDENCIAS': {
        'es': 'Gracias por añadir «{titulo}» a LectorApp. Antes de mostrarlo a todos los lectores lo comprobamos, y no lo hemos encontrado en los catálogos de libros que usamos.',
        'en': 'Thanks for adding "{titulo}" to LectorApp. We check every book before showing it to all readers, and we could not find it in the book catalogues we use.',
    },
    'SIN_PORTADA': {
        'es': 'Gracias por añadir «{titulo}» a LectorApp. Ya hemos comprobado sus datos, pero no encontramos la portada de tu edición.',
        'en': 'Thanks for adding "{titulo}" to LectorApp. Its details check out, but we could not find the cover of your edition.',
    },
}

CIERRE = {
    'es': 'Mientras tanto puedes seguir registrando tu lectura con normalidad. ¡Gracias por ayudarnos a tener un catálogo mejor!',
    'en': 'Meanwhile you can keep logging your reading as usual. Thanks for helping us build a better catalogue!',
}

VERIFICADO_TRAS_RESPUESTA = {
    'es': '¡Gracias! Con tu ayuda ya hemos verificado «{titulo}» y ya lo pueden encontrar todos los lectores.',
    'en': 'Thanks! With your help we have verified "{titulo}" and now every reader can find it.',
}


def idioma(lang):
    return 'es' if (lang or 'es').lower().startswith('es') else 'en'


def mensaje_peticion(motivo, titulo, lang):
    l = idioma(lang)
    partes = [MOTIVOS[motivo][l].format(titulo=titulo.strip())]
    if motivo == 'SIN_PORTADA':
        partes.append(PIDE_FOTO[l].replace('Si te resulta más fácil, m', 'M').replace('If it is easier, s', 'S'))
    else:
        partes.append(CONFIRMA_ISBN[l] if motivo == 'SIN_COINCIDENCIAS' else PIDE_ISBN[l])
        partes.append(PIDE_FOTO[l])
    partes.append(CIERRE[l])
    return '\n\n'.join(partes)


def mensaje_verificado(titulo, lang):
    return VERIFICADO_TRAS_RESPUESTA[idioma(lang)].format(titulo=titulo.strip())
