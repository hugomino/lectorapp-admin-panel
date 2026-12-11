"""Descarga segura de URLs (H-01 del mapa de amenazas, proyectos/lectorapp/seguridad/ del Cuartel General).

La portada de un libro la escribe el usuario: nada de lo que llegue aquí es de fiar. Reglas:
  - solo http/https, puertos 80 y 443, sin usuario:clave en la URL;
  - se resuelve el DNS y se rechaza el destino si CUALQUIERA de sus IP no es pública
    (privadas, loopback, link-local/metadata 169.254.x, CGNAT, multicast, reservadas, IPv6 local,
    IPv4 embebida en IPv6 mapeada / NAT64 / 6to4 / Teredo);
  - se conecta a la IP ya comprobada (no se vuelve a resolver: sin rebinding), con Host y SNI del nombre;
  - las redirecciones se siguen a mano (máx. 4) y cada salto pasa de nuevo por todo lo anterior;
  - límite de tamaño (también con Content-Length falso o sin él) y de tiempo total;
  - si se pide imagen, el Content-Type tiene que ser image/*.
"""
import http.client
import ipaddress
import socket
import ssl
import time
import urllib.parse

MAX_REDIRECCIONES = 4
PUERTOS = {'http': 80, 'https': 443}


class DestinoNoPermitido(Exception):
    pass


def ip_publica(ip):
    """True solo si la dirección es de Internet pública."""
    try:
        a = ipaddress.ip_address(ip.split('%')[0])
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address):
        if a.ipv4_mapped is not None:
            return ip_publica(str(a.ipv4_mapped))
        raw = a.packed
        if a in ipaddress.ip_network('64:ff9b::/96'):          # NAT64: la IPv4 va en los últimos 4 bytes
            return ip_publica(str(ipaddress.IPv4Address(raw[-4:])))
        if a in ipaddress.ip_network('2002::/16'):             # 6to4: IPv4 en bytes 2-5
            return ip_publica(str(ipaddress.IPv4Address(raw[2:6])))
        if a in ipaddress.ip_network('2001::/32'):             # Teredo: túnel, no es un destino legítimo
            return False
        if a.sixtofour is not None or a.teredo is not None:
            return False
    if a.is_multicast or a.is_unspecified or a.is_loopback or a.is_link_local or a.is_private or a.is_reserved:
        return False
    return bool(a.is_global)


def resolver(host, puerto):
    """Resuelve y devuelve las IP; lanza DestinoNoPermitido si alguna no es pública."""
    try:
        ip = ipaddress.ip_address(host.strip('[]'))
        ips = [str(ip)]
    except ValueError:
        try:
            info = socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)
        except socket.gaierror as e:
            raise DestinoNoPermitido(f'no resuelve: {host}') from e
        ips = list(dict.fromkeys(i[4][0] for i in info))
    if not ips:
        raise DestinoNoPermitido(f'sin direcciones: {host}')
    for ip in ips:
        if not ip_publica(ip):
            raise DestinoNoPermitido(f'{host} apunta a una dirección no pública ({ip})')
    return ips


def validar_url(url):
    """Devuelve (esquema, host, puerto, ruta) o lanza DestinoNoPermitido."""
    if not isinstance(url, str) or len(url) > 2048 or any(c in url for c in '\r\n\t\x00 '):
        raise DestinoNoPermitido('URL no válida')
    p = urllib.parse.urlsplit(url)
    if p.scheme not in PUERTOS:
        raise DestinoNoPermitido(f'esquema no permitido: {p.scheme or "(ninguno)"}')
    if p.username or p.password or '@' in p.netloc:
        raise DestinoNoPermitido('la URL no puede llevar usuario ni clave')
    if not p.hostname:
        raise DestinoNoPermitido('sin host')
    try:
        puerto = p.port or PUERTOS[p.scheme]
    except ValueError:
        raise DestinoNoPermitido('puerto no válido')
    if puerto not in (80, 443):
        raise DestinoNoPermitido(f'puerto no permitido: {puerto}')
    ruta = (p.path or '/') + ('?' + p.query if p.query else '')
    return p.scheme, p.hostname, puerto, ruta


class _Conexion:
    """Conecta a una IP ya validada conservando el nombre para Host y SNI/verificación del certificado."""

    @staticmethod
    def abrir(esquema, host, puerto, ip, timeout):
        sock = socket.create_connection((ip, puerto), timeout=timeout)
        if esquema == 'https':
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(sock, server_hostname=host)
        con = http.client.HTTPConnection(host, puerto, timeout=timeout)
        con.sock = sock
        return con


def pedir_seguro(url, agente, max_bytes=8 * 1024 * 1024, timeout_total=30, solo_imagen=False):
    """GET seguro. Devuelve (estado, cuerpo). Lanza DestinoNoPermitido si el destino (o un salto) no vale.
    Estado 0 = fallo de red, tipo no permitido o respuesta demasiado grande."""
    limite = time.monotonic() + timeout_total
    for _ in range(MAX_REDIRECCIONES + 1):
        esquema, host, puerto, ruta = validar_url(url)
        ips = resolver(host, puerto)
        resto = limite - time.monotonic()
        if resto <= 0:
            return 0, b''
        con = None
        for ip in ips:
            try:
                con = _Conexion.abrir(esquema, host, puerto, ip, min(10, resto))
                break
            except OSError:
                con = None
        if con is None:
            return 0, b''
        try:
            con.request('GET', ruta, headers={'Host': host if puerto in (80, 443) else f'{host}:{puerto}',
                                              'User-Agent': agente, 'Accept': '*/*',
                                              'Accept-Encoding': 'identity', 'Connection': 'close'})
            r = con.getresponse()
            if r.status in (301, 302, 303, 307, 308):
                destino = r.getheader('Location')
                if not destino:
                    return 0, b''
                url = urllib.parse.urljoin(url, destino)
                continue
            if solo_imagen and r.status == 200 and not (r.getheader('Content-Type') or '').lower().startswith('image/'):
                return 0, b''
            largo = r.getheader('Content-Length')
            if largo and largo.isdigit() and int(largo) > max_bytes:
                return 0, b''
            cuerpo = b''
            while len(cuerpo) <= max_bytes:
                if time.monotonic() > limite:
                    return 0, b''
                trozo = r.read(min(65536, max_bytes + 1 - len(cuerpo)))
                if not trozo:
                    break
                cuerpo += trozo
            if len(cuerpo) > max_bytes:
                return 0, b''
            return r.status, cuerpo
        except (OSError, http.client.HTTPException):
            return 0, b''
        finally:
            con.close()
    return 0, b''   # demasiadas redirecciones
