"""Pruebas de H-01 (descarga segura de portadas): python -I -m unittest discover -s tests"""
import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

import seguro as S  # noqa: E402
from fuentes import Fuentes  # noqa: E402

DNS = {'publico.test': ['93.184.216.34'], 'otro.test': ['93.184.216.35'],
       'interno.test': ['10.0.0.5'], 'local.test': ['127.0.0.1'],
       'metadata.test': ['169.254.169.254'], 'v6local.test': ['::1'],
       'mixto.test': ['93.184.216.34', '192.168.1.10'], 'v6mapeado.test': ['::ffff:127.0.0.1']}


def fake_getaddrinfo(host, puerto, type=0, **kw):
    if host not in DNS:
        raise socket.gaierror('no resuelve')
    return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, type, 0, '', (ip, puerto)) for ip in DNS[host]]


class Resp:
    def __init__(self, status=200, cab=None, cuerpo=b''):
        self.status, self._cab, self._c = status, cab or {}, cuerpo

    def getheader(self, n):
        return {k.lower(): v for k, v in self._cab.items()}.get(n.lower())

    def read(self, n):
        r, self._c = self._c[:n], self._c[n:]
        return r


class Con:
    """Conexión falsa: registra a qué IP se conectó y sirve la respuesta preparada para esa URL."""
    def __init__(self, respuestas, log):
        self.respuestas, self.log, self.ruta = respuestas, log, None

    def request(self, metodo, ruta, headers=None):
        self.ruta, self.host = ruta, headers['Host']

    def getresponse(self):
        return self.respuestas[(self.host, self.ruta)]

    def close(self):
        pass


def parchear(respuestas):
    log = []

    def abrir(esquema, host, puerto, ip, timeout):
        log.append((host, ip))
        return Con(respuestas, log)
    return log, mock.patch.object(S._Conexion, 'abrir', staticmethod(abrir))


class Base(unittest.TestCase):
    def setUp(self):
        p = mock.patch('seguro.socket.getaddrinfo', fake_getaddrinfo)
        p.start()
        self.addCleanup(p.stop)

    def bloqueada(self, url):
        log, p = parchear({})
        with p:
            with self.assertRaises(S.DestinoNoPermitido):
                S.pedir_seguro(url, 'test')
        self.assertEqual(log, [], f'no debe conectar nunca: {url}')


class TestUrlsDirectas(Base):
    def test_esquemas_no_http(self):
        for u in ('file:///etc/passwd', 'file://C:/Windows/win.ini', 'ftp://publico.test/a.jpg',
                  'gopher://publico.test/', 'data:image/png;base64,AAAA', 'javascript:alert(1)', '//publico.test/a.jpg', ''):
            self.bloqueada(u)

    def test_ip_loopback_privada_metadata(self):
        for u in ('http://127.0.0.1/a.jpg', 'http://127.1/a.jpg', 'http://localhost/a.jpg', 'http://0.0.0.0/',
                  'http://10.1.2.3/a.jpg', 'http://192.168.0.1/', 'http://172.16.0.9/', 'http://100.64.0.1/',
                  'http://169.254.169.254/latest/meta-data/', 'http://[fd00:ec2::254]/', 'http://metadata.test/x'):
            if u.startswith('http://localhost') or u.startswith('http://127.1'):
                DNS.setdefault('localhost', ['127.0.0.1'])
                DNS.setdefault('127.1', ['127.0.0.1'])
            self.bloqueada(u)

    def test_ipv6(self):
        for u in ('http://[::1]/a.jpg', 'http://[::]/', 'http://[fe80::1]/', 'http://[fc00::1]/',
                  'http://[::ffff:127.0.0.1]/', 'http://[::ffff:169.254.169.254]/',
                  'http://[64:ff9b::7f00:1]/', 'http://[2002:7f00:1::]/', 'http://[2001:0:4136:e378:8000:63bf:3fff:fdd2]/',
                  'http://v6local.test/', 'http://v6mapeado.test/'):
            self.bloqueada(u)

    def test_dominio_que_resuelve_a_interna(self):
        for u in ('http://interno.test/a.jpg', 'http://local.test/a.jpg', 'https://metadata.test/a.jpg'):
            self.bloqueada(u)

    def test_dominio_con_una_sola_ip_interna_entre_varias(self):
        self.bloqueada('http://mixto.test/a.jpg')

    def test_no_resuelve(self):
        self.bloqueada('http://no-existe.test/a.jpg')

    def test_usuario_puerto_y_caracteres(self):
        for u in ('http://publico.test@127.0.0.1/', 'http://usuario:clave@publico.test/', 'http://publico.test:22/',
                  'http://publico.test:8080/', 'http://publico.test/a b.jpg', 'http://publico.test/\r\nX: y'):
            self.bloqueada(u)

    def test_ip_publica_permitida(self):
        for ip in ('93.184.216.34', '8.8.8.8', '2606:4700:4700::1111'):
            self.assertTrue(S.ip_publica(ip), ip)
        for ip in ('127.0.0.1', '10.0.0.1', '169.254.169.254', '0.0.0.0', '224.0.0.1', '::1', 'fe80::1', 'basura'):
            self.assertFalse(S.ip_publica(ip), ip)


class TestRedireccionesYRebinding(Base):
    def test_redireccion_a_interna(self):
        for destino in ('http://127.0.0.1/a.jpg', 'http://169.254.169.254/latest/meta-data/', 'http://interno.test/x',
                        'file:///etc/passwd', 'http://[::1]/'):
            log, p = parchear({('publico.test', '/a.jpg'): Resp(302, {'Location': destino})})
            with p:
                with self.assertRaises(S.DestinoNoPermitido):
                    S.pedir_seguro('http://publico.test/a.jpg', 'test')
            self.assertEqual(log, [('publico.test', '93.184.216.34')], destino)  # solo el primer salto

    def test_redireccion_relativa_y_publica_ok(self):
        log, p = parchear({('publico.test', '/a.jpg'): Resp(301, {'Location': '/b.jpg'}),
                           ('publico.test', '/b.jpg'): Resp(302, {'Location': 'https://otro.test/c.jpg'}),
                           ('otro.test', '/c.jpg'): Resp(200, {'Content-Type': 'image/jpeg'}, b'IMG')})
        with p:
            self.assertEqual(S.pedir_seguro('http://publico.test/a.jpg', 'test', solo_imagen=True), (200, b'IMG'))
        self.assertEqual([h for h, _ in log], ['publico.test', 'publico.test', 'otro.test'])

    def test_bucle_de_redirecciones(self):
        log, p = parchear({('publico.test', '/a'): Resp(302, {'Location': '/a'})})
        with p:
            self.assertEqual(S.pedir_seguro('http://publico.test/a', 'test'), (0, b''))
        self.assertEqual(len(log), S.MAX_REDIRECCIONES + 1)

    def test_rebinding_entre_saltos(self):
        """El nombre resuelve a pública en el primer salto y a interna en el siguiente: se vuelve a comprobar."""
        turnos = iter(['93.184.216.34', '127.0.0.1'])

        def gai(host, puerto, type=0, **kw):
            return [(socket.AF_INET, type, 0, '', (next(turnos), puerto))]
        log, p = parchear({('rebind.test', '/a'): Resp(302, {'Location': 'http://rebind.test/b'})})
        with mock.patch('seguro.socket.getaddrinfo', gai), p:
            with self.assertRaises(S.DestinoNoPermitido):
                S.pedir_seguro('http://rebind.test/a', 'test')
        self.assertEqual(log, [('rebind.test', '93.184.216.34')])

    def test_se_conecta_a_la_ip_comprobada_no_al_nombre(self):
        log, p = parchear({('publico.test', '/a'): Resp(200, {}, b'x')})
        with p:
            S.pedir_seguro('http://publico.test/a', 'test')
        self.assertEqual(log, [('publico.test', '93.184.216.34')])


class TestLimites(Base):
    def test_tipo_no_imagen(self):
        log, p = parchear({('publico.test', '/a'): Resp(200, {'Content-Type': 'text/html'}, b'<html>')})
        with p:
            self.assertEqual(S.pedir_seguro('http://publico.test/a', 'test', solo_imagen=True), (0, b''))
            self.assertEqual(S.pedir_seguro('http://publico.test/a', 'test'), (200, b'<html>'))

    def test_tamano_por_cabecera_y_sin_cabecera(self):
        log, p = parchear({('publico.test', '/a'): Resp(200, {'Content-Length': '99999999'}, b'x'),
                           ('publico.test', '/b'): Resp(200, {}, b'x' * 1001)})
        with p:
            self.assertEqual(S.pedir_seguro('http://publico.test/a', 'test', max_bytes=1000), (0, b''))
            self.assertEqual(S.pedir_seguro('http://publico.test/b', 'test', max_bytes=1000), (0, b''))

    def test_tiempo_total(self):
        log, p = parchear({('publico.test', '/a'): Resp(200, {}, b'x')})
        with p:
            self.assertEqual(S.pedir_seguro('http://publico.test/a', 'test', timeout_total=-1), (0, b''))

    def test_error_http_se_devuelve(self):
        log, p = parchear({('publico.test', '/a'): Resp(404)})
        with p:
            self.assertEqual(S.pedir_seguro('http://publico.test/a', 'test'), (404, b''))


class TestFuentesNoDescargaInterno(Base):
    def test_descargar_url_del_usuario(self):
        """El camino real: libro['cover_url'] -> Fuentes.descargar. Nada se conecta ni se guarda en caché."""
        log, p = parchear({})
        with tempfile.TemporaryDirectory() as d, p:
            f = Fuentes(d)
            f._ultima = {}
            for u in ('file:///C:/Windows/win.ini', 'http://127.0.0.1/a.jpg', 'http://169.254.169.254/latest/meta-data/',
                      'http://interno.test/a.jpg', 'http://[::1]/a.jpg'):
                self.assertIsNone(f.descargar(u), u)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(log, [])


if __name__ == '__main__':
    unittest.main()
