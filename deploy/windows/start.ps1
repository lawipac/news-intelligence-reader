$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot)
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'studio_bridge.py'
if (-not (Get-NetIPAddress -IPAddress 192.168.1.78 -ErrorAction SilentlyContinue)) { throw 'Studio LAN address missing' }
if (Get-NetTCPConnection -State Listen -LocalAddress 192.168.1.78 -LocalPort 8880,8881,8882 -ErrorAction SilentlyContinue) { throw 'LAN port already in use' }
$process = Start-Process -FilePath $python -WindowStyle Hidden -ArgumentList @('-B', ('"' + $script + '"')) -PassThru
Start-Sleep -Seconds 3
if ($process.HasExited) { throw 'Bridge failed to start' }
Get-NetTCPConnection -State Listen -LocalPort 8880,8881,8882 | Select-Object LocalAddress,LocalPort,OwningProcess
