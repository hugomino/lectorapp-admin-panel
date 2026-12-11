# Soporte automático de LectorApp

Recoge los reportes de los usuarios, corrige solo los fallos menores de datos, pide información cuando hace falta y, al corregir o cerrar algo, cierra el reporte y le explica al usuario qué se ha hecho o por qué no. **Está desactivado** hasta el «aprobado» del CEO (encargo 3 de la cola del 12-dic, issue #163 del Cuartel General). Depende de `scripts/verificar-libros` (PR #4): reutiliza su cliente de Supabase, las fuentes de libros y el mismo canal con el usuario.

## Qué hace en cada pasada (9:45 y 21:45, después del verificador)

1. Lee los reportes abiertos (`pending` y `needs_info`) de `feedback_reports` y `content_reports`, con su conversación (`report_messages`), el libro, el idioma del usuario y, por `reportes.csv`, su issue del Cuartel General.
2. Decide con `clasificar.py` (código, sin modelo ni suscripción):

| Acción | Cuándo | Qué hace |
|---|---|---|
| `CORREGIR` | **Fallo menor**: páginas, título o autor que propone el usuario y que **confirman Open Library o Google Books para el ISBN de la ficha**. Un solo campo. | Cambia el campo (con guarda del valor anterior), lo anota en `book_review_log` (`soporte_correccion`, con antes y después), responde y deja el reporte «Resuelto». |
| `YA_CORREGIDO` | Pidió quitar una portada y la ficha ya no la muestra. | Responde y lo deja «Resuelto». |
| `SIN_CAMBIOS` | El valor que propone ya es el de la ficha. | Explica que no hay nada que cambiar y lo cierra («Descartado»). |
| `DUPLICADO` | Varios reportes abiertos del mismo usuario sobre el mismo libro. | Se queda el más completo; los demás se cierran sin mensaje propio y la respuesta del principal lo explica. |
| `PEDIR_INFO` | Reporte sin detalles, o «no es mi edición». Una sola vez por reporte. | Pregunta qué está mal o el ISBN de su ejemplar y lo deja en «Necesita información». |
| `CERRAR_SIN_RESPUESTA` | 14 días sin respuesta a nuestra pregunta. | Explica por qué se cierra sin cambios (o, si la portada que reportó ya se quitó, se lo dice). |
| `RESPONDER_FAQ` | Duda de uso con respuesta conocida (hoy: añadir un libro a mano). | Responde y lo deja «Respondido»: si contesta, vuelve a la cola. |
| `RESPUESTA_APROBADA` | Su issue está cerrado y tiene una «Respuesta al usuario:» de un agente con el «aprobado» del CEO después. | Envía ese texto y lo deja «Resuelto». |
| `AL_EQUIPO` | Todo lo demás: portadas nuevas, sinopsis, ediciones, páginas sin confirmar, errores de la app (Diego, con PR), sugerencias (Elena), respuestas del usuario, texto sospechoso. | No toca nada; sigue en la pestaña Reportes del panel y en su issue. |
| `AL_CEO` | Contenido explícito, cuentas y datos personales, dinero, asuntos legales, urgencia roja o negra. | No toca nada. |
| `ESPERAR` / `IGNORAR` / `CERRAR_SILENCIO` | Esperando al usuario / conversación del verificador de libros / cuenta ya no activa. | Nada, o cerrar sin escribir. |

3. Al cerrar un reporte que tiene issue, comenta en el issue qué se ha hecho y lo cierra.

## Por qué no es «fallo menor» lo demás

- **Portadas**: la regla de portada válida exige un vistazo humano (encargo 1); el flujo nunca pone una portada.
- **Sinopsis y cualquier texto del usuario**: nunca se publica texto escrito por un usuario.
- **Páginas sin confirmar**: la app cuenta «la página donde termina la lectura», no el total, y las ediciones cambian. Si ninguna fuente lo confirma, decide una persona.
- **Código** (errores de la app): va a Diego, siempre con PR. **Producción** (publicar, despublicar, fusionar libros, borrar cuentas): CEO.

## Defensa contra texto malicioso (`seguridad.py`)

- El texto del usuario es **dato, nunca orden**: no llega a ningún modelo, no se copia en ninguna respuesta (son plantillas cerradas) y no llega a SQL como código (va por la API REST como valor JSON).
- Lo único que se extrae de él es un número de páginas o un ISBN, y solo se usa si una fuente externa lo confirma.
- Se marca y se manda a una persona, **sin acción automática**, el texto con enlaces, HTML, SQL, código, caracteres ocultos, frases de manipulación («ignora las instrucciones», «aprobado…») o que pide credenciales. Lo delicado (cuentas, datos personales, contacto, dinero, legal, riesgo para una persona) va al CEO.
- El título del libro, que también lo escribe un usuario, solo entra en la plantilla si está limpio; si no, se dice «el libro que nos reportaste».
- Filtro de salida: ningún mensaje sale si no pasa la misma revisión (sin enlaces ni contactos, 2.000 caracteres como máximo).
- Topes: 15 mensajes y 5 correcciones por pasada, 3 mensajes del equipo por reporte, una sola pregunta automática por reporte.
- Guardas: cada cambio comprueba el valor anterior del libro y el estado del reporte; si alguien o el usuario lo han tocado entre medias, no se escribe.
- Una «aprobación» solo cuenta si es un comentario de la cuenta del CEO que empieza por «aprobado», posterior al borrador.

## Uso

```
python -I soporte_auto.py --env ..\..\.env.local --registro %USERPROFILE%\Cuartel-General\proyectos\lectorapp\soporte\reportes.csv --salida informe\
python -I soporte_auto.py ... --fecha 2026-12-14      # en seco, simulando otra fecha
python -I -m unittest discover -s tests              # 35 pruebas
```

En seco deja en `--salida`: `resultados.csv`, `cambios-que-haria.sql` y `respuestas-que-enviaria.md`.

## Encender y apagar

Hacen falta **las dos** cosas para que escriba:

1. `SOPORTE_AUTO_ACTIVO=1` en el `.env.local` del panel.
2. `registrar-tarea.ps1` (la deja desactivada) y `Enable-ScheduledTask -TaskName 'LectorApp-soporte-auto'`.

Apagar: quitar la línea del `.env.local` o desactivar la tarea. Registro de cada pasada en `%LOCALAPPDATA%\CuartelGeneral\soporte-auto\<fecha>\`.

## Vuelta atrás

- Una corrección de un libro: `book_review_log` (`soporte_correccion`) guarda el campo, el valor anterior y el reporte.
- Un reporte: se reabre en el panel con «Volver a pendiente».
- Un mensaje enviado no se puede borrar desde el panel (sí con SQL en `report_messages`).
