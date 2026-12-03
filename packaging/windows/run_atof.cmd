@echo off
setlocal
set "PYTHON=%USERPROFILE%\.atof\runtime\venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo Run install_atof.cmd first.
  exit /b 1
)
"%PYTHON%" -I -m atof.runtime start
exit /b %errorlevel%
