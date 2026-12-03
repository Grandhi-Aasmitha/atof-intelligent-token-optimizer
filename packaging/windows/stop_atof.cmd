@echo off
setlocal
set "PYTHON=%USERPROFILE%\.atof\runtime\venv\Scripts\python.exe"
if not exist "%PYTHON%" exit /b 0
"%PYTHON%" -I -m atof.runtime stop
exit /b %errorlevel%
