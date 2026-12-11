# Verificación automática de libros

Comprueba los libros que añaden los usuarios, les pone el enlace de afiliado y la portada, y pide ayuda al usuario cuando no se puede verificar. **Está desactivado** hasta el «aprobado» del CEO (encargo 2 de la cola del 12-dic, issue #163 del Cuartel General).

## Qué hace, en cada pasada (9:15 y 21:15)

1. Lee los libros pendientes (`confirmed IS NULL`) y los publicados solos por el disparador de Open Library que aún no tienen la portada revisada.
2. **ISBN**: dígito de control, coherencia entre `isbn` e `isbn13`.
3. **Datos**: busca el ISBN en Open Library y Google Books (Google responde 429 sin clave), y usa el título que el robot de Amazon **ya guardó** en la ficha (`amazon_title`). Compara título, tomo («Bridgerton 3» ≠ «Bridgerton 4») y autor.
4. **Portada**: candidatas = la actual, Open Library por ISBN y la de Amazon ya guardada. Les pasa la parte automática de la regla de portada válida (resolución, márgenes, relleno y un detector de maquetas 3D por borde blanco). Una foto de usuario nunca se da por buena sola y una maqueta 3D nunca sustituye a una portada que ya existe.
5. **Enlace de afiliado**: `https://www.amazon.es/dp/<ISBN-10>?tag=<etiqueta>`, **sin consultar Amazon**. El ASIN de un libro impreso es su ISBN-10; comprobado con los 756 libros verificados que tienen ISBN 978 y enlace `/dp/` numérico: coincide en 751. Los ISBN 979 no tienen ISBN-10; esos se ponen a mano en el panel.
6. **Decide** (`decidir.py`):

| Estado | Qué pasa |
|---|---|
| `LISTO_PARA_VISTAZO` | Datos verificados por ISBN o ASIN: se ponen el enlace y la portada propuesta, y el libro espera en la pestaña **Portadas** del panel. Al confirmar la portada, el libro se publica (cambio en `app/(authenticated)/portadas/actions.js`). |
| `VERIFICADO` | Lo mismo, pero publicado directamente. Solo con `VERIFICAR_LIBROS_PUBLICAR_SIN_VISTAZO=1` y si la portada no parece 3D. |
| `CONTACTAR` | ISBN inválido, ISBN de otro libro, sin ninguna coincidencia o sin ninguna imagen: se escribe al usuario que lo añadió (ver abajo). |
| `REVISION_EQUIPO` | Dudoso, pero no por culpa del usuario: solo hay foto de usuario, la edición no está catalogada aunque la obra existe, las fuentes se contradicen, falta el autor... Va al panel y no se escribe a nadie. |
| `YA_PUBLICADO_OK` / `YA_PUBLICADO_REVISAR` | Libros ya publicados: nunca se despublican ni se escribe al usuario; los dudosos se anotan. |

7. **Respuestas**: lee lo que contestan los usuarios. Si traen un ISBN que casa, corrige el ISBN, verifica el libro y da las gracias. Si no, la conversación vuelve a «pendiente» y aparece en la pestaña **Reportes** del panel.

## Canal con el usuario

Dentro de la app, con lo que ya existe (sql/33): se crea un reporte del libro a nombre del usuario (`content_reports`, `reason = 'other'`, `status = 'needs_info'`) con el mensaje del equipo en `report_messages`. El usuario lo ve en **Ayuda y soporte → Mis reportes**, con el aviso de mensaje nuevo en Inicio y en Ajustes, y contesta escribiendo. Sin correo y sin datos nuevos del usuario. Para mandar una **foto** hoy tiene que usar «Contactar con soporte → Añadir una captura» (llega como mensaje aparte); adjuntar la foto en la misma conversación necesita una versión de la app.

Límites: 10 peticiones por pasada, 2 por usuario, solo a cuentas activas y una sola vez por libro (se anota en `book_review_log`, `verificacion_contacto`).

## Uso

```
python -I verificar_libros.py --env ..\..\.env.local --salida informe\            # en seco (por defecto)
python -I verificar_libros.py --entrada libros.json --salida informe\             # con un volcado, sin Supabase
python -I -m unittest discover -s tests                                         # 23 pruebas
```

En seco deja en `--salida`: `resultados.csv`, `cambios-que-haria.sql` y `mensajes-que-enviaria.md`.

## Encender y apagar

Hacen falta **las dos** cosas para que escriba:

1. `VERIFICAR_LIBROS_ACTIVO=1` en el `.env.local` del panel.
2. `Enable-ScheduledTask -TaskName 'LectorApp-verificar-libros'` (la registra `registrar-tarea.ps1`, que la deja desactivada; si se mueve la carpeta, hay que volver a registrarla).

Apagar: quitar la línea del `.env.local` o desactivar la tarea. Registro de cada pasada en `%LOCALAPPDATA%\CuartelGeneral\verificar-libros\<fecha>\`.

## Por qué así

- **Código y no un modelo**: todo lo comprobable con datos se hace con código y no gasta suscripción. Lo único que el código no ve (foto de un ejemplar, pegatina, otra obra) se deja para un vistazo en el panel.
- **Tarea de Windows y no n8n**: n8n 2.x trae desactivado el nodo para ejecutar programas (`executeCommand` está en la lista de nodos excluidos del paquete instalado), y el robot de Amazon ya funciona así.
- **Sin Amazon**: las condiciones de Afiliados prohíben usar «robots o herramientas similares de recopilación y extracción de datos». Este flujo no abre Amazon: construye el enlace con el ISBN.

## Descargas seguras (H-01)

Toda descarga pasa por `seguro.py`: solo http/https (puertos 80/443), DNS resuelto y rechazado si alguna IP no es pública (privadas, loopback, link-local/metadata, CGNAT, IPv6 local y embebidas), conexión a la IP ya comprobada (sin rebinding), redirecciones a mano con la misma comprobación en cada salto, máximo 12 MB y 30 s, y `image/*` obligatorio para portadas. Pruebas: `tests/test_seguro.py`.
