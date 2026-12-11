"""Cliente mínimo de la API REST de Supabase (PostgREST) con la clave de servicio. Solo urllib.

En modo seco solo se usan las lecturas (GET). Las escrituras solo se llaman con --aplicar y
VERIFICAR_LIBROS_ACTIVO=1 (ver verificar_libros.py).
"""
import json
import urllib.parse
import urllib.request


class Supabase:
    def __init__(self, url, clave):
        self.base = url.rstrip('/') + '/rest/v1/'
        self.cab = {'apikey': clave, 'Authorization': f'Bearer {clave}', 'Content-Type': 'application/json'}
        self.escrituras = 0

    def _req(self, metodo, ruta, params=None, cuerpo=None, prefer=None):
        url = self.base + ruta + ('?' + urllib.parse.urlencode(params, safe='(),.*:') if params else '')
        cab = dict(self.cab)
        if prefer:
            cab['Prefer'] = prefer
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        req = urllib.request.Request(url, data=datos, headers=cab, method=metodo)
        with urllib.request.urlopen(req, timeout=30) as r:
            txt = r.read().decode('utf-8')
        return json.loads(txt) if txt else None

    def leer(self, tabla, params):
        return self._req('GET', tabla, params)

    def actualizar(self, tabla, filtro, valores):
        self.escrituras += 1
        return self._req('PATCH', tabla, filtro, valores, prefer='return=representation')

    def insertar(self, tabla, fila):
        self.escrituras += 1
        res = self._req('POST', tabla, None, fila, prefer='return=representation')
        return res[0] if isinstance(res, list) and res else res


def leer_env(ruta):
    vals = {}
    with open(ruta, encoding='utf-8') as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith('#') and '=' in linea:
                k, v = linea.split('=', 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals
