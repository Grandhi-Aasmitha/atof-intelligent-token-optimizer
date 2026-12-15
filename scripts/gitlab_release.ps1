$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Invoke-Checked([string]$File, [string[]]$Arguments) {
  & $File @Arguments
  if ($LASTEXITCODE -ne 0) { throw "$File failed with exit code $LASTEXITCODE" }
}
function Download-Archive([string]$Url, [string]$Archive, [string]$Destination) {
  Invoke-WebRequest -Uri $Url -OutFile $Archive -TimeoutSec 300
  New-Item -ItemType Directory -Force -Path $Destination | Out-Null
  tar -xf $Archive -C $Destination --strip-components=1
  if ($LASTEXITCODE -ne 0) { throw "Failed to extract $Url" }
}

if (-not $env:CI_COMMIT_TAG -or -not $env:CI_PROJECT_ID -or -not $env:CI_API_V4_URL -or -not $env:CI_JOB_TOKEN) { throw 'Run this only in a GitLab tag pipeline with CI_JOB_TOKEN.' }
$tagVersion = $env:CI_COMMIT_TAG -replace '^v', ''
$project = Get-Content pyproject.toml -Raw
if ($project -notmatch ('(?m)^version\s*=\s*"' + [regex]::Escape($tagVersion) + '"')) { throw "Release tag $($env:CI_COMMIT_TAG) does not match the source package version. Use a tag such as v0.18.1 for version 0.18.1." }
if (-not $env:ATOF_RELEASE_SIGNING_PRIVATE_KEY_BASE64) { throw 'Configure the protected, masked ATOF_RELEASE_SIGNING_PRIVATE_KEY_BASE64 variable before tagging a release.' }
if (-not (Get-Command python -ErrorAction SilentlyContinue) -or -not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue) -or -not (Get-Command mvn -ErrorAction SilentlyContinue)) { throw 'Windows release runner requires Python 3.11, Node/npm, Maven and JDK 25 on PATH.' }

$temp = Join-Path $env:TEMP ('atof-release-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
  Invoke-Checked python @('-m','pip','install','--disable-pip-version-check','PyInstaller==6.11.1')
  Invoke-Checked python @('-m','pip','install','--disable-pip-version-check','-e','.[dev]')
  Invoke-Checked python @('-m','pytest','-q')
  Invoke-Checked python @('scripts/build_windows_runtime.py','--output','packaging/windows/runtime')
  Invoke-Checked python @('scripts/build_python_runtime.py','--output','packaging/windows/python-runtime')
  Invoke-Checked python @('scripts/build_embedded_runtime.py','--output','packaging/windows/embedded-runtime')
  Invoke-Checked python @('scripts/stage_embedded_payload.py','--source','packaging/windows/embedded-runtime','--output','packaging/windows/embedded-staged')

  New-Item -ItemType Directory -Force -Path ide/vscode/runtime | Out-Null
  Copy-Item packaging/windows/runtime ide/vscode/runtime/windows-x64 -Recurse
  Copy-Item packaging/windows/python-runtime ide/vscode/runtime/windows-python-x64 -Recurse
  Copy-Item packaging/windows/embedded-staged ide/vscode/runtime/windows-embedded-x64 -Recurse
  Copy-Item packaging/windows/embedded_setup.ps1 ide/vscode/runtime/embedded_setup.ps1
  Push-Location ide/vscode
  try {
    Invoke-Checked npm @('run','check')
    Invoke-Checked npm @('test')
    Invoke-Checked npm @('exec','--yes','--package=@vscode/vsce@3.9.2','--','vsce','package','--no-dependencies','--out','ATOF-VSCode.vsix')
  } finally { Pop-Location }
  $env:ATOF_REQUIRE_EMBEDDED = '1'
  Invoke-Checked python @('scripts/package_artifacts.py','vscode')

  Download-Archive 'https://download.jetbrains.com/idea/ideaIC-2025.2.tar.gz' (Join-Path $temp 'idea252.tar.gz') (Join-Path $temp 'idea252')
  Invoke-Checked mvn @('--batch-mode','--no-transfer-progress','-Didea.home=' + (Join-Path $temp 'idea252'),'clean','verify')
  Invoke-Checked python @('scripts/verify_intellij_target.py','252','65')
  Invoke-Checked python @('scripts/package_artifacts.py','intellij')

  Download-Archive 'https://download.jetbrains.com/idea/idea-2026.3.tar.gz' (Join-Path $temp 'idea263.tar.gz') (Join-Path $temp 'idea263')
  $sdkBuild = (Get-Content (Join-Path $temp 'idea263/build.txt') -Raw).Trim()
  if ($sdkBuild -notmatch '^(IU-)?263\.7307\.200$') { throw "Unexpected IntelliJ 263 SDK build: $sdkBuild" }
  Invoke-Checked mvn @('--batch-mode','--no-transfer-progress','-Pidea263','-Didea.home=' + (Join-Path $temp 'idea263'),'clean','verify')
  Invoke-Checked python @('scripts/verify_intellij_target.py','263','69')
  Invoke-Checked python @('scripts/package_artifacts.py','intellij-263')

  Invoke-Checked python @('-m','pip','wheel','--only-binary=:all:','--wheel-dir','package-staging/wheelhouse','.')
  Invoke-Checked python @('-m','venv',(Join-Path $temp 'wheel-test'))
  $wheelPython = Join-Path $temp 'wheel-test/Scripts/python.exe'
  Invoke-Checked $wheelPython @('-m','pip','install','--no-index','--find-links','package-staging/wheelhouse','atof-intelligent-token-optimizer')
  Invoke-Checked $wheelPython @('-m','pip','check')
  Invoke-Checked python @('scripts/package_artifacts.py','core')
  Invoke-Checked python @('scripts/smoke_managed_windows.py','package-out/core/ATOF-Core-Windows.zip')

  $releaseDir = 'package-out/release'
  New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null
  foreach ($source in @('package-out/vscode/ATOF-VSCode.vsix','package-out/intellij/ATOF-IntelliJ-252.zip','package-out/intellij-263/ATOF-IntelliJ-263.zip','package-out/core/ATOF-Core-Windows.zip')) { Copy-Item $source $releaseDir }
  $packageBase = "$($env:CI_API_V4_URL)/projects/$($env:CI_PROJECT_ID)/packages/generic/atof/$tagVersion"
  Invoke-Checked python @('scripts/create_intellij_update_repositories.py',$tagVersion,$packageBase,$releaseDir)
  Invoke-Checked node @('scripts/sign_release_manifest.js',$releaseDir,$tagVersion)

  $headers = @{ 'JOB-TOKEN' = $env:CI_JOB_TOKEN }
  $names = @('ATOF-VSCode.vsix','ATOF-IntelliJ-252.zip','ATOF-IntelliJ-263.zip','ATOF-Core-Windows.zip','updatePlugins-252.xml','updatePlugins-263.xml','ATOF-Update-Manifest.json','ATOF-Update-Manifest.sig')
  $links = @()
  foreach ($name in $names) {
    $url = "$packageBase/$name"
    Invoke-WebRequest -Uri $url -Method Put -InFile (Join-Path $releaseDir $name) -Headers $headers -TimeoutSec 300 | Out-Null
    $links += @{ name = $name; url = $url; direct_asset_path = "/$name"; link_type = 'package' }
  }
  $body = @{ name = "ATOF $tagVersion"; tag_name = $env:CI_COMMIT_TAG; description = 'Signed ATOF IDE and Core release.'; assets = @{ links = $links } } | ConvertTo-Json -Depth 8
  Invoke-WebRequest -Uri "$($env:CI_API_V4_URL)/projects/$($env:CI_PROJECT_ID)/releases" -Method Post -Headers $headers -ContentType 'application/json' -Body $body -TimeoutSec 60 | Out-Null
} finally {
  Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
