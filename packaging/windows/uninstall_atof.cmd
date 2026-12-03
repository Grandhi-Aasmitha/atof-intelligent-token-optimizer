@echo off
setlocal
set "RUNTIME=%USERPROFILE%\.atof\runtime"
set "PYTHON=%RUNTIME%\venv\Scripts\python.exe"
if not exist "%PYTHON%" exit /b 0
"%PYTHON%" -I -m atof.runtime unregister
if errorlevel 1 exit /b 1
echo Managed runtime unregistered and stopped. Auto-start disabled.
echo Remove the ATOF plugins and their approved Copilot entries as needed.
echo To remove the installed runtime files, delete only "%RUNTIME%\venv" after closing IDEs.
echo Control, analytics and workspace grants are retained outside the runtime directory.
exit /b 0
