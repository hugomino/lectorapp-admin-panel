"""Decisión por libro. Función pura: recibe la ficha y lo que dijeron las fuentes; no consulta nada.

Resultados (estado):
  VERIFICADO        datos comprobados por ISBN/ASIN y portada que pasa lo automático -> se publica
                    (confirmed = true). Solo con publicar_sin_vistazo; la portada sigue pendiente del
                    vistazo humano en la pestaña «Portadas» del panel (foto, 3D, pegatina...).
  LISTO_PARA_VISTAZO  igual, pero sin publicar: se publica al confirmar la portada en el panel
                    (por defecto, y siempre que la portada parezca una maqueta 3D).
  CONTACTAR         ISBN inválido, ISBN de otro libro, sin coincidencias o sin ninguna portada:
                    se escribe al usuario que lo añadió (motivo en `contactar`).
  REVISION_EQUIPO   dudoso pero no es culpa clara del dato del usuario (título parecido a medias,
                    edición del enlace distinta, autor que no casa...): va al panel, sin escribir a nadie.
  YA_PUBLICADO_OK   libro ya publicado por el disparador de Open Library que pasa todo.
  YA_PUBLICADO_REVISAR  libro ya publicado con algún problema: aviso al equipo; nunca se despublica solo.
"""
from coincidencia import autor_comodin, numeros, puntuar_autor, puntuar_titulo
from portada import ORDEN_NIVEL

UMBRAL_TITULO_OK = 0.80
UMBRAL_TITULO_OTRO = 0.45


def _titulo_completo(f):
    return (f.get('titulo') or '') + ((': ' + f['subtitulo']) if f.get('subtitulo') else '')


def puntuar_ficha(libro, ficha):
    t = max(puntuar_titulo(libro['title'], ficha['titulo']), puntuar_titulo(libro['title'], _titulo_completo(ficha)))
    nu, nf = numeros(libro['title']), numeros(_titulo_completo(ficha))
    if nu and nf and not (nu & nf):
        t = min(t, 0.3)            # «Bridgerton 3» no es «Bridgerton 4»: es otro libro de la saga
    # Open Library a veces tiene el título como nombre de autor («Orgullo y prejuicio» de «Orgullo y prejuicio»).
    autores = [a for a in ficha.get('autores') or [] if puntuar_titulo(a, ficha['titulo']) < 0.9]
    return t, puntuar_autor(libro.get('author'), autores)


def decidir(libro, isbn_info, ol, gb, busqueda, portadas, enlace_actual_asin, amazon=None, amazon_otra_edicion=None,
            publicar_sin_vistazo=False):
    """
    libro: fila de books (title, author, confirmed, confirmation_method, affiliate_url, cover_url...)
    isbn_info: isbn.analizar(...)
    ol, gb: ficha por ISBN de Open Library / Google Books (None = la fuente falló; {'no_existe':True})
    busqueda: resultados de Open Library por título y autor (lista) o None
    portadas: lista de candidatas evaluadas [{url, origen, nivel, ancho, fallos, actual(bool)}]
    enlace_actual_asin: ASIN del affiliate_url actual (o None)
    amazon: {'titulo','autor'} guardados por el robot en la ficha (amazon_title/amazon_author) o None
    """
    notas, motivos = [], []
    cambios = {}
    contactar = None
    isbn13, isbn10 = isbn_info['isbn13'], isbn_info['isbn10']
    publicado = libro.get('confirmed') is True

    # 1. ISBN ---------------------------------------------------------------
    if 'SIN_ISBN' in isbn_info['problemas'] or ('ISBN_INVALIDO' in isbn_info['problemas'] and not isbn13):
        motivos.append('ISBN_INVALIDO' if 'ISBN_INVALIDO' in isbn_info['problemas'] else 'SIN_ISBN')
        contactar = 'ISBN_INVALIDO'
    if 'ISBN_INCOHERENTE' in isbn_info['problemas']:
        motivos.append('ISBN_INCOHERENTE')

    # Fichas por ISBN: Open Library, Google Books y lo que el robot de Amazon YA guardó en la ficha
    # (amazon_title de la búsqueda por ISBN; no se consulta Amazon de nuevo).
    fichas = [f for f in (ol, gb) if f and not f.get('no_existe') and f.get('titulo')] if isbn13 else []
    if isbn13 and amazon and amazon.get('titulo'):
        fichas.append({'fuente': 'amazon_guardado', 'titulo': amazon['titulo'],
                       'autores': [amazon['autor']] if amazon.get('autor') else []})
    puntuadas = [(f,) + puntuar_ficha(libro, f) for f in fichas]
    buenas = [x for x in puntuadas if x[1] >= UMBRAL_TITULO_OK and x[2] != 0.0]
    # Otro libro: título distinto y otro autor, o título muy distinto aunque sea del mismo autor
    # (otro tomo de la saga, «Alas de sangre» frente a «Alas de hierro»).
    otras = [x for x in puntuadas if x[1] < UMBRAL_TITULO_OTRO and (x[2] != 1.0 or x[1] <= 0.3)]
    ficha, t_score, a_score = (max(buenas or puntuadas, key=lambda x: x[1]) if puntuadas else (None, None, None))
    fuentes_caidas = isbn13 and ol is None and gb is None and not fichas

    # 2. ¿El ISBN es de este libro? ------------------------------------------
    datos_ok = False
    nivel = None
    isbn_propuesto = None
    if contactar is None and isbn13:
        if not fichas:
            motivos.append('FUENTES_NO_RESPONDEN' if fuentes_caidas else 'ISBN_NO_ENCONTRADO')
        elif buenas:
            datos_ok = True
            nivel = 'por ISBN' if ficha['fuente'] != 'amazon_guardado' else 'por ASIN'
            notas.append(f"{nivel} en {ficha['fuente']}: «{ficha['titulo']}» (título {t_score:.2f}"
                         + (f", autor {a_score:.1f}" if a_score is not None else ', autor sin comparar') + ')')
            if otras:
                motivos.append('FUENTES_SE_CONTRADICEN')
                notas.append('otra fuente dice «' + otras[0][0]['titulo'] + '» (' + otras[0][0]['fuente'] + ')')
        elif len(otras) == len(puntuadas):
            motivos.append('ISBN_DE_OTRO_LIBRO')
            notas.append(f"el ISBN es de «{otras[0][0]['titulo']}» según {otras[0][0]['fuente']}")
            contactar = 'ISBN_DE_OTRO_LIBRO'
            # Pista para el equipo: si el robot ya guardó un enlace a un ISBN-10 distinto cuyo título sí casa.
            if amazon_otra_edicion and puntuar_titulo(libro['title'], amazon_otra_edicion.get('titulo') or '') >= UMBRAL_TITULO_OK:
                isbn_propuesto = amazon_otra_edicion['isbn13']
                notas.append(f"el enlace guardado es de otra edición con el mismo título: ISBN {isbn_propuesto}")
        else:
            motivos.append('COINCIDENCIA_DUDOSA')
            notas.append(f"por ISBN: «{ficha['titulo']}» / {', '.join(ficha.get('autores') or []) or '-'} "
                         f"según {ficha['fuente']} (título {t_score:.2f}, autor {a_score})")

    # 3. Sin ficha por ISBN: ¿existe la obra con ese título y autor? ------------------
    if contactar is None and not fichas and 'FUENTES_NO_RESPONDEN' not in motivos:
        mejor = None
        for r in busqueda or []:
            ts = puntuar_titulo(libro['title'], r['titulo'])
            au = puntuar_autor(libro.get('author'), r['autores'])
            if ts >= UMBRAL_TITULO_OK and au == 1.0 and (mejor is None or ts > mejor[0]):
                mejor = (ts, r)
        if mejor and isbn13:
            # La obra existe con ese autor y el ISBN pasa el dígito de control: lo normal es una edición
            # que no está en los catálogos (muy frecuente en México, Colombia, Perú...). No se molesta al
            # usuario: va al panel con nivel «solo título».
            r = mejor[1]
            nivel = 'solo título'
            motivos.append('EDICION_NO_CATALOGADA')
            notas.append(f"la obra existe: «{r['titulo']}» ({', '.join(r['autores'][:2])}); "
                         f"esta edición (ISBN) no está en Open Library ni en lo guardado de Amazon")
        else:
            contactar = 'SIN_COINCIDENCIAS'
            motivos.append('SIN_COINCIDENCIAS')

    if autor_comodin(libro.get('author')):
        motivos.append('AUTOR_VACIO')

    # 4. Portada ----------------------------------------------------------------
    actual = next((p for p in portadas if p.get('actual')), None)
    # Una maqueta 3D no sustituye a una portada que ya existe (regla: nunca peor que la actual).
    oficiales = [p for p in portadas if p['origen'] in ('open_library', 'editorial', 'amazon') and p['nivel'] != 'no_valida'
                 and (p.get('actual') or not actual or 'POSIBLE_3D' not in p.get('fallos', []))]
    mejor_oficial = max(oficiales, key=lambda p: (ORDEN_NIVEL[p['nivel']], p['ancho']), default=None)
    portada_ok = False
    if mejor_oficial and (not actual or actual['origen'] == 'usuario' or actual['nivel'] == 'no_valida'
                          or ORDEN_NIVEL[mejor_oficial['nivel']] > ORDEN_NIVEL[actual['nivel']]
                          or (ORDEN_NIVEL[mejor_oficial['nivel']] == ORDEN_NIVEL[actual['nivel']]
                              and mejor_oficial['ancho'] >= actual['ancho'] * 1.3)):
        if not actual or mejor_oficial['url'] != actual['url']:
            if not mejor_oficial.get('actual'):
                cambios['cover_url'] = mejor_oficial['url']
                if mejor_oficial['origen'] in ('open_library', 'amazon'):
                    cambios['cover_source'] = mejor_oficial['origen']
                notas.append(f"portada {mejor_oficial['origen']} {mejor_oficial['ancho']} px ({mejor_oficial['nivel']})"
                             + (f" en vez de la actual {actual['origen']} {actual['ancho']} px" if actual else ''))
        portada_ok = True
    elif actual and actual['origen'] != 'usuario' and actual['nivel'] != 'no_valida':
        portada_ok = True
    foto_usuario_usable = bool(actual and actual['origen'] == 'usuario' and actual['nivel'] != 'no_valida')
    if not portada_ok and foto_usuario_usable:
        # Regla: una foto de usuario solo vale si, mirada, es la cubierta plana y no hay otra fuente.
        # El código no puede mirarla: va a la pestaña «Portadas» del panel. No se escribe al usuario.
        motivos.append('SOLO_FOTO_DE_USUARIO')
    elif not portada_ok:
        motivos.append('SIN_PORTADA_VALIDA')
    elif (cambios.get('cover_url') and mejor_oficial and mejor_oficial['nivel'] == 'mejorable') or \
         (not cambios.get('cover_url') and actual and actual['nivel'] == 'mejorable'):
        motivos.append('PORTADA_MEJORABLE')

    # 5. Enlace de afiliado (sin tocar Amazon) -----------------------------------
    if isbn10 and datos_ok:
        if not libro.get('affiliate_url'):
            cambios['affiliate_url'] = f'https://www.amazon.es/dp/{isbn10}?tag={{TAG}}'
            notas.append(f'enlace /dp/{isbn10} construido con el ISBN-10')
        elif enlace_actual_asin and enlace_actual_asin != isbn10:
            motivos.append('ENLACE_DE_OTRA_EDICION' if not enlace_actual_asin.startswith('B') else 'ENLACE_A_ASIN_B')
            notas.append(f'el enlace actual apunta a {enlace_actual_asin}, el ISBN-10 es {isbn10}')
    elif isbn13 and isbn13.startswith('979') and datos_ok and not libro.get('affiliate_url'):
        motivos.append('SIN_ENLACE_979')
        notas.append('ISBN 979 sin ISBN-10: el enlace hay que ponerlo a mano en el panel')

    # 6. Estado final -------------------------------------------------------------
    problemas_equipo = {'COINCIDENCIA_DUDOSA', 'ISBN_INCOHERENTE', 'ENLACE_DE_OTRA_EDICION', 'AUTOR_VACIO',
                        'FUENTES_NO_RESPONDEN', 'FUENTES_SE_CONTRADICEN', 'SOLO_FOTO_DE_USUARIO',
                        'EDICION_NO_CATALOGADA'}
    if publicado:
        graves = set(motivos) & (problemas_equipo | {'ISBN_DE_OTRO_LIBRO', 'ISBN_INVALIDO', 'SIN_ISBN',
                                                     'SIN_COINCIDENCIAS', 'SIN_PORTADA_VALIDA', 'SOLO_FOTO_DE_USUARIO',
                                                     })
        estado = 'YA_PUBLICADO_REVISAR' if graves else 'YA_PUBLICADO_OK'
        contactar = None      # a quien ya tiene su libro publicado no se le escribe por esto
    elif contactar:
        estado = 'CONTACTAR'
    elif 'SIN_PORTADA_VALIDA' in motivos and (datos_ok or nivel == 'solo título') \
            and not set(motivos) & (problemas_equipo - {'EDICION_NO_CATALOGADA'}):
        estado, contactar = 'CONTACTAR', 'SIN_PORTADA'      # el libro es real pero no hay ninguna imagen
    elif not datos_ok or set(motivos) & problemas_equipo:
        estado = 'REVISION_EQUIPO'
    else:
        estado = 'VERIFICADO'
        cambios.update({'confirmed': True, 'confirmation_method': 'auto_verificacion'})

    elegida = next((p for p in portadas if p['url'] == (cambios.get('cover_url') or (actual or {}).get('url'))), None)
    if elegida and 'POSIBLE_3D' in elegida.get('fallos', []):
        motivos.append('POSIBLE_3D')
    if estado == 'VERIFICADO':
        notas.insert(0, f'nivel de comprobación: {nivel}')
        if not publicar_sin_vistazo or 'POSIBLE_3D' in motivos:
            # Datos, enlace y portada propuesta quedan puestos; se publica al confirmar la portada en el panel
            # (pestaña «Portadas»), que es donde una persona ve si es foto, 3D o pegatina.
            estado = 'LISTO_PARA_VISTAZO'
            cambios.pop('confirmed', None)
    if estado in ('REVISION_EQUIPO', 'CONTACTAR', 'YA_PUBLICADO_REVISAR'):
        # No se publica nada; solo se rellena lo que es seguro y útil para el panel.
        cambios = {k: v for k, v in cambios.items() if k == 'affiliate_url'} if datos_ok else {}

    return {
        'estado': estado,
        'motivos': list(dict.fromkeys(motivos)),
        'contactar': contactar,
        'cambios': cambios,
        'notas': notas,
        'isbn13': isbn13,
        'isbn_propuesto': isbn_propuesto,
        'nivel': nivel,
        'titulo_fuente': ficha['titulo'] if ficha else None,
        'puntuacion_titulo': t_score,
    }
