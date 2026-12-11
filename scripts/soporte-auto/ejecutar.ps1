# Lo lanza la tarea programada «LectorApp-soporte-auto» (registrar-tarea.ps1).
# Escribe SOLO si SOPORTE_AUTO_ACTIVO=1 está en el .env.local del panel; si no, hace la pasada en seco.
$ErrorActionPreference = 'Stop'
$aqui  = Split-Path -Parent $MyInvocation.MyCommand.Path
$envPanel = Join-Path $aqui '..\..\.env.local'
if (-not (Test-Path $envPanel)) { $envPanel = Join-Path $env:USERPROFILE 'lectorapp-admin-panel\.env.local' }
$registro = Join-Path $env:USERPROFILE 'Cuartel-General\proyectos\lectorapp\soporte\reportes.csv'
$datos = Join-Path $env:LOCALAPPDATA 'CuartelGeneral\soporte-auto'
$salida = Join-Path $datos (Get-Date -Format 'yyyy-MM-dd_HHmm')
New-Item -ItemType Directory -Force $salida | Out-Null
$env:PYTHONIOENCODING = 'utf-8'
$ErrorActionPreference = 'Continue'
& python -I (Join-Path $aqui 'soporte_auto.py') --env $envPanel --registro $registro --salida $salida --cache (Join-Path $env:LOCALAPPDATA 'CuartelGeneral\verificar-libros\cache') --aplicar *> (Join-Path $salida 'registro.txt')
# Se guardan las 60 últimas ejecuciones.
Get-ChildItem $datos -Directory | Sort-Object Name -Descending | Select-Object -Skip 60 | Remove-Item -Recurse -Force
