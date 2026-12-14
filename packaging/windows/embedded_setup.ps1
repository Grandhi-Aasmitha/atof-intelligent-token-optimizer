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
$payload=Join-Path $root 'embedded-payload.zip'
Assert-Plain $payload
Add-Type -AssemblyName System.IO.Compression.FileSystem
$parent=[IO.Path]::GetFullPath($env:LOCALAPPDATA)
Assert-Plain $parent
$stage=Join-Path $parent ('ATOF-embedded-stage-'+[Guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($stage)|Out-Null
try {
    $expected=[Collections.Generic.Dictionary[string,object]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach($entry in $files){
        $name=$entry.Name
        if($name -notmatch '^venv/[A-Za-z0-9_.+ /-]+$' -or $name -match '(^|/)\.{1,2}(/|$)' -or $name -match '//|[. ](/|$)'){throw 'Unsafe embedded filename'}
        $expected.Add($name,$entry.Value)
    }
    $seen=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $zip=[IO.Compression.ZipFile]::OpenRead($payload)
    try {
        $total=0L
        if($zip.Entries.Count -ne ($expected.Count+1)){throw 'Embedded archive inventory mismatch'}
        foreach($entry in $zip.Entries) {
            $name=$entry.FullName
            if(-not $seen.Add($name)){throw 'Duplicate embedded filename'}
            if($name -eq 'embedded-manifest.json'){
                if($entry.Length -ne (Get-Item -LiteralPath $manifest).Length){throw 'Embedded manifest length mismatch'}
                $destination=Join-Path $stage 'embedded-manifest.json'
            }else{
                if(-not $expected.ContainsKey($name) -or $entry.Length -ne $expected[$name].size){throw 'Unexpected embedded file'}
                $destination=Join-Path $stage $name
            }
            $total+=$entry.Length
            if($total -gt 536870912){throw 'Embedded payload exceeds limit'}
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($destination))|Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,$destination,$false)
            if($name -eq 'embedded-manifest.json'){
                if((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ine $approved){throw 'Embedded manifest checksum mismatch'}
            }elseif((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ine $expected[$name].sha256){throw 'Embedded file checksum mismatch'}
        }
    }finally{$zip.Dispose()}
    if(-not $seen.Contains('venv/Scripts/python.exe') -or -not $seen.Contains('embedded-manifest.json')){throw 'Missing interpreter or manifest'}
    $python=Join-Path $stage 'venv/Scripts/python.exe'
    & $python -B -I -m atof.embedded_runtime --bundle $stage
    if($LASTEXITCODE -ne 0){throw 'Embedded runtime initialization failed'}
}finally{Remove-Item -LiteralPath $stage -Recurse -Force}
