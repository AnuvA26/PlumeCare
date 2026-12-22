@echo off
echo This script adds a Windows Firewall inbound rule for Django TCP port 8000.
echo Right-click this file and choose "Run as administrator".
net session >nul 2>&1
if not "%errorlevel%"=="0" (
  echo ERROR: Administrator permission is required.
  pause
  exit /b 1
)
netsh advfirewall firewall add rule name="Poultry Django TCP 8000" dir=in action=allow protocol=TCP localport=8000 profile=private
if errorlevel 1 (
  echo Firewall rule creation failed.
  pause
  exit /b 1
)
echo Firewall rule added for Private network profile.
echo Ensure your Wi-Fi network is marked Private in Windows settings.
pause
