# SPDX-License-Identifier: GPL-3.0-or-later
<#
Gets ready what the examples work on: copies the SDK's example soldier's maps to examples\work and rasterises his mesh there.
Run it once, then the examples as the README shows. Needs the Holdfast SDK, and Python with numpy.
  powershell -NoProfile -ExecutionPolicy Bypass -File examples\Prepare.ps1 [-Project <...\Holdfast NaW Project - SDK>]
#>
param([string]$Project)
$ErrorActionPreference = 'Stop'
$tools = Split-Path $PSScriptRoot
. (Join-Path $tools 'unity\HoldfastPaths.ps1')
$ref = Join-Path (Find-SdkProject $Project) 'Assets\Holdfast Common\Model Examples\Character Model Reference Example'
$work = Join-Path $PSScriptRoot 'work'
New-Item -ItemType Directory -Force $work | Out-Null
Copy-Item (Join-Path $ref 'BritishInfantry_Diffuse.png'), (Join-Path $ref 'BritishInfantry_UVmap.png') $work -Force
$mesh = Join-Path $work 'uniform_lod0'
& python -I (Join-Path $tools 'mesh\fbx_mesh.py') (Join-Path $ref 'ExampleCharacter_New.FBX') Uniform_1_LOD0 "$mesh.json"
if ($LASTEXITCODE -ne 0) { throw "fbx_mesh.py failed ($LASTEXITCODE)" }
& python -I (Join-Path $tools 'mesh\uv_raster.py') "$mesh.json" $mesh
if ($LASTEXITCODE -ne 0) { throw "uv_raster.py failed ($LASTEXITCODE)" }
Write-Host "ready: $work"
