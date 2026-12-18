# SPDX-License-Identifier: GPL-3.0-or-later
<#
Renders the spawn-menu picture of every uniform in the mod and links it to its CustomUniformDefinition, without opening the
editor (SpawnSprites.cs says how). Unity must be closed. Then run Build Mod.
The pictures land in Assets\<ModName>\sprites and, with -CopyTo, in that folder too.

They are called <Prefix><uniform>_SpawnMenuSprite.png, the uniform's name without "Uniform-" and a final " 0". For names of your
own give -Names a text file with a line for each uniform that should have one:
  Uniform-British-Musician 1 = Drummer

  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Render-SpawnSprites.ps1 -ModName MyMod
#>
param(
    [Parameter(Mandatory = $true)][string]$ModName,   # the mod's folder under Assets
    [string]$Prefix = '',
    [string]$Names,
    [string]$CopyTo,
    [string]$Project,
    [string]$Unity,
    [string]$Log = (Join-Path $env:TEMP 'holdfast-spawn-sprites.log')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HoldfastPaths.ps1')
$Project = Find-SdkProject $Project
$Unity = Find-Unity $Unity $Project
$mod = Find-ModFolder $Project $ModName
$arguments = @('-modFolder', "Assets/$ModName")
if ($Prefix) { $arguments += '-spritePrefix', $Prefix }
if ($Names) { $arguments += '-spriteNames', (Resolve-Path $Names).Path }
Invoke-UnityMethod $Project $Unity @('SpawnSprites.cs') 'SpawnSprites.RenderAll' 'spawn sprites' $Log $arguments
if ($CopyTo) {
    New-Item -ItemType Directory -Force $CopyTo | Out-Null
    Copy-Item (Join-Path $mod 'sprites\*.png') $CopyTo -Force
    Write-Host "pictures copied to $CopyTo"
}
