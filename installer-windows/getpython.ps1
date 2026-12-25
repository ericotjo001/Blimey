# Download a portable Python WITH Tkinter (python-build-standalone) into pyembx\
# Used by setup.bat when no Python is found. Same source and checks as src\embx.py.
param([Parameter(Mandatory = $true)][string]$Dest)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$arch = 'x86_64'
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') { $arch = 'aarch64' }
elseif (-not [Environment]::Is64BitOperatingSystem) { $arch = 'i686' }
$triple = "$arch-pc-windows-msvc"

Write-Host "Looking up the newest portable Python (python-build-standalone) ..."
function Get-Text([string]$Url) {
    $c = (Invoke-WebRequest -UseBasicParsing $Url).Content
    if ($c -is [byte[]]) { $c = [Text.Encoding]::UTF8.GetString($c) }
    return $c
}
$latest = Get-Text 'https://raw.githubusercontent.com/astral-sh/python-build-standalone/latest-release/latest-release.json' | ConvertFrom-Json
$prefix = $latest.asset_url_prefix.TrimEnd('/')
$raw = Get-Text "$prefix/SHA256SUMS"

$pattern = '^([0-9a-f]{64})\s+\*?(cpython-3\.(\d+)\.(\d+)\+\d+-' + [regex]::Escape($triple) + '-install_only\.tar\.gz)$'
$builds = @()
foreach ($line in ($raw -split "`n")) {
    $m = [regex]::Match($line.Trim(), $pattern)
    if ($m.Success) {
        $builds += [pscustomobject]@{ Sha = $m.Groups[1].Value; Name = $m.Groups[2].Value
                                      Minor = [int]$m.Groups[3].Value; Patch = [int]$m.Groups[4].Value }
    }
}
$pick = $null
foreach ($minor in @(12, 13)) {
    $pick = $builds | Where-Object { $_.Minor -eq $minor } | Sort-Object Patch -Descending | Select-Object -First 1
    if ($pick) { break }
}
if (-not $pick) { $pick = $builds | Sort-Object Minor, Patch -Descending | Select-Object -First 1 }
if (-not $pick) { throw "No portable Python build for $triple in the newest release." }

$tmp = Join-Path $env:TEMP ("pyembx-" + [guid]::NewGuid().ToString() + ".tar.gz")
try {
    Write-Host "Downloading $($pick.Name) (about 30-45 MB) ..."
    Invoke-WebRequest -UseBasicParsing -Uri ("$prefix/" + $pick.Name.Replace('+', '%2B')) -OutFile $tmp
    $hash = (Get-FileHash -Algorithm SHA256 $tmp).Hash.ToLower()
    if ($hash -ne $pick.Sha) { throw "The download is damaged (SHA-256 checksum does not match)." }
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $old = Join-Path $Dest 'python'
    if (Test-Path $old) { Remove-Item -Recurse -Force $old }
    Write-Host "Unpacking ..."
    & tar.exe -xzf $tmp -C $Dest
    if ($LASTEXITCODE -ne 0) { throw "tar.exe could not unpack the archive." }
    if (-not (Test-Path (Join-Path $Dest 'python\python.exe'))) { throw "Unexpected archive layout." }
    Write-Host "Portable Python ready: $Dest\python\python.exe"
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $tmp
}
