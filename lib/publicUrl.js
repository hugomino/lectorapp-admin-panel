// Construye una URL absoluta con el host que ve el navegador.
//
// Detrás de `tailscale serve`, Next.js recibe las peticiones en
// 127.0.0.1:3100, así que `request.url` apunta a localhost y una redirección
// hecha con él manda el navegador a https://localhost:3100 (que no existe en el
// móvil). Tailscale envía el host real en X-Forwarded-Host / Host.
export function publicUrl(path, request) {
  const headers = request.headers;
  const host = (headers.get('x-forwarded-host') || headers.get('host') || '').split(',')[0].trim();
  const proto = (headers.get('x-forwarded-proto') || '').split(',')[0].trim();
  if (!host) return new URL(path, request.url);
  const scheme = proto || (host.startsWith('localhost') || host.startsWith('127.0.0.1') ? 'http' : 'https');
  return new URL(path, `${scheme}://${host}`);
}
