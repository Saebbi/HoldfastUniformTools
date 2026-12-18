# SPDX-License-Identifier: GPL-3.0-or-later
<#
Takes a hat, or a whole uniform, out of the game's own files, as a base to build on: its mesh on every LOD (..\stock_hat.py says
what is in the files) and its textures as PNGs.
  stock_hat.json or stock_body.json, stock_textures.json
  stock-{diffuse,normal,specular,occlusion}.png     the hat's or the body's tile of the game's character atlas, as it is
                                                    stored (a normal map is DXT5nm: x in alpha, y in green)
  stock-*.rgba.gz                                   the same pixels raw (RGBA, rows from the top), for Python
With -Uniform also the hands' maps (stock-hands-*), or with -Other sabre that second material's (stock-sabre-*).
With -Umod the uniform comes out of a .umod instead (..\umod_uniform.py); use another modder's only with their permission.

The game's files are only read. Its textures are crunched, which only Unity decodes, so Unity runs once in batch mode: it
must be closed. Run it again after a game update. What comes out is the game's own art: don't publish it by itself.

  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Get-StockUniform.ps1 -Prefab Uniform-British-Guard-1 -Out stock\bearskin
  ... -Prefab Uniform-British-Rifleman-1 -Out stock\rifleman -Uniform
  ... -Prefab Uniform-British-Hussar-1 -Out stock\hussar -Uniform -Other sabre
  ... -Umod <file.umod> -Prefab "Uniform-British-Hussar 0" -Out stock\other
#>
param(
    [Parameter(Mandatory = $true)][string]$Prefab,   # the uniform prefab's name; ..\game_scan.py finds them
    [Parameter(Mandatory = $true)][string]$Out,      # the folder to write to
    [switch]$Uniform,                                # the whole uniform, not only its hat
    [switch]$Body,                                   # only the maps of the body's tile
    [string]$Other,                                  # with -Uniform: what its second material is for, if not the hands (e.g. sabre)
    [string]$Umod,                                   # take it out of this .umod, not the game
    [string]$Prefix = '',                            # before the .json files' names
    [string]$Project,
    [string]$Unity,
    [string]$Log = (Join-Path $env:TEMP 'holdfast-stock.log')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HoldfastPaths.ps1')
if ($Uniform -and $Body) { throw 'give -Uniform or -Body, not both' }
if ($Umod -and ($Uniform -or $Body -or $Other)) { throw '-Umod always takes the whole uniform: leave out -Uniform, -Body and -Other' }
if ($Other -and -not $Uniform) { throw '-Other goes with -Uniform' }
$Project = Find-SdkProject $Project
$Unity = Find-Unity $Unity $Project
Assert-UnityClosed
New-Item -ItemType Directory -Force $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$tools = Split-Path $PSScriptRoot
$more = @()
if ($Prefix) { $more += '--prefix', $Prefix }
if ($Umod) { & python -I -X utf8 (Join-Path $tools 'umod_uniform.py') $Umod $Prefab $Out @more }
else {
    if ($Uniform) { $more += '--uniform' }
    if ($Body) { $more += '--body' }
    if ($Other) { $more += '--other', $Other }
    & python -I -X utf8 (Join-Path $tools 'stock_hat.py') $Out --prefab $Prefab @more
}
if ($LASTEXITCODE -ne 0) { throw "reading $Prefab failed ($LASTEXITCODE)" }
$jobs = Join-Path $Out "${Prefix}stock_textures.json"
Invoke-UnityMethod $Project $Unity @('StockTextures.cs') 'StockTextures.Extract' 'stock textures' $Log @('-stockJobs', $jobs, '-stockOut', $Out)
foreach ($n in (Get-Content $jobs -Raw | ConvertFrom-Json).textures | ForEach-Object { $_.name }) {
    if (-not (Test-Path (Join-Path $Out "stock-$n.png"))) { throw "Unity wrote no stock-$n.png; see $Log" }
}
Write-Host "$Prefab in $Out"
