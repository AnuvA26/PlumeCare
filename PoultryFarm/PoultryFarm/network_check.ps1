Write-Host "=== Poultry Farm Django LAN Check ===" -ForegroundColor Cyan
Write-Host "`n1. Local IPv4 addresses:"
Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred |
  Where-Object {$_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*"} |
  Select-Object InterfaceAlias,IPAddress,PrefixLength |
  Format-Table -AutoSize

Write-Host "`n2. Is Django listening on TCP 8000?"
$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listeners) {
  $listeners | Select-Object LocalAddress,LocalPort,State | Format-Table -AutoSize
  if (($listeners.LocalAddress -contains "127.0.0.1") -and
      -not ($listeners.LocalAddress -contains "0.0.0.0")) {
    Write-Host "WARNING: Django may be bound only to localhost. Start with runserver 0.0.0.0:8000." -ForegroundColor Yellow
  }
} else {
  Write-Host "No listener found. Start Django first: python manage.py runserver 0.0.0.0:8000" -ForegroundColor Red
}

Write-Host "`n3. Test local TCP port:"
Test-NetConnection -ComputerName 127.0.0.1 -Port 8000

Write-Host "`n4. From a phone on the same Wi-Fi, open:"
Write-Host "http://192.168.0.243:8000/"
Write-Host "If it does not open, check firewall, PC IP and router AP/client isolation."
