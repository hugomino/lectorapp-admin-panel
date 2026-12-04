# Arranca el panel de administración en este ordenador, sin Vercel.
#
# - Escucha solo en 127.0.0.1:3100: nadie de la red de casa ni de Internet
#   puede entrar directamente.
# - El acceso desde el móvil o desde fuera de casa se hace con
#   `tailscale serve` (ver docs/PANEL-LOCAL.md), que publica el panel por
#   HTTPS solo dentro de la red privada de Tailscale del CEO.
# - Las claves viven en .env.local (no se versiona). Este script no las
#   muestra nunca: solo comprueba que existen.
#
# Uso (PowerShell, desde la carpeta del panel):
#   powershell -ExecutionPolicy Bypass -File scripts\panel-local.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\panel-local.ps1 -Rebuild

param(
  [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

# 1. Variables obligatorias en .env.local (solo los nombres; nunca se imprimen los valores).
$envFile = Join-Path $raiz '.env.local'
if (-not (Test-Path $envFile)) {
  Write-Host 'Falta .env.local. Cópialo de .env.example y rellena los valores (ver docs/PANEL-LOCAL.md).' -ForegroundColor Red
  exit 1
}
$obligatorias = @('SUPABASE_URL', 'SUPABASE_SERVICE_ROLE_KEY', 'ADMIN_PANEL_PASSWORD', 'ADMIN_SESSION_SECRET')
$contenido = Get-Content $envFile
$faltan = @()
foreach ($nombre in $obligatorias) {
  $linea = $contenido | Where-Object { $_ -match "^\s*$nombre\s*=\s*\S" }
  if (-not $linea) { $faltan += $nombre }
}
if ($faltan.Count -gt 0) {
  Write-Host ("Faltan valores en .env.local: " + ($faltan -join ', ')) -ForegroundColor Red
  exit 1
}

# 2. Dependencias y compilación (solo la primera vez o con -Rebuild).
if (-not (Test-Path (Join-Path $raiz 'node_modules'))) {
  Write-Host 'Instalando dependencias del proyecto (npm ci)...'
  npm ci
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if ($Rebuild -or -not (Test-Path (Join-Path $raiz '.next\BUILD_ID'))) {
  Write-Host 'Compilando el panel (npm run build)...'
  npm run build
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# 3. Arranque, solo en localhost.
Write-Host 'Panel en http://127.0.0.1:3100 (Ctrl+C para pararlo).' -ForegroundColor Green
Write-Host 'Desde el móvil: la dirección https://<este-equipo>.<tu-tailnet>.ts.net que da "tailscale serve status".'
npm run start:local
