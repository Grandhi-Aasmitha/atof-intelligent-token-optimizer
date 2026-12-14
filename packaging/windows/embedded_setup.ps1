param([Parameter(Mandatory=$true)][string]$Bundle)
$ErrorActionPreference='Stop'
# This script is shipped as trusted IDE code, outside the executable payload.
# Verify the machine-approved full manifest and every file before launching.
$root=[IO.Path]::GetFullPath($Bundle)
function Assert-Plain([string]$p) {
    $item=Get-Item -LiteralPath $p -Force
    while ($null -ne $item) {
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Linked embedded runtime path' }
        $item=if($item -is [IO.DirectoryInfo]){$item.Parent}else{$item.Directory}
    }
}
Assert-Plain $root
$manifest=Join-Path $root 'embedded-manifest.json'
Assert-Plain $manifest
$policy=Get-ItemProperty -LiteralPath 'HKLM:\Software\Policies\ATOF'
$approved=[string]$policy.ApprovedEmbeddedBundleSha256
if($approved -notmatch '^[a-fA-F0-9]{64}$' -or (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash -ine $approved) {
    throw 'Embedded runtime release not approved. Contact IT. No fallback attempted.'
}
if((Get-Item -LiteralPath $manifest).Length -gt 4194304){throw 'Manifest too large'}
$m=Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
if($m.schema -ne 'atof-embedded-python/1' -or $m.architecture -ne 'windows-x64' -or $m.python -ne '3.14.11'){throw 'Incompatible embedded release'}
$files=@($m.files.PSObject.Properties)
if($files.Count -lt 7 -or $files.Count -gt 10000){throw 'Invalid embedded inventory'}
$seen=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
$total=0L
foreach($entry in $files) {
    $name=$entry.Name
    if($name -notmatch '^venv/[A-Za-z0-9_.+ /-]+$' -or $name -match '(^|/)\.{1,2}(/|$)' -or $name -match '//'){throw 'Unsafe embedded filename'}
    $file=Join-Path $root $name
    Assert-Plain $file
    $info=Get-Item -LiteralPath $file
    $total+=$info.Length
    if($info.PSIsContainer -or $total -gt 536870912 -or $info.Length -ne $entry.Value.size -or (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $entry.Value.sha256){throw 'Embedded runtime integrity failed'}
    if(-not $seen.Add($name)){throw 'Duplicate embedded filename'}
}
foreach($item in Get-ChildItem -LiteralPath $root -Force -Recurse) {
    Assert-Plain $item.FullName
    if(-not $item.PSIsContainer -and $item.FullName -ne $manifest) {
        $rel=$item.FullName.Substring($root.TrimEnd('\').Length+1).Replace('\','/')
        if(-not $seen.Contains($rel)){throw 'Unexpected embedded runtime file'}
    }
}
if(-not $seen.Contains('venv/Scripts/python.exe')){throw 'Missing interpreter'}
$python=Join-Path $root 'venv/Scripts/python.exe'
& $python -B -I -m atof.embedded_runtime --bundle $root
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
