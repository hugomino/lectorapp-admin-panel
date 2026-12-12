"""Pruebas: python -I -m unittest discover -s tests  (desde scripts/verificar-libros)."""
import io
import json
import os
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

import isbn as I  # noqa: E402
import textos  # noqa: E402
import verificar_libros as V  # noqa: E402
from coincidencia import puntuar_autor, puntuar_titulo  # noqa: E402
from decidir import decidir  # noqa: E402
from portada import comprobar_bytes, origen  # noqa: E402

SUPA = 'https://pawdwtqtzxbpshlplcwv.supabase.co/storage/v1/object/public/book-covers/'


def imagen(w, h, color=(120, 40, 40)):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (w, h), color)
    d = ImageDraw.Draw(im)
    for i in range(0, w, 7):
        d.line([(i, 0), (w - i, h)], fill=(240, 200, 30), width=2)
    b = io.BytesIO()
    im.save(b, 'JPEG')
    return b.getvalue()


def cand(url, org, w, actual=False):
    r = comprobar_bytes(imagen(w, int(w * 1.5)))
    return {'url': url, 'origen': org, 'actual': actual, **r}


def libro(**kw):
    base = {'id': 1, 'title': 'Alas de sangre', 'author': 'Rebecca Yarros', 'isbn': '9788408279990',
            'isbn13': '9788408279990', 'confirmed': None, 'affiliate_url': None, 'cover_url': None}
    base.update(kw)
    return base


OL_OK = {'fuente': 'open_library', 'titulo': 'Alas de sangre', 'autores': ['Rebecca Yarros']}


class Isbn(unittest.TestCase):
    def test_validos_y_conversion(self):
        self.assertTrue(I.valido13('9788408279990'))
        self.assertFalse(I.valido13('9788408279991'))
        self.assertEqual(I.a10('9788478382484'), '8478382488')
        self.assertEqual(I.a13('8434841703'), '9788434841703')
        self.assertIsNone(I.a10('9791387924713'))          # 979: sin ISBN-10
        self.assertEqual(I.a10('9788466676212'), '846667621X')

    def test_analizar(self):
        self.assertEqual(I.analizar('6000906703', None)['problemas'], ['ISBN_INVALIDO'])
        self.assertEqual(I.analizar(None, None)['problemas'], ['SIN_ISBN'])
        r = I.analizar('8434841703', '9788478382484')
        self.assertIn('ISBN_INCOHERENTE', r['problemas'])
        self.assertEqual(I.analizar('978-84-08-27999-0', '')['isbn13'], '9788408279990')

    def test_buscar_en_texto(self):
        t = 'Hola! el isbn es 978-84-348-4170-3 y la editorial SM'
        self.assertEqual(I.buscar_en_texto(t), ['9788434841703'])
        self.assertEqual(I.buscar_en_texto('lo compré en 2019, tiene 320 páginas'), [])
        self.assertEqual(I.buscar_en_texto('ISBN 84-348-4170-3'), ['9788434841703'])


class Coincidencia(unittest.TestCase):
    def test_titulos(self):
        self.assertGreaterEqual(puntuar_titulo('Dímelo en secreto', 'Dímelo en secreto (Dímelo 2) (edición especial)'), 0.9)
        self.assertGreaterEqual(puntuar_titulo('God of Malice', 'God of Malice: Un dark romance universitario'), 0.9)
        self.assertLess(puntuar_titulo('Hasta el verano que viene', 'Asesinato en el Canadian Express'), 0.45)

    def test_autores(self):
        self.assertEqual(puntuar_autor('Ali Hazelwod', ['Ali Hazelwood']), 1.0)
        self.assertEqual(puntuar_autor('Rebeca Yaros', ['Rebecca Yarros']), 0.8)
        self.assertIsNone(puntuar_autor('Varios', ['X']))
        self.assertEqual(puntuar_autor('Jane Austen', ['Charles Dickens']), 0.0)


class Portada(unittest.TestCase):
    def test_niveles_y_origen(self):
        self.assertEqual(comprobar_bytes(imagen(150, 225))['nivel'], 'no_valida')
        self.assertEqual(comprobar_bytes(imagen(300, 450))['nivel'], 'mejorable')
        self.assertEqual(comprobar_bytes(imagen(600, 900))['nivel'], 'valida')
        self.assertEqual(comprobar_bytes(b'no soy una imagen')['nivel'], 'no_valida')
        self.assertEqual(origen(SUPA + 'db55b18e-a8b8-4c65-ae93-d07bb483774b/1226-1.jpg'), 'usuario')
        self.assertEqual(origen(SUPA + 'catalog/1226/x-large.jpg'), 'copia_propia')
        self.assertEqual(origen('https://m.media-amazon.com/images/I/x.jpg'), 'amazon')
        self.assertEqual(origen('https://m.media-amazon.com/images/I/01GmVhVRioL._AC_UL320_.gif'), 'relleno')


class Decidir(unittest.TestCase):
    def d(self, lb, ol=OL_OK, gb=None, busqueda=None, portadas=None, asin=None, amazon=None, otra=None, publicar=True):
        return decidir(lb, I.analizar(lb.get('isbn'), lb.get('isbn13')), ol, gb, busqueda,
                       portadas if portadas is not None else [cand('ol', 'open_library', 600)], asin, amazon, otra,
                       publicar)

    def test_por_defecto_espera_al_vistazo(self):
        r = self.d(libro(), publicar=False)
        self.assertEqual(r['estado'], 'LISTO_PARA_VISTAZO')
        self.assertNotIn('confirmed', r['cambios'])
        self.assertIn('affiliate_url', r['cambios'])
        self.assertEqual(r['cambios']['cover_url'], 'ol')

    def test_maqueta_3d_no_sustituye_ni_se_publica(self):
        from PIL import Image
        im = Image.new('RGB', (600, 900), 'white')
        im.paste(Image.new('RGB', (560, 860), (200, 30, 60)), (20, 20))
        b = io.BytesIO(); im.save(b, 'JPEG')
        tresd = {'url': 'amz3d', 'origen': 'amazon', 'actual': False, **comprobar_bytes(b.getvalue())}
        self.assertIn('POSIBLE_3D', tresd['fallos'])
        r = self.d(libro(), portadas=[cand(SUPA + 'u/1.jpg', 'usuario', 900, actual=True), tresd])
        self.assertNotIn('cover_url', r['cambios'])
        self.assertEqual(r['estado'], 'REVISION_EQUIPO')
        r = self.d(libro(), portadas=[tresd])                         # sin portada actual: se propone, sin publicar
        self.assertEqual(r['estado'], 'LISTO_PARA_VISTAZO')
        self.assertIn('POSIBLE_3D', r['motivos'])

    def test_verificado_con_enlace_por_isbn10(self):
        r = self.d(libro())
        self.assertEqual(r['estado'], 'VERIFICADO')
        self.assertEqual(r['cambios']['affiliate_url'], 'https://www.amazon.es/dp/8408279998?tag={TAG}')
        self.assertTrue(r['cambios']['confirmed'])
        self.assertEqual(r['cambios']['cover_url'], 'ol')
        self.assertNotIn('cover_confirmed_at', r['cambios'])      # el vistazo humano sigue pendiente

    def test_isbn_invalido_contacta(self):
        r = self.d(libro(isbn='6000906703', isbn13=None), ol=None)
        self.assertEqual((r['estado'], r['contactar']), ('CONTACTAR', 'ISBN_INVALIDO'))
        self.assertEqual(r['cambios'], {})

    def test_isbn_de_otro_libro_con_pista(self):
        lb = libro(title='Hasta el verano que viene', author='Tormod Haugen', isbn='9788478382484', isbn13='9788478382484')
        ol = {'fuente': 'open_library', 'titulo': 'Asesinato en el Canadian Express', 'autores': ['Eric Wilson']}
        r = self.d(lb, ol=ol, otra={'titulo': 'Hasta el verano que viene', 'isbn13': '9788434841703'})
        self.assertEqual(r['contactar'], 'ISBN_DE_OTRO_LIBRO')
        self.assertEqual(r['isbn_propuesto'], '9788434841703')

    def test_tomo_distinto_es_otro_libro(self):
        lb = libro(title='Bridgerton 3', author='Julia Quinn', isbn='9788419131911', isbn13='9788419131911')
        r = self.d(lb, ol={'no_existe': True}, amazon={'titulo': 'Seduciendo a Mr. Bridgerton (Bridgerton 4)'})
        self.assertEqual(r['contactar'], 'ISBN_DE_OTRO_LIBRO')
        r = self.d(lb, ol={'no_existe': True},
                   amazon={'titulo': 'Seduciendo a Mr. Bridgerton (Bridgerton 4)', 'autor': 'Julia Quinn'})
        self.assertEqual(r['contactar'], 'ISBN_DE_OTRO_LIBRO')        # misma autora, otro tomo

    def test_sin_coincidencias_contacta(self):
        r = self.d(libro(), ol={'no_existe': True}, gb={'no_existe': True}, busqueda=[],
                   portadas=[cand(SUPA + 'u/1.jpg', 'usuario', 900, actual=True)])
        self.assertEqual(r['contactar'], 'SIN_COINCIDENCIAS')

    def test_edicion_no_catalogada_va_al_panel(self):
        bus = [{'titulo': 'Alas de sangre', 'autores': ['Rebecca Yarros'], 'isbns': ['9788408000000']}]
        r = self.d(libro(), ol={'no_existe': True}, gb=None, busqueda=bus,
                   portadas=[cand(SUPA + 'u/1.jpg', 'usuario', 900, actual=True)])
        self.assertEqual(r['estado'], 'REVISION_EQUIPO')
        self.assertIsNone(r['contactar'])
        self.assertEqual(r['nivel'], 'solo título')

    def test_solo_foto_de_usuario_no_publica_ni_escribe(self):
        r = self.d(libro(), portadas=[cand(SUPA + 'u/1.jpg', 'usuario', 900, actual=True)])
        self.assertEqual(r['estado'], 'REVISION_EQUIPO')
        self.assertIn('SOLO_FOTO_DE_USUARIO', r['motivos'])
        self.assertNotIn('confirmed', r['cambios'])

    def test_sin_ninguna_portada_pide_foto(self):
        r = self.d(libro(), portadas=[])
        self.assertEqual((r['estado'], r['contactar']), ('CONTACTAR', 'SIN_PORTADA'))
        self.assertIn('affiliate_url', r['cambios'])               # el enlace sí se puede dejar puesto

    def test_publicado_nunca_se_despublica_ni_se_escribe(self):
        r = self.d(libro(confirmed=True), ol={'fuente': 'open_library', 'titulo': 'Otra cosa', 'autores': ['X Y']})
        self.assertEqual(r['estado'], 'YA_PUBLICADO_REVISAR')
        self.assertIsNone(r['contactar'])
        self.assertNotIn('confirmed', r['cambios'])

    def test_fuentes_caidas_no_molesta(self):
        r = self.d(libro(), ol=None, gb=None)
        self.assertEqual(r['estado'], 'REVISION_EQUIPO')
        self.assertIsNone(r['contactar'])

    def test_enlace_de_otra_edicion(self):
        r = self.d(libro(affiliate_url='https://www.amazon.es/dp/8434841703?tag=x'), asin='8434841703')
        self.assertIn('ENLACE_DE_OTRA_EDICION', r['motivos'])
        self.assertEqual(r['estado'], 'REVISION_EQUIPO')


class Textos(unittest.TestCase):
    def test_mensajes(self):
        for motivo in textos.MOTIVOS:
            for lang in ('es', 'en', None, 'pt'):
                m = textos.mensaje_peticion(motivo, 'Alas de sangre', lang)
                self.assertTrue(10 < len(m) <= 2000)                # límite de report_messages.body
                self.assertNotIn('http', m)
                self.assertNotIn('amazon', m.lower())
        self.assertIn('«Alas de sangre»', textos.mensaje_peticion('SIN_PORTADA', 'Alas de sangre', 'es'))


class BaseFalsa:
    def __init__(self, tablas=None):
        self.t = tablas or {}
        self.escrituras = 0
        self.log = []

    def leer(self, tabla, params):
        filas = list(self.t.get(tabla, []))
        for k, v in params.items():
            if k in ('select', 'order'):
                continue
            if v.startswith('eq.'):
                filas = [f for f in filas if str(f.get(k)) == v[3:]]
            elif v.startswith('in.('):
                ok = set(v[4:-1].split(','))
                filas = [f for f in filas if str(f.get(k)) in ok]
            elif v == 'is.null':
                filas = [f for f in filas if f.get(k) is None]
        return filas

    def actualizar(self, tabla, filtro, valores):
        self.escrituras += 1
        self.log.append(('update', tabla, filtro, valores))
        for f in self.t.get(tabla, []):
            if str(f.get('id')) == filtro['id'][3:]:
                f.update(valores)

    def insertar(self, tabla, fila):
        self.escrituras += 1
        fila = dict(fila)
        fila.setdefault('id', f'{tabla}-{len(self.t.get(tabla, [])) + 1}')
        self.t.setdefault(tabla, []).append(fila)
        self.log.append(('insert', tabla, fila))
        return fila


class Escritura(unittest.TestCase):
    def test_aplicar_contacto_crea_conversacion(self):
        db = BaseFalsa()
        lb = libro(added_by='u1')
        r = {'estado': 'CONTACTAR', 'motivos': ['SIN_COINCIDENCIAS'], 'notas': [], 'cambios': {},
             'contactar': 'SIN_COINCIDENCIAS'}
        V.aplicar_libro(db, lb, r, 'tag-21', 'es')
        rep = db.t['content_reports'][0]
        self.assertEqual((rep['status'], rep['reason'], rep['reporter_user_id']), ('needs_info', 'other', 'u1'))
        msg = db.t['report_messages'][0]
        self.assertEqual((msg['author'], msg['report_id']), ('team', rep['id']))
        self.assertEqual(json.loads(db.t['book_review_log'][-1]['notes'])['report_id'], rep['id'])

    def test_respuesta_con_isbn_bueno_publica(self):
        fuentes = type('F', (), {})()
        lb = libro(id=7, added_by='u1')
        db = BaseFalsa({
            'book_review_log': [{'book_id': 7, 'event_type': V.EVENTO_CONTACTO, 'notes': json.dumps({'report_id': 'r1'})}],
            'content_reports': [{'id': 'r1', 'status': 'pending', 'reporter_user_id': 'u1'}],
            'report_messages': [{'id': 'm1', 'report_kind': 'content', 'report_id': 'r1', 'author': 'user',
                                 'body': 'El ISBN es 978-84-08-27999-0'}],
            'books': [lb], 'profiles': [{'id': 'u1', 'language': 'es', 'status': 'active'}],
        })
        llamado = {}

        def verificar_falso(libro_, f, isbn_forzado=None, publicar_sin_vistazo=False):
            llamado['isbn'] = isbn_forzado
            return {'estado': 'VERIFICADO', 'motivos': [], 'notas': [], 'contactar': None,
                    'cambios': {'confirmed': True, 'confirmation_method': 'auto_verificacion'}}
        original = V.verificar
        V.verificar = verificar_falso
        try:
            with tempfile.TemporaryDirectory() as tmp:
                res = V.procesar_respuestas(db, fuentes, 'tag-21', True, os.path.join(tmp, 'r.csv'))
        finally:
            V.verificar = original
        self.assertEqual(llamado['isbn'], '9788408279990')
        self.assertEqual(res[0]['estado'], 'VERIFICADO')
        self.assertTrue(lb['confirmed'])
        self.assertEqual(lb['isbn13'], '9788408279990')
        self.assertEqual(db.t['content_reports'][0]['status'], 'reviewed')
        self.assertEqual(db.t['report_messages'][-1]['author'], 'team')

    def test_interruptor_apagado_no_escribe(self):
        os.environ.pop('VERIFICAR_LIBROS_ACTIVO', None)
        with tempfile.TemporaryDirectory() as tmp:
            entrada = os.path.join(tmp, 'l.json')
            with open(entrada, 'w', encoding='utf-8') as f:
                json.dump([libro(isbn='6000906703', isbn13=None)], f)
            filas = V.main(['--entrada', entrada, '--salida', tmp, '--cache', tmp, '--sin-red', '--aplicar'])
            self.assertEqual(filas[0]['estado'], 'CONTACTAR')
            with open(os.path.join(tmp, 'mensajes-que-enviaria.md'), encoding='utf-8') as f:
                self.assertIn('ISBN_INVALIDO', f.read())


if __name__ == '__main__':
    unittest.main()
