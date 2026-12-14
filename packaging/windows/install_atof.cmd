@echo off
setlocal
cd /d "%~dp0"
set "RUNTIME=%USERPROFILE%\.atof\runtime"
set "PYTHON=%RUNTIME%\venv\Scripts\python.exe"
if exist "%PYTHON%" (
  "%PYTHON%" -I -c "import struct,sys; assert sys.version_info[:2]==(3,11) and struct.calcsize('P')==8, 'Python 3.11 x64 required'"
  if errorlevel 1 goto failed
  "%PYTHON%" -I "%~dp0check_core_upgrade.py" --before-stop
  if errorlevel 1 goto failed
) else (
  py -3.11 -c "import struct; assert struct.calcsize('P') == 8, 'Python x64 required'"
  if errorlevel 1 goto failed
)
if exist "%RUNTIME%\runtime.json" (
  "%PYTHON%" -I -m atof.runtime stop
  rem Old versions can reject a duplicate manifest; preflight below must pass.
)
if not exist "%PYTHON%" (
  py -3.11 -m venv "%RUNTIME%\venv"
  if errorlevel 1 goto failed
)
"%PYTHON%" -I "%~dp0check_core_upgrade.py"
if errorlevel 1 goto failed
"%PYTHON%" -I -m pip --isolated --disable-pip-version-check install --no-index --find-links "%~dp0wheelhouse" --upgrade --force-reinstall --no-deps atof-intelligent-token-optimizer
if errorlevel 1 goto failed
"%PYTHON%" -I -m pip --isolated --disable-pip-version-check install --no-index --find-links "%~dp0wheelhouse" --upgrade atof-intelligent-token-optimizer
if errorlevel 1 goto failed
"%PYTHON%" -I -m pip check
if errorlevel 1 goto failed
"%PYTHON%" -I -m atof.foundation
if errorlevel 1 goto failed
"%PYTHON%" -I -m atof.runtime register %*
if errorlevel 1 goto failed
"%PYTHON%" -I -m atof.runtime start
if errorlevel 1 goto failed
echo ATOF installed and running. Both IDEs discover the shared runtime.
exit /b 0
:failed
echo Installation failed. Verify approved Python 3.11 x64, the wheelhouse and port. Existing service is not forcibly terminated. Re-run after resolving the issue.
exit /b 1
