# SPDX-License-Identifier: GPL-3.0-or-later
<#
Puts every British uniform of the mod in the game's American Revolution British faction too, which the SDK's own faction list
doesn't offer (RevolutionFaction.cs says what it makes and why). Run it after every change of a uniform and before
Render-SpawnSprites.ps1 and Build Mod: it refreshes its copies in place, and takes out those whose British uniform is gone.
Only copies it made itself are ever changed or taken out. Unity must be closed.

  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Add-RevolutionFaction.ps1 -ModName MyMod
#>
param(
    [Parameter(Mandatory = $true)][string]$ModName,   # the mod's folder under Assets
    [string]$Project,
    [string]$Unity,
    [string]$Log = (Join-Path $env:TEMP 'holdfast-revolution.log')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HoldfastPaths.ps1')
$Project = Find-SdkProject $Project
$Unity = Find-Unity $Unity $Project
$null = Find-ModFolder $Project $ModName
Invoke-UnityMethod $Project $Unity @('RevolutionFaction.cs') 'RevolutionFaction.Build' 'revolution faction' $Log @('-modFolder', "Assets/$ModName")
