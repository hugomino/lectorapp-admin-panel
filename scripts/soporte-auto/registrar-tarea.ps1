# Registra la tarea de Windows «LectorApp-soporte-auto» (9:45 y 21:45, después del verificador de libros) DESACTIVADA.
# Para activarla, con el «aprobado» del CEO:  Enable-ScheduledTask -TaskName 'LectorApp-soporte-auto'
# y poner SOPORTE_AUTO_ACTIVO=1 en el .env.local del panel (hacen falta las dos cosas para que escriba).
# Para quitarla: Unregister-ScheduledTask -TaskName 'LectorApp-soporte-auto' -Confirm:$false
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$aqui\ejecutar.ps1`""
$disparos = @((New-ScheduledTaskTrigger -Daily -At '09:45'), (New-ScheduledTaskTrigger -Daily -At '21:45'))
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'LectorApp-soporte-auto' -Action $accion -Trigger $disparos -Settings $ajustes -Description 'Soporte automático de LectorApp (scripts/soporte-auto/LEEME.md)' -Force | Out-Null
Disable-ScheduledTask -TaskName 'LectorApp-soporte-auto' | Out-Null
Get-ScheduledTask -TaskName 'LectorApp-soporte-auto' | Select-Object TaskName, State
