param([ValidateRange(1,65535)][int]$Port = 8081)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $Python -PathType Leaf)) { throw 'Run Install-ATOFUniversal.ps1 first.' }
Set-Location -LiteralPath $Root
$env:ATOF_ANALYTICS_ENABLED = '1'
& $Python -m atof.universal_cli serve --port $Port
if ($LASTEXITCODE -ne 0) { throw 'ATOF service exited unsuccessfully. Check whether the port is already occupied.' }
