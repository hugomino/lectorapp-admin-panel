# Registra la tarea de Windows «LectorApp-verificar-libros» (9:15 y 21:15) DESACTIVADA.
# Para activarla, con el «aprobado» del CEO:  Enable-ScheduledTask -TaskName 'LectorApp-verificar-libros'
# y poner VERIFICAR_LIBROS_ACTIVO=1 en el .env.local del panel (hacen falta las dos cosas para que escriba).
# Para quitarla: Unregister-ScheduledTask -TaskName 'LectorApp-verificar-libros' -Confirm:$false
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$aqui\ejecutar.ps1`""
$disparos = @((New-ScheduledTaskTrigger -Daily -At '09:15'), (New-ScheduledTaskTrigger -Daily -At '21:15'))
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'LectorApp-verificar-libros' -Action $accion -Trigger $disparos -Settings $ajustes -Description 'Verifica los libros nuevos de LectorApp (scripts/verificar-libros/LEEME.md)' -Force | Out-Null
Disable-ScheduledTask -TaskName 'LectorApp-verificar-libros' | Out-Null
Get-ScheduledTask -TaskName 'LectorApp-verificar-libros' | Select-Object TaskName, State
