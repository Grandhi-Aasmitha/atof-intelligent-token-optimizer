param([ValidateRange(1,65535)][int]$Port = 8081, [switch]$AutoStart, [switch]$Verify)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
if (!(Test-Path -LiteralPath (Join-Path $Root 'pyproject.toml'))) { throw 'Apply the overlay to the existing ATOF repository first.' }
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $Python -PathType Leaf)) {
    & py -3.11 -m venv (Join-Path $Root '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 virtual environment creation failed.' }
}
& $Python -m pip install -e '.[dev]'
if ($LASTEXITCODE -ne 0) { throw 'ATOF dependency installation failed.' }
if ($Verify) {
    $Temp = Join-Path ([System.IO.Path]::GetTempPath()) ('atof-validation-' + [guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $Temp | Out-Null
    $oldControl = $env:ATOF_CONTROL_DB; $oldAnalytics = $env:ATOF_ANALYTICS_DB
    try {
        $env:ATOF_CONTROL_DB = Join-Path $Temp 'control.db'; $env:ATOF_ANALYTICS_DB = Join-Path $Temp 'analytics.db'
        & $Python -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw 'Regression failed; do not release this build.' }
    } finally {
        $env:ATOF_CONTROL_DB = $oldControl; $env:ATOF_ANALYTICS_DB = $oldAnalytics
        Remove-Item -LiteralPath $Temp -Recurse -Force
    }
}
if ($AutoStart) {
    $Name = 'ATOF-Universal-Local'
    if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) { throw 'Task already exists. Review it manually; no overwrite.' }
    $Launcher = Join-Path $PSScriptRoot 'Start-ATOFUniversal.ps1'
    $User = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $Action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -File "' + $Launcher + '" -Port ' + $Port) -WorkingDirectory $Root
    $Trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
    $Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
    $Settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $Name -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings | Out-Null
    Write-Host 'Registered per-user logon task. Not a Windows system service. Existing PowerShell policy is unchanged.'
}
Write-Host 'Installation complete. Start with scripts\Start-ATOFUniversal.ps1 (stop the old ATOF listener first).'
