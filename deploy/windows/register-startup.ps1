$ErrorActionPreference = 'Stop'
$name = 'News Reader Studio Bridge'
$root = Split-Path (Split-Path $PSScriptRoot)
$python = (Resolve-Path (Join-Path $root 'backend\.venv\Scripts\python.exe')).Path
$script = (Resolve-Path (Join-Path $PSScriptRoot 'studio_bridge.py')).Path
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($user -ne 'patrick25ws\sp') { throw 'Run as the Studio owner on this machine.' }
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT45S'
$action = New-ScheduledTaskAction -Execute $python -Argument ('-B "' + $script + '"') -WorkingDirectory $PSScriptRoot
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 120 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists. Review before replacing.' }
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Start the restricted Windows Studio bridge after boot.'
