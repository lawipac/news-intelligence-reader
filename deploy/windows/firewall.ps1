#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$name = 'Reader-Studios-Private-3I'
$deny = 'Reader-Studios-Block-Other-3I'
if (!(Get-NetFirewallRule -Name $deny -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name $deny -DisplayName 'Reader Studios block other sources' -Direction Inbound -Action Block -Protocol TCP -LocalAddress 192.168.1.78 -LocalPort 8880,8881,8882 -RemoteAddress '0.0.0.0-192.168.1.55','192.168.1.57-255.255.255.255' -Profile Any | Out-Null
}
if (!(Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name $name -DisplayName 'Reader Studios from news only' -Direction Inbound -Action Allow -Protocol TCP -LocalAddress 192.168.1.78 -LocalPort 8880,8881,8882 -RemoteAddress 192.168.1.56 -Profile Any | Out-Null
}
$r = Get-NetFirewallRule -Name $name,$deny -PolicyStore ActiveStore
$r | Format-Table DisplayName,Enabled,Action,Direction
$r | Get-NetFirewallAddressFilter | Format-List LocalAddress,RemoteAddress
$r | Get-NetFirewallPortFilter | Format-List Protocol,LocalPort
