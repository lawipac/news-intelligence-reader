# Windows Studio access · 3I.12B

Keep all three Studios running on loopback. From the Reader repository run the following in an administrator PowerShell window once. Confirm the block rule excludes 192.168.1.56 and the active allow rule covers TCP 8880, 8881 and 8882 on 192.168.1.78 from 192.168.1.56 alone. Decline any generic Windows prompt to allow Python on entire networks.

~~~powershell
.\deploy\windows\firewall.ps1
~~~

On the Studio PC, register-startup.ps1 registers the News Reader Studio Bridge task once from elevated PowerShell as the Studio owner. The limited task starts 45 seconds after boot and retries failed starts every minute up to 120 times. It runs the bridge only. Verify the three Studio services separately. Use start.ps1 only for manual fallback when the task and bridge are stopped. Run check_bridge.py to check the APIs.

~~~powershell
.\deploy\windows\start.ps1
backend\.venv\Scripts\python.exe -B deploy\windows\check_bridge.py
~~~

The checks simulate the peer in memory and contact only loopback. They use existing key files in the two sibling Studio directories. No credentials are stored in the bridge. The three LAN listeners share a process separate from the Studios. Only Reader metadata, speech and translation paths are forwarded. The source check uses the socket peer. This trusted LAN configuration uses plain HTTP. Keep both hosts on a controlled network with stable addresses. Prefer encrypted transport if the network changes. Do not publish these ports through Traefik or NAT.

For rollback identify the owning PID on 192.168.1.78 with Get-NetTCPConnection, confirm the process command line references studio_bridge.py and stop only that process with Stop-Process -Id followed by the verified PID. In administrator PowerShell remove both dedicated rules with Remove-NetFirewallRule -Name Reader-Studios-Private-3I,Reader-Studios-Block-Other-3I. Loopback services remain independent.
