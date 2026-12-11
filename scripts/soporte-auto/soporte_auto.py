#!/usr/bin/env python3
"""Soporte automático de LectorApp: recoge los reportes, corrige los fallos menores de datos, pide información
cuando hace falta y, al corregir o cerrar, cierra el reporte y explica al usuario qué se ha hecho o por qué no.

Qué es fallo menor y qué no: clasificar.py. Defensa contra texto malicioso: seguridad.py. Textos: textos.py.
Canal con el usuario: el mismo que el verificador de libros (sql/33: «Mis reportes» dentro de la app).

Modos:
  (por defecto) EN SECO: solo lee Supabase y GitHub. Deja en --salida el resultado, el SQL que aplicaría y las
                respuestas que enviaría. No escribe a nadie ni cambia nada.
  --aplicar     escribe de verdad, y solo si SOPORTE_AUTO_ACTIVO=1 está en el entorno o en el .env (interruptor
                general, APAGADO hasta el «aprobado» del CEO).

Uso:
  python -I soporte_auto.py --env ..\\..\\.env.local --registro <Cuartel-General>\\proyectos\\lectorapp\\soporte\\reportes.csv --salida informe\\
  python -I -m unittest discover -s tests
"""
import argparse
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.append(os.path.join(AQUI, '..', 'verificar-libros'))   # al final: textos.py de aquí manda

import seguridad  # noqa: E402
import textos  # noqa: E402
from clasificar import clasificar  # noqa: E402

MAX_MENSAJES_POR_PASADA = 15
MAX_CORRECCIONES_POR_PASADA = 5
MAX_MENSAJES_EQUIPO_POR_REPORTE = 3       # nunca una conversación en bucle con el flujo
REPO_ISSUES = 'hugomino/cuartel-general'
CUENTA_CEO = 'hugomino'
EVENTO_CORRECCION = 'soporte_correccion'
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
COLUMNAS_LIBRO = 'id,title,author,pages,isbn,isbn13,cover_url,synopsis,confirmed,added_by'


def fecha(v):
    return dt.datetime.fromisoformat(v.replace('Z', '+00:00')) if v else None


# ── Lectura ──────────────────────────────────────────────────────────────────────
def leer_casos(db):
    abiertos = 'in.(pending,needs_info)'
    fb = db.leer('feedback_reports', {'select': 'id,user_id,category,message,image_url,status,urgency,created_at',
                                      'status': abiertos, 'order': 'created_at.asc'}) or []
    ct = db.leer('content_reports', {'select': 'id,reporter_user_id,content_type,content_id,reason,detail,corrections,'
                                               'status,urgency,created_at',
                                     'status': abiertos, 'order': 'created_at.asc'}) or []
    casos = []
    for f in fb:
        casos.append({'tipo': 'feedback', 'id': f['id'], 'usuario_id': f['user_id'], 'estado': f['status'],
                      'motivo': f['category'], 'urgencia': f['urgency'], 'detalle': f['message'] or '',
                      'con_captura': bool(f['image_url']), 'correcciones': None, 'creado': fecha(f['created_at'])})
    for c in ct:
        casos.append({'tipo': 'content', 'id': c['id'], 'usuario_id': c['reporter_user_id'], 'estado': c['status'],
                      'motivo': c['reason'], 'urgencia': c['urgency'], 'detalle': c['detail'] or '',
                      'correcciones': c['corrections'] if isinstance(c['corrections'], dict) else None,
                      'libro_id': c['content_id'] if c['content_type'] == 'book' else None,
                      'creado': fecha(c['created_at'])})
    casos = [c for c in casos if UUID.match(c['id'])]
    if not casos:
        return []

    msgs = db.leer('report_messages', {'select': 'id,report_kind,report_id,author,body,created_at',
                                       'report_id': f"in.({','.join(c['id'] for c in casos)})",
                                       'order': 'created_at.asc'}) or []
    for c in casos:
        c['mensajes'] = [{'autor': m['author'], 'texto': m['body'], 'fecha': fecha(m['created_at'])}
                         for m in msgs if m['report_id'] == c['id'] and m['report_kind'] == c['tipo']]

    ids_libros = sorted({c['libro_id'] for c in casos if c.get('libro_id') and str(c['libro_id']).isdigit()})
    libros = {}
    if ids_libros:
        for b in db.leer('books', {'select': COLUMNAS_LIBRO, 'id': f"in.({','.join(ids_libros)})"}) or []:
            libros[str(b['id'])] = b
    for c in casos:
        c['libro'] = libros.get(str(c.get('libro_id'))) if c.get('libro_id') else None

    usuarios = sorted({c['usuario_id'] for c in casos if c.get('usuario_id')})
    perfiles = {}
    if usuarios:
        for p in db.leer('profiles', {'select': 'id,language,status', 'id': f"in.({','.join(usuarios)})"}) or []:
            perfiles[p['id']] = p
    for c in casos:
        p = perfiles.get(c.get('usuario_id'))
        c['usuario'] = {'activo': bool(p) and p.get('status') in (None, '', 'active'),
                        'idioma': (p or {}).get('language') or 'es'}

    # Conversaciones abiertas por el verificador de libros: las lleva ese flujo.
    verif = set()
    for f in db.leer('book_review_log', {'select': 'notes', 'event_type': 'eq.verificacion_contacto'}) or []:
        try:
            verif.add(json.loads(f['notes'])['report_id'])
        except (ValueError, KeyError, TypeError):
            pass
    for c in casos:
        c['de_verificacion'] = c['id'] in verif
    return casos


def marcar_duplicados(casos):
    """Varios reportes abiertos del mismo usuario sobre el mismo libro: se queda el más informativo
    (detalle y correcciones), los demás se cierran como duplicados y su contenido se suma al principal."""
    grupos = {}
    for c in casos:
        if c['tipo'] == 'content' and c.get('libro_id') and not c.get('de_verificacion'):
            grupos.setdefault((c['usuario_id'], c['libro_id']), []).append(c)
    for grupo in grupos.values():
        if len(grupo) < 2:
            continue
        grupo.sort(key=lambda c: (-len((c['detalle'] or '').strip()) - 50 * len(c['correcciones'] or {}),
                                  -len(c['mensajes']), c['creado']))
        principal = grupo[0]
        corr = dict(principal['correcciones'] or {})
        for otro in grupo[1:]:
            otro['duplicado_de'] = principal['id']
            for k, v in (otro['correcciones'] or {}).items():
                corr.setdefault(k, v)
        principal['correcciones'] = corr or None
        principal['detalle'] = ' | '.join(d for d in dict.fromkeys((c['detalle'] or '').strip() for c in grupo) if d)
        principal['agrupa'] = [o['id'] for o in grupo[1:]]


def anadir_fuentes(casos, fuentes):
    """Solo para reportes con correcciones de páginas, título o autor: qué dicen las fuentes del ISBN."""
    for c in casos:
        corr = c.get('correcciones') or {}
        libro = c.get('libro') or {}
        if not (set(corr) & {'pages', 'title', 'author'}) or not libro.get('isbn13'):
            continue
        datos = {'paginas': [], 'titulos': [], 'autores': []}
        ol = fuentes.open_library_isbn(libro['isbn13'])
        gb = fuentes.google_books_isbn(libro['isbn13'])
        for f in (ol, gb):
            if f and not f.get('no_existe'):
                if f.get('paginas'):
                    datos['paginas'].append(int(f['paginas']))
                if f.get('titulo'):
                    datos['titulos'].append(f"{f['titulo']} {f.get('subtitulo') or ''}".strip())
                    datos['titulos'].append(f['titulo'])
                datos['autores'] += f.get('autores') or []
        c['fuente_isbn'] = datos


# ── Puente con los issues del Cuartel General ────────────────────────────────────
def gh(ruta):
    try:
        r = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8', timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def respuesta_aprobada(comentarios):
    """Texto de la última «Respuesta al usuario:» propuesta por un agente en el issue, si después el CEO
    ha comentado «aprobado». La respuesta va en líneas de cita (> ...) bajo esa cabecera."""
    borrador, cuando = None, None
    for cm in comentarios:
        cuerpo = cm.get('body') or ''
        m = re.search(r'^\**\s*Respuesta al usuario\s*:?\**\s*$', cuerpo, re.M | re.I)
        if m:
            citas = [ln[1:].lstrip() if ln.startswith('>') else None for ln in cuerpo[m.end():].lstrip('\n').split('\n')]
            texto = []
            for ln in citas:
                if ln is None:
                    break
                texto.append(ln)
            if texto:
                borrador, cuando = '\n'.join(texto).strip(), cm.get('created_at')
    if not borrador:
        return None
    for cm in comentarios:
        if (cm.get('created_at') or '') > cuando and (cm.get('user') or {}).get('login') == CUENTA_CEO \
                and (cm.get('body') or '').strip().lower().startswith('aprobado'):
            return borrador
    return None


def anadir_issues(casos, registro, usar_github):
    if not registro or not os.path.exists(registro):
        return
    with open(registro, encoding='utf-8') as f:
        mapa = {(r['tipo'], r['id']): r['issue'] for r in csv.DictReader(f, delimiter=';') if r.get('issue')}
    for c in casos:
        n = mapa.get((c['tipo'], c['id']))
        if not n or not n.isdigit():
            continue
        c['issue'] = int(n)
        if not usar_github:
            continue
        info = gh(f'repos/{REPO_ISSUES}/issues/{n}')
        c['issue_estado'] = (info or {}).get('state')
        if c['issue_estado'] == 'closed':
            c['respuesta_aprobada'] = respuesta_aprobada(gh(f'repos/{REPO_ISSUES}/issues/{n}/comments') or [])


# ── Escritura (solo con --aplicar y el interruptor) ──────────────────────────────
def aplicar(db, caso, r, cuerpo):
    ahora = dt.datetime.now(dt.timezone.utc).isoformat()
    tabla = 'feedback_reports' if caso['tipo'] == 'feedback' else 'content_reports'
    if r['cambio_libro']:
        campo, antes, despues = r['cambio_libro']
        filtro = {'id': f"eq.{caso['libro']['id']}", campo: 'is.null' if antes is None else f'eq.{antes}'}
        res = db.actualizar('books', filtro, {campo: despues})
        if not res:       # alguien lo cambió entre la lectura y ahora: no se pisa
            return 'libro cambiado entre medias: no se toca'
        db.insertar('book_review_log', {'book_id': caso['libro']['id'], 'event_type': EVENTO_CORRECCION,
                                        'notes': json.dumps({'report_id': caso['id'], 'campo': campo,
                                                             'antes': antes, 'despues': despues})})
    if r['estado_nuevo']:
        # Guarda por estado: si el usuario ha escrito entre medias (vuelve a «pending») o alguien lo ha
        # cerrado en el panel, no se cambia ni se le escribe.
        res = db.actualizar(tabla, {'id': f"eq.{caso['id']}", 'status': f"eq.{caso['estado']}"},
                            {'status': r['estado_nuevo'], 'reviewed_at': ahora})
        if not res:
            return 'reporte cambiado entre medias: no se escribe'
    if cuerpo:
        db.insertar('report_messages', {'report_kind': caso['tipo'], 'report_id': caso['id'],
                                        'author': 'team', 'body': cuerpo})
    return 'hecho'


def cerrar_issue(caso, r):
    """Con el reporte resuelto, el issue del Cuartel General se comenta y se cierra."""
    if not caso.get('issue') or caso.get('issue_estado') == 'closed' or r['estado_nuevo'] not in ('reviewed', 'dismissed', 'answered'):
        return
    cuerpo = f"**Soporte automático:** {r['accion']} — {r['motivo']}. Respuesta enviada al usuario dentro de la app."
    subprocess.run(['gh', 'api', f'repos/{REPO_ISSUES}/issues/{caso["issue"]}/comments', '-f', f'body={cuerpo}'],
                   capture_output=True, timeout=60)
    if r['estado_nuevo'] in ('reviewed', 'dismissed'):
        subprocess.run(['gh', 'api', '-X', 'PATCH', f'repos/{REPO_ISSUES}/issues/{caso["issue"]}', '-f', 'state=closed'],
                       capture_output=True, timeout=60)


# ── Orquestación ─────────────────────────────────────────────────────────────────
def redactar(caso, r):
    idioma = caso.get('usuario', {}).get('idioma', 'es')
    if r['accion'] == 'RESPUESTA_APROBADA':
        return caso['respuesta_aprobada']
    if not r['plantilla']:
        return None
    titulo = seguridad.titulo_seguro((caso.get('libro') or {}).get('title')) if caso['tipo'] == 'content' else None
    if r['accion'] == 'CORREGIR' and r['cambio_libro'][0] == 'title':
        titulo = seguridad.titulo_seguro(r['cambio_libro'][2])
    return textos.mensaje(r['plantilla'], idioma, titulo, agrupados=bool(caso.get('agrupa')), **r['valores'])


def procesar(casos, ahora, puntuar):
    salida = []
    mensajes = correcciones = 0
    for c in casos:
        r = clasificar(c, ahora, puntuar)
        cuerpo = redactar(c, r)
        if cuerpo and not seguridad.mensaje_saliente_valido(cuerpo):
            r = {**r, 'accion': 'AL_EQUIPO', 'motivo': 'la respuesta redactada no pasa el filtro de salida',
                 'estado_nuevo': None, 'cambio_libro': None, 'destino': 'Sergio'}
            cuerpo = None
        enviados = sum(1 for m in c.get('mensajes', []) if m['autor'] == 'team')
        limite = None
        if cuerpo and enviados >= MAX_MENSAJES_EQUIPO_POR_REPORTE:
            limite = 'tope de mensajes del equipo en este reporte'
        elif cuerpo and mensajes >= MAX_MENSAJES_POR_PASADA:
            limite = 'tope de mensajes por pasada (sigue en la próxima)'
        elif r['cambio_libro'] and correcciones >= MAX_CORRECCIONES_POR_PASADA:
            limite = 'tope de correcciones por pasada (sigue en la próxima)'
        if limite:
            r = {**r, 'accion': 'APLAZADO', 'motivo': f"{r['motivo']} · {limite}", 'estado_nuevo': None,
                 'cambio_libro': None}
            cuerpo = None
        mensajes += bool(cuerpo)
        correcciones += bool(r['cambio_libro'])
        salida.append((c, r, cuerpo))
    return salida


def sql_de(c, r, cuerpo):
    lit = lambda v: 'null' if v is None else (str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'")  # noqa: E731
    tabla = 'feedback_reports' if c['tipo'] == 'feedback' else 'content_reports'
    out = []
    if r['cambio_libro']:
        campo, antes, despues = r['cambio_libro']
        guarda = f'{campo} is null' if antes is None else f'{campo} = {lit(antes)}'
        out.append(f"update books set {campo} = {lit(despues)} where id = {c['libro']['id']} and {guarda};")
    if cuerpo:
        out.append(f"insert into report_messages (report_kind, report_id, author, body) values "
                   f"({lit(c['tipo'])}, {lit(c['id'])}, 'team', {lit(cuerpo)});")
    if r['estado_nuevo']:
        out.append(f"update {tabla} set status = {lit(r['estado_nuevo'])}, reviewed_at = now() "
                   f"where id = {lit(c['id'])} and status = {lit(c['estado'])};")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--env', required=True, help='.env con SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY')
    ap.add_argument('--salida', required=True)
    ap.add_argument('--registro', help='reportes.csv del Cuartel General (reporte → issue)')
    ap.add_argument('--cache', default=os.path.join(os.path.expanduser('~'), '.cache', 'lectorapp-verificar'))
    ap.add_argument('--sin-red', action='store_true')
    ap.add_argument('--sin-github', action='store_true')
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--fecha', help='EN SECO: simular la pasada en otra fecha (AAAA-MM-DD)')
    args = ap.parse_args(argv)
    if args.fecha and args.aplicar:
        sys.exit('--fecha solo sirve en seco.')

    from supabase_rest import Supabase, leer_env
    from fuentes import Fuentes
    from coincidencia import puntuar_titulo
    env = leer_env(args.env)
    activo = (os.environ.get('SOPORTE_AUTO_ACTIVO') or env.get('SOPORTE_AUTO_ACTIVO')) == '1'
    escribir = args.aplicar and activo
    if args.aplicar and not activo:
        print('--aplicar pedido pero SOPORTE_AUTO_ACTIVO no es 1: el flujo está desactivado. Sigo EN SECO.')
    db = Supabase(env['SUPABASE_URL'], env['SUPABASE_SERVICE_ROLE_KEY'])
    os.makedirs(args.salida, exist_ok=True)

    casos = leer_casos(db)
    marcar_duplicados(casos)
    anadir_fuentes(casos, Fuentes(args.cache, sin_red=args.sin_red))
    anadir_issues(casos, args.registro, not args.sin_github)
    ahora = (dt.datetime.fromisoformat(args.fecha + 'T21:30:00+01:00') if args.fecha
             else dt.datetime.now(dt.timezone.utc))
    resultado = procesar(casos, ahora, puntuar_titulo)

    filas, sql, md = [], [], ['# Respuestas que el flujo enviaría (EN SECO: no se ha enviado ninguna)\n']
    for c, r, cuerpo in resultado:
        libro = c.get('libro') or {}
        filas.append({'tipo': c['tipo'], 'reporte': c['id'][:8], 'issue': c.get('issue') or '',
                      'issue_estado': c.get('issue_estado') or '', 'estado_antes': c['estado'],
                      'libro': libro.get('id') or '', 'accion': r['accion'], 'estado_despues': r['estado_nuevo'] or '',
                      'destino': r['destino'] or '', 'motivo': r['motivo'], 'responde': 'sí' if cuerpo else 'no'})
        sql += sql_de(c, r, cuerpo)
        if cuerpo:
            md.append(f"## Reporte {c['id'][:8]} ({c['tipo']}{', libro ' + str(libro['id']) if libro else ''}"
                      f"{', issue #' + str(c['issue']) if c.get('issue') else ''}) · {r['accion']} → "
                      f"{r['estado_nuevo']}\n\n" + '\n'.join('> ' + ln for ln in cuerpo.split('\n')) + '\n')
        if escribir:
            estado = aplicar(db, c, r, cuerpo)
            if estado == 'hecho':
                cerrar_issue(c, r)
        print(f"{c['tipo']:<8} {c['id'][:8]} {r['accion']:<20} {r['motivo'][:90]}")

    campos = list(filas[0].keys()) if filas else ['tipo']
    with open(os.path.join(args.salida, 'resultados.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=';')
        w.writeheader()
        w.writerows(filas)
    with open(os.path.join(args.salida, 'cambios-que-haria.sql'), 'w', encoding='utf-8') as f:
        f.write('-- Generado EN SECO por soporte_auto.py. NO SE HA APLICADO.\n'
                '-- Cada update lleva guarda (valor anterior / estado anterior) para no pisar cambios.\n\n')
        f.write('\n'.join(sql) + '\n')
    with open(os.path.join(args.salida, 'respuestas-que-enviaria.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(md))
    resumen = {}
    for fl in filas:
        resumen[fl['accion']] = resumen.get(fl['accion'], 0) + 1
    print('\nResumen:', json.dumps(resumen, ensure_ascii=False), '| modo:', 'APLICANDO' if escribir else 'EN SECO',
          '| escrituras en Supabase:', db.escrituras)
    return resultado


if __name__ == '__main__':
    main()
