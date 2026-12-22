@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python -m venv .venv || goto fail
) else (
  py -3 -m venv .venv || goto fail
)
.venv\Scripts\python.exe -m pip install --upgrade pip || goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
.venv\Scripts\python.exe manage.py migrate || goto fail
.venv\Scripts\python.exe manage.py check || goto fail
.venv\Scripts\python.exe manage.py test || goto fail
echo.
echo Setup and Django tests completed.
echo Next: run create_admin.bat, then start_server.bat.
pause
exit /b 0
:fail
echo.
echo Setup failed. Read the error above and check Python and internet connectivity.
pause
exit /b 1
