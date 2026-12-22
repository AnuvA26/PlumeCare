@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment not found. Run setup_windows.bat first.
  pause
  exit /b 1
)
echo Starting Django on all network interfaces at port 8000...
echo Local: http://127.0.0.1:8000/
echo LAN:   http://192.168.65.165:8000/
echo Stop with CTRL+C.
.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
pause
