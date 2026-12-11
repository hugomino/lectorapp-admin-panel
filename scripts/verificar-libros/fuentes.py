"""Consultas a fuentes públicas por ISBN. Nunca se consulta Amazon (ver LEEME.md: las condiciones de
Afiliados prohíben robots y extracción de datos; el enlace se construye con el ISBN-10).

Todas las respuestas se guardan en una caché en disco para no repetir peticiones (y para que las
pruebas en seco sean repetibles).
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

AGENTE = 'LectorApp-verificador/1.0 (+https://lectorapp.es)'
PAUSA = 1.0  # segundos entre peticiones a la misma fuente (Open Library pide moderación)


class Fuentes:
    def __init__(self, cache_dir, sin_red=False):
        self.cache_dir = cache_dir
        self.sin_red = sin_red
        os.makedirs(cache_dir, exist_ok=True)
        self._ultima = {}
        self.google_bloqueado = False

    # ── HTTP con caché ───────────────────────────────────────────────────────
    def _ruta(self, url, ext):
        return os.path.join(self.cache_dir, hashlib.sha1(url.encode()).hexdigest()[:20] + ext)

    def _pedir(self, url, binario=False):
        """Devuelve (estado_http, cuerpo) usando la caché. Estado 0 = sin red o error de conexión."""
        ruta = self._ruta(url, '.bin' if binario else '.json')
        meta = ruta + '.meta'
        if os.path.exists(meta):
            with open(meta, encoding='utf-8') as f:
                estado = json.load(f)['estado']
            if estado in (200, 404):
                cuerpo = b''
                if estado == 200:
                    with open(ruta, 'rb') as f:
                        cuerpo = f.read()
                return estado, cuerpo
        if self.sin_red:
            return 0, b''
        host = urllib.parse.urlparse(url).netloc
        espera = PAUSA - (time.time() - self._ultima.get(host, 0))
        if espera > 0:
            time.sleep(espera)
        self._ultima[host] = time.time()
        req = urllib.request.Request(url, headers={'User-Agent': AGENTE, 'Accept': '*/*'})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                estado, cuerpo = r.status, r.read(12 * 1024 * 1024)
        except urllib.error.HTTPError as e:
            estado, cuerpo = e.code, b''
        except Exception:
            return 0, b''
        if estado in (200, 404):
            if estado == 200:
                with open(ruta, 'wb') as f:
                    f.write(cuerpo)
            with open(meta, 'w', encoding='utf-8') as f:
                json.dump({'estado': estado, 'url': url}, f)
        return estado, cuerpo

    def _json(self, url):
        estado, cuerpo = self._pedir(url)
        if estado != 200:
            return estado, None
        try:
            return estado, json.loads(cuerpo.decode('utf-8'))
        except ValueError:
            return 0, None

    # ── Open Library ─────────────────────────────────────────────────────────
    def open_library_isbn(self, isbn13):
        """Edición de Open Library por ISBN. Devuelve dict normalizado, {'no_existe': True} o None (fallo)."""
        estado, ed = self._json(f'https://openlibrary.org/isbn/{isbn13}.json')
        if estado == 404:
            return {'no_existe': True}
        if not ed:
            return None
        autores = []
        for a in ed.get('authors') or []:
            clave = a.get('key')
            if clave:
                _, au = self._json(f'https://openlibrary.org{clave}.json')
                if au and au.get('name'):
                    autores.append(au['name'])
        titulo = ed.get('title') or ''
        if not autores:
            for w in ed.get('works') or []:
                _, obra = self._json(f"https://openlibrary.org{w.get('key')}.json")
                for a in (obra or {}).get('authors') or []:
                    clave = (a.get('author') or {}).get('key')
                    if clave:
                        _, au = self._json(f'https://openlibrary.org{clave}.json')
                        if au and au.get('name'):
                            autores.append(au['name'])
                break
        idiomas = [l.get('key', '').rsplit('/', 1)[-1] for l in ed.get('languages') or []]
        return {
            'fuente': 'open_library',
            'titulo': titulo,
            'subtitulo': ed.get('subtitle') or '',
            'autores': autores,
            'editorial': (ed.get('publishers') or [''])[0],
            'paginas': ed.get('number_of_pages'),
            'idiomas': idiomas,
            'tiene_portada': bool(ed.get('covers')),
        }

    def open_library_buscar(self, titulo, autor):
        """Búsqueda por título y autor. Devuelve lista de {titulo, autores, isbns}."""
        q = {'title': titulo, 'limit': '8', 'fields': 'title,author_name,isbn,language,edition_count'}
        if autor:
            q['author'] = autor
        _, res = self._json('https://openlibrary.org/search.json?' + urllib.parse.urlencode(q))
        if not res:
            return None
        return [{
            'titulo': d.get('title') or '',
            'autores': d.get('author_name') or [],
            'isbns': [i for i in (d.get('isbn') or []) if len(i) == 13][:40],
            'idiomas': d.get('language') or [],
        } for d in res.get('docs') or []]

    def portada_open_library(self, isbn13):
        """Bytes de la portada grande de Open Library por ISBN, o None."""
        url = f'https://covers.openlibrary.org/b/isbn/{isbn13}-L.jpg?default=false'
        estado, cuerpo = self._pedir(url, binario=True)
        return (url, cuerpo) if estado == 200 and cuerpo else (url, None)

    # ── Google Books (solo para comprobar la edición; sus imágenes no se copian) ──
    def google_books_isbn(self, isbn13):
        if self.google_bloqueado:
            return None
        estado, res = self._json(f'https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn13}')
        if estado == 429:
            self.google_bloqueado = True   # cuota agotada: no se insiste en esta ejecución
            return None
        if not res:
            return None
        items = res.get('items') or []
        if not items:
            return {'no_existe': True}
        v = items[0].get('volumeInfo') or {}
        return {
            'fuente': 'google_books',
            'titulo': v.get('title') or '',
            'subtitulo': v.get('subtitle') or '',
            'autores': v.get('authors') or [],
            'editorial': v.get('publisher') or '',
            'paginas': v.get('pageCount'),
            'idiomas': [v.get('language')] if v.get('language') else [],
        }

    # ── Portada actual de la ficha (nuestro almacenamiento u origen) ─────────
    def descargar(self, url):
        if not url:
            return None
        estado, cuerpo = self._pedir(url, binario=True)
        return cuerpo if estado == 200 and cuerpo else None
