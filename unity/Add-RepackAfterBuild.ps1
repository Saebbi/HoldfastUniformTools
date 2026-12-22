# SPDX-License-Identifier: GPL-3.0-or-later
<#
Makes the SDK's Build Mod run repack_umod.py by itself every time it finishes, so each build comes out small
(RepackAfterBuild.cs says how). Run it once; again only after moving this folder or Python. It adds two files to
Assets\HoldfastTools\Editor and changes nothing of the SDK's. If Unity is open, it takes them up when you click back into it.

  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Add-RepackAfterBuild.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Add-RepackAfterBuild.ps1 -Remove
#>
param(
    [string]$Project,
    [string]$Python = 'python',
    [switch]$Remove                                         # take it out again: builds stay as uMod makes them
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HoldfastPaths.ps1')
$Project = Find-SdkProject $Project
$editor = Join-Path $Project 'Assets\HoldfastTools\Editor'
$files = 'RepackAfterBuild.cs', 'RepackAfterBuild.txt'

if ($Remove) {
    foreach ($f in $files) { foreach ($p in "$editor\$f", "$editor\$f.meta") { if (Test-Path $p) { Remove-Item $p } } }
    Write-Host 'Build Mod no longer makes the mod smaller by itself.'
    return
}

$script = (Resolve-Path (Join-Path $PSScriptRoot '..\repack_umod.py')).Path
# the interpreter itself, not a launcher or an alias that only works in this window
$exe = & $Python -I -c 'import lzma, sys; print(sys.executable)'
if ($LASTEXITCODE -ne 0 -or -not $exe -or -not (Test-Path $exe)) { throw "no working Python 3 as '$Python'; give -Python <...\python.exe>" }
New-Item -ItemType Directory -Force $editor | Out-Null
Copy-Item (Join-Path $PSScriptRoot 'RepackAfterBuild.cs') $editor -Force
[System.IO.File]::WriteAllLines("$editor\RepackAfterBuild.txt", [string[]]@($exe, $script), (New-Object System.Text.UTF8Encoding $false))
Write-Host "Build Mod now makes the mod smaller by itself, with $exe and $script"
