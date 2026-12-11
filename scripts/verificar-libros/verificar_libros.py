#!/usr/bin/env python3
"""Verificación automática de los libros que añaden los usuarios de LectorApp.

Qué hace con cada libro pendiente (confirmed IS NULL) y con los publicados solos por el disparador de
Open Library que aún no tienen la portada revisada:
  1. Comprueba el ISBN (dígito de control) y lo busca en Open Library y Google Books.
  2. Compara título y autor con lo que escribió el usuario.
  3. Busca la portada por ISBN y le pasa la parte automática de la regla de portada válida.
  4. Construye el enlace de afiliado con el ISBN-10 (amazon.es/dp/<ISBN-10>?tag=...), sin tocar Amazon.
  5. Decide: VERIFICADO (se publica), CONTACTAR (se pide el ISBN o una foto al usuario dentro de la app),
     REVISION_EQUIPO (panel) o, si ya estaba publicado, YA_PUBLICADO_OK / YA_PUBLICADO_REVISAR.
  6. Lee las respuestas de los usuarios a conversaciones abiertas por este flujo: si traen un ISBN, vuelve
     a verificar con él y, si casa, publica el libro y da las gracias.

Modos:
  (por defecto) EN SECO: solo lee. Escribe un informe, el SQL que habría aplicado y los mensajes que habría
                mandado en --salida. No escribe en Supabase ni a nadie.
  --aplicar     escribe de verdad. Exige además VERIFICAR_LIBROS_ACTIVO=1 en el entorno (interruptor
                general; está DESACTIVADO hasta el «aprobado» del CEO).

Uso:
  python -I verificar_libros.py --entrada libros.json --salida informe/           (prueba con un volcado)
  python -I verificar_libros.py --env ..\\amazon-enrich\\.env --salida informe/     (lee de Supabase, en seco)
"""
import argparse
import csv
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import isbn as isbnlib  # noqa: E402
import textos  # noqa: E402
from decidir import decidir  # noqa: E402
from fuentes import Fuentes  # noqa: E402
from portada import comprobar_bytes, origen  # noqa: E402

COLUMNAS = ('id,title,author,isbn,isbn13,pages,cover_url,cover_source,cover_source_url,affiliate_url,amazon_title,'
            'amazon_isbn,amazon_cover_url,amazon_lookup_failed,manual_entry,confirmed,confirmation_method,'
            'cover_confirmed_at,added_by,amazon_author')
MAX_CONTACTOS_POR_EJECUCION = 10
MAX_CONTACTOS_POR_USUARIO = 2
EVENTO_CONTACTO = 'verificacion_contacto'
EVENTO_RESULTADO = 'verificacion_auto'
EVENTO_RESPUESTA = 'verificacion_respuesta'


def asin_de(url):
    m = re.search(r'/(?:dp|gp/product)/([A-Z0-9]{10})', url or '')
    return m.group(1) if m else None


def evaluar_portadas(libro, isbn13, fuentes):
    """Candidatas: la actual, Open Library por ISBN y la de Amazon YA guardada (regla, apartado 4)."""
    candidatas = []
    vistas = set()

    def anadir(url, datos, org, actual=False):
        if not datos or url in vistas:
            return
        vistas.add(url)
        r = comprobar_bytes(datos)
        candidatas.append({'url': url, 'origen': org, 'actual': actual, **r})

    if libro.get('cover_url'):
        org = origen(libro.get('cover_source_url') or libro['cover_url'])
        if org == 'copia_propia':
            org = origen(libro.get('cover_source_url')) if libro.get('cover_source_url') else 'copia_propia'
        anadir(libro['cover_url'], fuentes.descargar(libro['cover_url']), org, actual=True)
    if isbn13:
        url, datos = fuentes.portada_open_library(isbn13)
        anadir(url, datos, 'open_library')
    if libro.get('amazon_cover_url'):
        anadir(libro['amazon_cover_url'], fuentes.descargar(libro['amazon_cover_url']), 'amazon')
    return candidatas


def verificar(libro, fuentes, isbn_forzado=None, publicar_sin_vistazo=False):
    info = isbnlib.analizar(isbn_forzado or libro.get('isbn'), isbn_forzado or libro.get('isbn13'))
    i13 = info['isbn13']
    ol = fuentes.open_library_isbn(i13) if i13 else None
    gb = None
    if i13 and (ol is None or ol.get('no_existe')):
        gb = fuentes.google_books_isbn(i13)
    busqueda = None
    if not i13 or (ol and ol.get('no_existe') and (gb is None or gb.get('no_existe'))):
        busqueda = fuentes.open_library_buscar(libro['title'], libro.get('author'))
    portadas = evaluar_portadas(libro, i13, fuentes)
    amazon = {'titulo': libro.get('amazon_title'), 'autor': libro.get('amazon_author')} if libro.get('amazon_title') else None
    # amazon_title solo cuenta si el enlace guardado es del mismo ISBN (ASIN = ISBN-10) o si el robot lo
    # sacó buscando ese ISBN (sin ISBN-10 posible: 979). Si el enlace es de otra edición, no se usa.
    asin = asin_de(libro.get('affiliate_url'))
    otra = None
    if amazon and info['isbn10'] and asin and asin != info['isbn10'] and not asin.startswith('B'):
        otra = {**amazon, 'isbn13': isbnlib.a13(asin)} if isbnlib.a13(asin) else None
        amazon = None
    r = decidir(libro, info, ol, gb, busqueda, portadas, asin, amazon, otra, publicar_sin_vistazo)
    r['portadas'] = portadas
    return r


def sql_literal(v):
    if v is None:
        return 'null'
    if v is True:
        return 'true'
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def sql_cambios(libro, r, tag):
    if not r['cambios']:
        return None
    sets = []
    for k, v in r['cambios'].items():
        if k == 'affiliate_url':
            v = v.replace('{TAG}', tag)
        sets.append(f'{k} = {sql_literal(v)}')
    if r['cambios'].get('confirmed'):
        sets.append('confirmed_at = now()')
    guarda = 'confirmed is null' if libro.get('confirmed') is None else 'confirmed is true'
    return f"update books set {', '.join(sets)} where id = {libro['id']} and {guarda};  -- {r['estado']}"


# ── Escritura (solo con --aplicar y el interruptor) ────────────────────────────
def aplicar_libro(db, libro, r, tag, idioma_usuario):
    hecho = []
    if r['cambios']:
        valores = {k: (v.replace('{TAG}', tag) if k == 'affiliate_url' else v) for k, v in r['cambios'].items()}
        if r['estado'] in ('VERIFICADO', 'LISTO_PARA_VISTAZO'):
            valores['confirmation_method'] = 'auto_verificacion'
        if valores.get('confirmed'):
            valores['confirmed_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        filtro = {'id': f"eq.{libro['id']}", 'confirmed': 'is.null' if libro.get('confirmed') is None else 'is.true'}
        db.actualizar('books', filtro, valores)
        hecho.append('ficha')
    db.insertar('book_review_log', {
        'book_id': libro['id'], 'event_type': EVENTO_RESULTADO,
        'notes': f"{r['estado']}: {', '.join(r['motivos']) or 'sin problemas'}. {' · '.join(r['notas'])}"[:2000],
    })
    if r['contactar'] and libro.get('added_by'):
        rep = db.insertar('content_reports', {
            'reporter_user_id': libro['added_by'], 'content_type': 'book', 'content_id': str(libro['id']),
            'reason': 'other', 'detail': None, 'status': 'needs_info', 'urgency': 'green',
        })
        db.insertar('report_messages', {
            'report_kind': 'content', 'report_id': rep['id'], 'author': 'team',
            'body': textos.mensaje_peticion(r['contactar'], libro['title'], idioma_usuario),
        })
        db.insertar('book_review_log', {
            'book_id': libro['id'], 'event_type': EVENTO_CONTACTO,
            'notes': json.dumps({'report_id': rep['id'], 'motivo': r['contactar']}),
        })
        hecho.append('contacto')
    return hecho


def contactos_abiertos(db):
    """Conversaciones abiertas por este flujo: {report_id: book_id}."""
    filas = db.leer('book_review_log', {'select': 'book_id,notes', 'event_type': f'eq.{EVENTO_CONTACTO}'}) or []
    abiertos = {}
    for f in filas:
        try:
            abiertos[json.loads(f['notes'])['report_id']] = f['book_id']
        except (ValueError, KeyError, TypeError):
            pass
    return abiertos


def procesar_respuestas(db, fuentes, tag, aplicar, salida_respuestas):
    """Respuestas de usuarios a nuestras peticiones. Si traen un ISBN que casa, se publica el libro."""
    abiertos = contactos_abiertos(db)
    if not abiertos:
        return []
    ya = {f['notes'] for f in (db.leer('book_review_log', {'select': 'notes', 'event_type': f'eq.{EVENTO_RESPUESTA}'}) or [])}
    ids = ','.join(abiertos)
    reps = db.leer('content_reports', {'select': 'id,status,reporter_user_id', 'id': f'in.({ids})'}) or []
    resultado = []
    for rep in reps:
        if rep['status'] != 'pending':        # el usuario no ha contestado aún, o ya está cerrado
            continue
        msgs = db.leer('report_messages', {'select': 'id,body,created_at', 'report_kind': 'eq.content',
                                           'report_id': f"eq.{rep['id']}", 'author': 'eq.user',
                                           'order': 'created_at.asc'}) or []
        nuevos = [m for m in msgs if m['id'] not in ya]
        if not nuevos:
            continue
        libro_id = abiertos[rep['id']]
        libro = (db.leer('books', {'select': COLUMNAS, 'id': f'eq.{libro_id}'}) or [None])[0]
        texto = '\n'.join(m['body'] for m in nuevos)
        isbns = isbnlib.buscar_en_texto(texto)
        fila = {'report_id': rep['id'], 'book_id': libro_id, 'isbns_en_respuesta': ' '.join(isbns), 'estado': 'AL_PANEL'}
        if libro and libro.get('confirmed') is None and isbns:
            r = verificar(libro, fuentes, isbn_forzado=isbns[0],
                          publicar_sin_vistazo=os.environ.get('VERIFICAR_LIBROS_PUBLICAR_SIN_VISTAZO') == '1')
            fila['estado'] = r['estado']
            if r['estado'] in ('VERIFICADO', 'LISTO_PARA_VISTAZO'):
                r['cambios'].update({'isbn': isbns[0], 'isbn13': isbns[0]})
                if aplicar:
                    lang = idioma_de(db, rep['reporter_user_id'])
                    aplicar_libro(db, libro, {**r, 'contactar': None}, tag, lang)
                    if r['estado'] == 'VERIFICADO':
                        db.insertar('report_messages', {'report_kind': 'content', 'report_id': rep['id'],
                                                        'author': 'team',
                                                        'body': textos.mensaje_verificado(libro['title'], lang)})
                    # Si queda LISTO_PARA_VISTAZO, las gracias se mandan al publicarlo (panel) o a mano.
                    db.actualizar('content_reports', {'id': f"eq.{rep['id']}"},
                                  {'status': 'reviewed', 'reviewed_at': dt.datetime.now(dt.timezone.utc).isoformat()})
        if aplicar:
            for m in nuevos:
                db.insertar('book_review_log', {'book_id': libro_id, 'event_type': EVENTO_RESPUESTA, 'notes': m['id']})
        # Lo que no se resuelve solo se queda en «pending» y aparece en la pestaña Reportes del panel.
        resultado.append(fila)
    with open(salida_respuestas, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['report_id', 'book_id', 'isbns_en_respuesta', 'estado'], delimiter=';')
        w.writeheader()
        w.writerows(resultado)
    return resultado


_perfiles = {}


def _perfil(db, user_id):
    if user_id not in _perfiles:
        p = db.leer('profiles', {'select': 'language,status', 'id': f'eq.{user_id}'}) or [None]
        _perfiles[user_id] = p[0]
    return _perfiles[user_id]


def idioma_de(db, user_id):
    if db is None or not user_id:
        return 'es'
    return ((_perfil(db, user_id) or {}).get('language')) or 'es'


def usuario_activo(db, user_id):
    """Solo se escribe a cuentas que existen y no están baneadas ni en borrado."""
    p = _perfil(db, user_id)
    return bool(p) and (p.get('status') in (None, '', 'active'))


def cargar_libros(args, db):
    if args.entrada:
        with open(args.entrada, encoding='utf-8') as f:
            return json.load(f)
    pendientes = db.leer('books', {'select': COLUMNAS, 'confirmed': 'is.null', 'order': 'id.asc'}) or []
    auto = db.leer('books', {'select': COLUMNAS, 'confirmation_method': 'eq.auto_isbn_ol',
                             'cover_confirmed_at': 'is.null', 'order': 'id.asc'}) or []
    return pendientes + auto


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--entrada', help='volcado JSON de libros (prueba sin Supabase)')
    ap.add_argument('--env', help='archivo .env con SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY y AMAZON_AFFILIATE_TAG')
    ap.add_argument('--salida', required=True)
    ap.add_argument('--cache', default=os.path.join(os.path.expanduser('~'), '.cache', 'lectorapp-verificar'))
    ap.add_argument('--sin-red', action='store_true', help='solo caché (repetir una prueba exactamente)')
    ap.add_argument('--solo', help='ids separados por comas')
    ap.add_argument('--aplicar', action='store_true')
    args = ap.parse_args(argv)

    env = leer_env_seguro(args.env)
    # Interruptor: VERIFICAR_LIBROS_ACTIVO=1 en el entorno o en el .env. Sin él, --aplicar no escribe nada.
    def opcion(nombre):
        return (os.environ.get(nombre) or env.get(nombre)) == '1'
    aplicar = args.aplicar and opcion('VERIFICAR_LIBROS_ACTIVO')
    if args.aplicar and not aplicar:
        print('--aplicar pedido pero VERIFICAR_LIBROS_ACTIVO no es 1: el flujo está desactivado. Sigo EN SECO.')
    if opcion('VERIFICAR_LIBROS_PUBLICAR_SIN_VISTAZO'):
        os.environ['VERIFICAR_LIBROS_PUBLICAR_SIN_VISTAZO'] = '1'
    tag = env.get('AMAZON_AFFILIATE_TAG') or '<etiqueta>'
    db = None
    if env.get('SUPABASE_URL') and env.get('SUPABASE_SERVICE_ROLE_KEY'):
        from supabase_rest import Supabase
        db = Supabase(env['SUPABASE_URL'], env['SUPABASE_SERVICE_ROLE_KEY'])
    elif not args.entrada:
        sys.exit('Hace falta --entrada o un --env con SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY.')
    if aplicar and db is None:
        sys.exit('Para --aplicar hace falta --env.')

    os.makedirs(args.salida, exist_ok=True)
    fuentes = Fuentes(args.cache, sin_red=args.sin_red)
    libros = cargar_libros(args, db)
    if args.solo:
        ids = {int(x) for x in args.solo.split(',')}
        libros = [b for b in libros if b['id'] in ids]

    # No repetir: libros con una petición ya abierta y libros revisados por el flujo hace menos de 7 días.
    saltar = set()
    if db is not None:
        saltar |= set(contactos_abiertos(db).values())
        hace7 = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).isoformat()
        for f in db.leer('book_review_log', {'select': 'book_id', 'event_type': f'eq.{EVENTO_RESULTADO}',
                                             'created_at': f'gte.{hace7}'}) or []:
            saltar.add(f['book_id'])
    libros = [b for b in libros if b['id'] not in saltar]

    filas, sql, mensajes = [], [], []
    contactos_por_usuario, contactos = {}, 0
    publicar = os.environ.get('VERIFICAR_LIBROS_PUBLICAR_SIN_VISTAZO') == '1'
    for libro in libros:
        r = verificar(libro, fuentes, publicar_sin_vistazo=publicar)
        if r['contactar']:
            u = libro.get('added_by') or f"autor-de-{libro['id']}"
            if (contactos >= MAX_CONTACTOS_POR_EJECUCION or contactos_por_usuario.get(u, 0) >= MAX_CONTACTOS_POR_USUARIO
                    or (not libro.get('added_by') and not args.entrada)
                    or (db is not None and libro.get('added_by') and not usuario_activo(db, libro['added_by']))):
                r['notas'].append('contacto aplazado (límite por ejecución o por usuario, o libro sin autor)')
                r['contactar_aplazado'], r['contactar'] = r['contactar'], None
            else:
                contactos += 1
                contactos_por_usuario[u] = contactos_por_usuario.get(u, 0) + 1
                lang = idioma_de(db, libro.get('added_by'))
                mensajes.append((libro, r['contactar'], textos.mensaje_peticion(r['contactar'], libro['title'], lang), lang))
        s = sql_cambios(libro, r, tag)
        if s:
            sql.append(s)
        if aplicar:
            aplicar_libro(db, libro, r, tag, idioma_de(db, libro.get('added_by')))
        url_final = r['cambios'].get('cover_url') or libro.get('cover_url')
        mejor = next((p for p in r['portadas'] if p['url'] == url_final), None)
        actual = next((p for p in r['portadas'] if p['actual']), None)
        filas.append({
            'id': libro['id'], 'titulo': libro['title'], 'autor': libro.get('author') or '',
            'publicado_antes': 'sí' if libro.get('confirmed') else 'no', 'isbn13': r['isbn13'] or '',
            'estado': r['estado'], 'contactar': r['contactar'] or r.get('contactar_aplazado') or '',
            'motivos': ' '.join(r['motivos']), 'titulo_en_fuente': r['titulo_fuente'] or '',
            'nivel': r['nivel'] or '',
            'parecido_titulo': '' if r['puntuacion_titulo'] is None else f"{r['puntuacion_titulo']:.2f}",
            'portada_actual': f"{actual['origen']} {actual['ancho']}px {actual['nivel']}" if actual else 'ninguna',
            'portada_final': f"{mejor['origen']} {mejor['ancho']}px {mejor['nivel']}" if mejor else 'ninguna',
            'isbn_propuesto': r['isbn_propuesto'] or '',
            'cambios': ', '.join(r['cambios']), 'notas': ' · '.join(r['notas']),
        })
        print(f"{libro['id']:>5} {r['estado']:<20} {' '.join(r['motivos'])[:70]}")

    with open(os.path.join(args.salida, 'resultados.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()) if filas else ['id'], delimiter=';')
        w.writeheader()
        w.writerows(filas)
    with open(os.path.join(args.salida, 'cambios-que-haria.sql'), 'w', encoding='utf-8') as f:
        f.write('-- Generado EN SECO por verificar_libros.py. NO SE HA APLICADO.\n'
                '-- Cada update lleva guarda (confirmed is null / is true) para no pisar lo que haya cambiado.\n\n')
        f.write('\n'.join(sql) + '\n')
    with open(os.path.join(args.salida, 'mensajes-que-enviaria.md'), 'w', encoding='utf-8') as f:
        f.write('# Mensajes que el flujo habría enviado (EN SECO: no se ha enviado ninguno)\n\n')
        for libro, motivo, cuerpo, lang in mensajes:
            f.write(f"## Libro {libro['id']} · «{libro['title']}» · motivo {motivo} · idioma {lang}\n\n")
            f.write('\n'.join('> ' + l for l in cuerpo.split('\n')) + '\n\n')
    if db is not None:
        procesar_respuestas(db, fuentes, tag, aplicar, os.path.join(args.salida, 'respuestas.csv'))

    resumen = {}
    for fl in filas:
        resumen[fl['estado']] = resumen.get(fl['estado'], 0) + 1
    print('\nResumen:', json.dumps(resumen, ensure_ascii=False), '| modo:', 'APLICANDO' if aplicar else 'EN SECO',
          '| escrituras en Supabase:', db.escrituras if db else 0)
    return filas


def leer_env_seguro(ruta):
    if not ruta:
        return {}
    from supabase_rest import leer_env
    return leer_env(ruta)


if __name__ == '__main__':
    main()
