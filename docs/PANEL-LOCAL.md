# Panel en local con acceso remoto privado (Tailscale)

El panel deja de estar en Vercel. Corre en el ordenador del CEO y solo escucha en
`127.0.0.1:3100`. Para verlo desde el móvil o fuera de casa se usa **Tailscale**:
una red privada cifrada de extremo a extremo entre sus dispositivos. El panel no
queda expuesto a Internet.

```
Móvil (Tailscale) ──WireGuard cifrado──▶ Ordenador (Tailscale serve, HTTPS)
                                              └─▶ next start 127.0.0.1:3100 ──HTTPS──▶ Supabase (París)
```

## Por qué HTTPS y no `http://IP:3100`

Con `next start` el panel funciona en modo producción y la cookie de sesión lleva
`Secure` (`app/api/login/route.js`). Por `http://` desde otro dispositivo el
navegador no guarda la cookie y el inicio de sesión no funciona. `tailscale serve`
da un certificado HTTPS válido (`*.ts.net`) sin tocar el código.

## Puesta en marcha (una vez)

1. **Claves.** Copia `.env.example` a `.env.local` y rellena los valores. Los
   actuales están en Vercel (Settings → Environment Variables) o se sacan de
   Supabase (la `service_role` en Project Settings → API). Recomendado: generar un
   `ADMIN_SESSION_SECRET` nuevo y cambiar `ADMIN_PANEL_PASSWORD` al migrar.
   `.env.local` no se versiona (`.gitignore`).
2. **Arranque.** Desde la carpeta del panel:
   `powershell -ExecutionPolicy Bypass -File scripts\panel-local.ps1`
   (compila la primera vez; `-Rebuild` tras actualizar el código).
   Comprueba en el propio ordenador: <http://127.0.0.1:3100>.
3. **Tailscale** (cuenta gratuita, plan Personal):
   - instalar Tailscale en el ordenador y en el móvil e iniciar sesión con la misma cuenta;
   - en la consola de administración de Tailscale, activar **MagicDNS** y **HTTPS Certificates**;
   - en el ordenador: `tailscale serve --bg 3100`;
   - `tailscale serve status` muestra la dirección `https://<equipo>.<tailnet>.ts.net`.
   **No usar `tailscale funnel`**: eso sí lo publicaría en Internet.
4. Abre esa dirección en el móvil (con Tailscale conectado) e inicia sesión.

## Día a día

- El panel solo está disponible con el ordenador encendido y el script en marcha.
  Opcional: una tarea programada de Windows «al iniciar sesión» que lance el script.
- Actualizar: `git pull` en la carpeta del panel y el script con `-Rebuild`.
- Parar: Ctrl+C en la ventana del script. `tailscale serve reset` quita el acceso remoto.

## Después, en Vercel (lo hace el CEO cuando el panel local funcione)

Borrar el proyecto del panel en Vercel y sus variables de entorno. Valorar rotar la
clave de servicio de Supabase, porque ha estado guardada en Vercel: con las claves
secretas nuevas (`sb_secret_…`) se crea otra y se revoca la vieja sin afectar a la
app; con la `service_role` antigua (JWT) rotarla cambia también la clave `anon` que
usa la app, así que no se hace sin Desarrollo.
