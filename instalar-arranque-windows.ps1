# Arranca Madre CG al iniciar sesión en Windows (equivale a madre-cg.plist en el Mac).
# Uso, desde esta carpeta:  powershell -ExecutionPolicy Bypass -File .\instalar-arranque-windows.ps1
# Para quitarlo:            Unregister-ScheduledTask -TaskName "MadreCG" -Confirm:$false
$carpeta = $PSScriptRoot
$pythonw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $pythonw) { throw "No encuentro pythonw en el PATH. Instala Python 3.9 o posterior." }
$accion = New-ScheduledTaskAction -Execute $pythonw -Argument "-m mother_hq --siempre --no-abrir" -WorkingDirectory $carpeta
$disparador = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$ajustes = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "MadreCG" -Action $accion -Trigger $disparador -Settings $ajustes -Force | Out-Null
Write-Host "Tarea 'MadreCG' creada. Se iniciará en el próximo inicio de sesión; para probarla ya: Start-ScheduledTask -TaskName MadreCG"
