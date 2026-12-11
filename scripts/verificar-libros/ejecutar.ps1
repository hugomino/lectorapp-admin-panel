# Lo lanza la tarea programada «LectorApp-verificar-libros» (registrar-tarea.ps1).
# Escribe en Supabase SOLO si VERIFICAR_LIBROS_ACTIVO=1 está en el .env del panel; si no, hace la pasada en seco.
$ErrorActionPreference = 'Stop'
$aqui  = Split-Path -Parent $MyInvocation.MyCommand.Path
$envPanel = Join-Path $aqui '..\..\.env.local'
if (-not (Test-Path $envPanel)) { $envPanel = Join-Path $env:USERPROFILE 'lectorapp-admin-panel\.env.local' }
$datos = Join-Path $env:LOCALAPPDATA 'CuartelGeneral\verificar-libros'
$salida = Join-Path $datos (Get-Date -Format 'yyyy-MM-dd_HHmm')
New-Item -ItemType Directory -Force $salida | Out-Null
$env:PYTHONIOENCODING = 'utf-8'
$ErrorActionPreference = 'Continue'
& python -I (Join-Path $aqui 'verificar_libros.py') --env $envPanel --salida $salida --cache (Join-Path $datos 'cache') --aplicar *> (Join-Path $salida 'registro.txt')
# Se guardan las 60 últimas ejecuciones.
Get-ChildItem $datos -Directory | Where-Object Name -ne 'cache' | Sort-Object Name -Descending | Select-Object -Skip 60 | Remove-Item -Recurse -Force
