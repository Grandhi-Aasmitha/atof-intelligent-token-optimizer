@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run install_atof.cmd first.
  exit /b 1
)
set "ATOF_ANALYTICS_ENABLED=1"
echo Starting local ATOF Universal on port 8080.
echo Dashboard: http://127.0.0.1:8080/dashboard
echo Stop with Ctrl+C. Do not run another ATOF service on the same port.
".venv\Scripts\python.exe" -I -m atof.universal_cli serve --port 8080
exit /b %errorlevel%
