# SPDX-License-Identifier: GPL-3.0-or-later
<#
Adds a regiment's flag to the SDK project by copying the SDK's ready-made Maltese flag (Holdfast Common/Model Examples), so the
Flag System window isn't needed. The mod must hold a uniform already; the regiment's name links the two:
  textures\flag\<Prefix>_Flag_{Diffuse,Normal,Specular}.*   the painted maps, with the Maltese textures' import settings
  textures\flag\<Prefix>_Flag_Icon.png                     the equipment/spawn-menu icon, imported as a Sprite like the SDK's
  <Prefix>_Flag_Cloth.mat, <Prefix>_Flag_Pole.mat          the Maltese flag's materials with the new maps (AO stays the SDK's)
  Flag_<Regiment>_Regiment.prefab                          the Maltese flag prefab (cloth with its Cloth component, pike,
                                                           disabled box collider) with the new materials, root at the origin
  CustomFlagDefinition N.prefab                            regiment name, flag length, icon and the flag prefab's name
The flag mesh is the SDK's ExampleFlag.FBX, which already has Read/Write on and Mesh Compression off (the game crashes
otherwise). Files that already exist are left alone, so re-running it just refreshes the textures, except for two
things it always (re)applies: the flag's size (step 3b) and the definition's flag length.

Size: the game spawns a regiment's flag at scale 1 under the bearer's hand, in both the weapon and the carried (Q)
version, so the prefab's own size is what you see. The SDK's Maltese flag is a 0.97 m square on a 2.71 m pike; the
game's British regimental flag (British Flag Model) is 1.55 x 1.40 m on a 2.87 m pike whose butt is 0.80 m behind the
hand, measured from the game files. Step 3b scales the pike to the game's length and position, places the
cloth so that, -ClothScale times larger (uniformly, so the painted device stays round), its top edge stays under the
finial as the SDK has it, and fits the box collider (the flag's melee hit box) to the pike.

Cloth: the SDK cloth's constraints don't fit its vertices (its pinned points lie on two diagonals instead of along the
hoist), so in game the colour hung off the pike at odd angles. Step 5 runs FlagCloth.cs in Unity batch mode, which
rebuilds the cloth like the game's own flags: a 25 x 25 grid sized by -ClothScale in the mesh itself (the transform
stays at scale 1), the hoist column pinned, the game's damping and world-motion settings. Unity must be closed.
Paint the maps over the SDK's own (MalteseFlag_Diffuse.tif, ...): the cloth's area is x 121-1009, y 1139-2034, the hoist on the left.
  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Add-Flag.ps1 -ModName MyMod -Regiment "My Regiment" -Prefix My -Diffuse <...png> -Normal <...png> -Specular <...tga> -Icon <...png>
#>
param(
    [Parameter(Mandatory = $true)][string]$ModName,    # the mod's folder under Assets
    [Parameter(Mandatory = $true)][string]$Regiment,   # must match the uniform definitions' regiment name
    [Parameter(Mandatory = $true)][string]$Prefix,     # what the mod's files are called after
    [Parameter(Mandatory = $true)][string]$Diffuse,
    [Parameter(Mandatory = $true)][string]$Normal,
    [Parameter(Mandatory = $true)][string]$Specular,
    [Parameter(Mandatory = $true)][string]$Icon,
    [double]$FlagLength = 2.38,                     # melee reach; every vanilla flag uses 2.38 (the SDK allows 1.87-2.58)
    [double]$ClothScale = 1.5,                      # 0.97 m square -> 1.46 m (the game's: 1.55 x 1.40 m)
    [double]$PikeLength = 2.866,                    # the game's British pike
    [double]$PikeButt = -0.796,                     # its butt, metres along the pike from the hand (the flag's origin)
    [string]$Project,
    [string]$Unity,
    [string]$Log = (Join-Path $env:TEMP 'holdfast-flag.log')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HoldfastPaths.ps1')
$Project = Find-SdkProject $Project
$Unity = Find-Unity $Unity $Project
$ModFolder = Find-ModFolder $Project $ModName
Assert-UnityClosed                              # step 5 runs Unity on the project
$examples = Join-Path (Split-Path $ModFolder) 'Holdfast Common\Model Examples'
$ref = Join-Path $examples 'Flag Model Reference Example'
$modded = Join-Path $examples 'Flag Modded Example'
$utf8 = New-Object System.Text.UTF8Encoding $false
# (the SDK's example prefab is saved with CRLF line ends; Unity reads either, the anchored patterns below need LF)
function Read-Text([string]$p) { [System.IO.File]::ReadAllText($p) -replace "`r`n", "`n" }
function Write-Text([string]$p, [string]$t) { [System.IO.File]::WriteAllText($p, $t, $utf8) }
function Get-AssetGuid([string]$metaPath) { if ((Read-Text $metaPath) -match '(?m)^guid: ([0-9a-f]{32})') { return $Matches[1] }; throw "no guid in $metaPath" }
function New-Meta([string]$templateMeta, [string]$newMeta) {
    $g = [guid]::NewGuid().ToString('N')
    Write-Text $newMeta ([regex]::Replace((Read-Text $templateMeta), '(?m)^guid: [0-9a-f]{32}', "guid: $g"))
    return $g
}
function Set-Exact([string]$text, [string]$pattern, [string]$replacement, [int]$count, [string]$what) {
    $n = [regex]::Matches($text, $pattern).Count
    if ($n -ne $count) { throw "$what`: expected $count match(es) of /$pattern/, found $n" }
    return [regex]::Replace($text, $pattern, $replacement)
}
function Copy-Map([string]$file, [string]$templateMeta, [string]$destName) {
    $dir = Join-Path $ModFolder 'textures\flag'
    New-Item -ItemType Directory -Force $dir | Out-Null
    $dest = Join-Path $dir $destName
    Copy-Item (Resolve-Path $file).Path $dest -Force
    if (Test-Path "$dest.meta") { Write-Host "texture     updated  $dest"; return Get-AssetGuid "$dest.meta" }
    Write-Host "texture     added    $dest"
    return New-Meta $templateMeta "$dest.meta"
}

# 1. Maps and icon
$gD = Copy-Map $Diffuse (Join-Path $ref 'MalteseFlag_Diffuse.tif.meta') ("${Prefix}_Flag_Diffuse" + [IO.Path]::GetExtension($Diffuse))
$gN = Copy-Map $Normal (Join-Path $ref 'MalteseFlag_Normal.tif.meta') ("${Prefix}_Flag_Normal" + [IO.Path]::GetExtension($Normal))
$gS = Copy-Map $Specular (Join-Path $ref 'MalteseFlag_Specular.tif.meta') ("${Prefix}_Flag_Specular" + [IO.Path]::GetExtension($Specular))
$gI = Copy-Map $Icon (Join-Path $modded 'MalteseFlag_CustomEquipmentUISprite.png.meta') ("${Prefix}_Flag_Icon.png")
$tplD = Get-AssetGuid (Join-Path $ref 'MalteseFlag_Diffuse.tif.meta')
$tplN = Get-AssetGuid (Join-Path $ref 'MalteseFlag_Normal.tif.meta')
$tplS = Get-AssetGuid (Join-Path $ref 'MalteseFlag_Specular.tif.meta')

# 2. Materials (cloth and pike share the texture set)
$matGuids = @{}
foreach ($part in 'Cloth', 'Pole') {
    $tpl = Join-Path $ref "MalteseFlag_$part.mat"
    $dest = Join-Path $ModFolder "${Prefix}_Flag_$part.mat"
    if (Test-Path $dest) { $matGuids[$part] = Get-AssetGuid "$dest.meta"; Write-Host "material    exists   $dest"; continue }
    $t = Read-Text $tpl
    $t = Set-Exact $t "(?m)^  m_Name: MalteseFlag_$part$" "  m_Name: ${Prefix}_Flag_$part" 1 "$part material name"
    $t = Set-Exact $t "guid: $tplD" "guid: $gD" 2 "$part _BaseMap/_MainTex"
    $t = Set-Exact $t "guid: $tplN" "guid: $gN" 1 "$part _BumpMap"
    $t = Set-Exact $t "guid: $tplS" "guid: $gS" 1 "$part _SpecGlossMap"
    Write-Text $dest $t
    $matGuids[$part] = New-Meta "$tpl.meta" "$dest.meta"
    Write-Host "material    added    $dest"
}

# 3. Flag prefab
$flagName = "Flag_${Regiment}_Regiment"
$flagPath = Join-Path $ModFolder "$flagName.prefab"
$tplPrefab = Join-Path $modded 'Prefab_MalteseFlag.prefab'
if (Test-Path $flagPath) { Write-Host "flag        exists   $flagPath" }
else {
    $t = Read-Text $tplPrefab
    $t = Set-Exact $t '(?m)^  m_Name: Prefab_MalteseFlag$' "  m_Name: $flagName" 1 'flag root name'
    $t = Set-Exact $t "guid: $(Get-AssetGuid (Join-Path $ref 'MalteseFlag_Cloth.mat.meta'))" "guid: $($matGuids['Cloth'])" 1 'cloth material'
    $t = Set-Exact $t "guid: $(Get-AssetGuid (Join-Path $ref 'MalteseFlag_Pole.mat.meta'))" "guid: $($matGuids['Pole'])" 1 'pike material'
    # the SDK example's root carries a leftover scene position; a carried flag's root belongs at the origin
    $t = Set-Exact $t '(?m)^  m_LocalPosition: \{x: 594\.4663, y: 5\.8873253, z: 686\.3081\}$' '  m_LocalPosition: {x: 0, y: 0, z: 0}' 1 'flag root position'
    Write-Text $flagPath $t
    New-Meta "$tplPrefab.meta" "$flagPath.meta" | Out-Null
    Write-Host "flag        added    $flagPath"
}

# 3b. Size (always applied; computed from the SDK example's own numbers, so re-running gives the same result)
# Replace one line pattern inside the one class-$classId document that belongs to the GameObject named $goName.
function Edit-PrefabDoc([string]$text, [string]$goName, [int]$classId, [string]$pattern, [string]$replacement, [string]$what) {
    $docs = [regex]::Split($text, '(?m)^(?=--- !u!)')
    $go = $docs | Where-Object { $_ -match '^--- !u!1 &' -and $_ -match "(?m)^  m_Name: $([regex]::Escape($goName))$" } | Select-Object -First 1
    if (-not $go) { throw "$what`: no GameObject '$goName'" }
    $goId = [regex]::Match($go, '^--- !u!1 &(\d+)').Groups[1].Value
    $hits = 0
    for ($i = 0; $i -lt $docs.Count; $i++) {
        if ($docs[$i] -match "^--- !u!$classId &" -and $docs[$i] -match "(?m)^  m_GameObject: \{fileID: $goId\}$") {
            $docs[$i] = Set-Exact $docs[$i] $pattern $replacement 1 $what
            $hits++
        }
    }
    if ($hits -ne 1) { throw "$what`: expected one class-$classId component on '$goName', found $hits" }
    return ($docs -join '')
}
$inv = [System.Globalization.CultureInfo]::InvariantCulture
function F([double]$v) { return $v.ToString('0.#######', $inv) }
# the SDK Maltese flag: pike mesh (Flagpole_Maltese, turned 90 degrees about z) and cloth mesh (Flag_Maltese) along the pike
$poleCentre = 0.51792455; $poleHalf = 2.7085266 / 2; $poleZ0 = 0.06823585; $poleW = 0.13631204; $poleD = 0.10582591
$clothCentre = -0.031063795; $clothHalf = 0.48585612; $clothZ0 = 1.4038261
$finialGap = ($poleZ0 + $poleCentre + $poleHalf) - ($clothZ0 + $clothCentre + $clothHalf)   # cloth top -> pike top
$sp = $PikeLength / (2 * $poleHalf)
$poleZ = $PikeButt + $PikeLength / 2 - $sp * $poleCentre
$clothTop = $PikeButt + $PikeLength - $finialGap * $sp
$clothZ = $clothTop - $ClothScale * ($clothCentre + $clothHalf)
$t = Read-Text $flagPath
$before = $t
$pos = '(?m)^  m_LocalPosition: \{x: ([^,]+), y: ([^,]+), z: [^}]+\}$'
$scl = '(?m)^  m_LocalScale: \{x: [^,]+, y: [^,]+, z: [^}]+\}$'
$t = Edit-PrefabDoc $t 'Flagpole_Maltese' 4 $pos ('  m_LocalPosition: {x: $1, y: $2, z: ' + (F $poleZ) + '}') 'pike position'
$t = Edit-PrefabDoc $t 'Flagpole_Maltese' 4 $scl ('  m_LocalScale: {x: ' + (F $sp) + ', y: ' + (F $sp) + ', z: ' + (F $sp) + '}') 'pike scale'
$t = Edit-PrefabDoc $t 'Flag_Maltese' 4 $pos ('  m_LocalPosition: {x: $1, y: $2, z: ' + (F $clothZ) + '}') 'cloth position'
$t = Edit-PrefabDoc $t 'Flag_Maltese' 4 $scl '  m_LocalScale: {x: 1, y: 1, z: 1}' 'cloth scale (the size goes into the mesh, step 5)'
$t = Edit-PrefabDoc $t 'Box Collider' 65 '(?m)^  m_Size: \{[^}]+\}$' ('  m_Size: {x: ' + (F ($poleW * $sp)) + ', y: ' + (F ($poleD * $sp)) + ', z: ' + (F $PikeLength) + '}') 'collider size'
$t = Edit-PrefabDoc $t 'Box Collider' 65 '(?m)^  m_Center: \{[^}]+\}$' ('  m_Center: {x: 0, y: 0, z: ' + (F ($PikeButt + $PikeLength / 2)) + '}') 'collider centre'
if ($t -ne $before) { Write-Text $flagPath $t; Write-Host ("size        set      pike {0} m ({1}..{2} m), cloth x{3} (top at {4} m)" -f (F $PikeLength), (F $PikeButt), (F ($PikeButt + $PikeLength)), (F $ClothScale), (F $clothTop)) }
else { Write-Host "size        ok" }

# 4. Flag definition
$len = $FlagLength.ToString([System.Globalization.CultureInfo]::InvariantCulture)
$existing = Get-ChildItem $ModFolder -Filter 'CustomFlagDefinition *.prefab' | Where-Object { (Read-Text $_.FullName) -match "(?m)^  regimentName: $([regex]::Escape($Regiment))$" } | Select-Object -First 1
if ($existing) {
    $t = Read-Text $existing.FullName
    $u = Set-Exact $t '(?m)^  flagLength: .*$' "  flagLength: $len" 1 'flag length'
    if ($u -ne $t) { Write-Text $existing.FullName $u; Write-Host "definition  updated  $($existing.FullName) (flagLength $len)" }
    else { Write-Host "definition  exists   $($existing.FullName)" }
}
else {
    $n = 0; while (Test-Path (Join-Path $ModFolder "CustomFlagDefinition $n.prefab")) { $n++ }
    $defName = "CustomFlagDefinition $n"
    $scriptGuid = Get-AssetGuid (Join-Path (Split-Path $ModFolder) 'Holdfast Nations At War - SDK\ModOverloads\CustomFlagDefinition.cs.meta')
    $rnd = New-Object System.Random
    $ids = 1..3 | ForEach-Object { [long]($rnd.NextDouble() * 9e18) }
    $len = $FlagLength.ToString([System.Globalization.CultureInfo]::InvariantCulture)
    $yaml = @"
%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!1 &$($ids[0])
GameObject:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  serializedVersion: 6
  m_Component:
  - component: {fileID: $($ids[1])}
  - component: {fileID: $($ids[2])}
  m_Layer: 0
  m_Name: $defName
  m_TagString: Untagged
  m_Icon: {fileID: 0}
  m_NavMeshLayer: 0
  m_StaticEditorFlags: 0
  m_IsActive: 1
--- !u!4 &$($ids[1])
Transform:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  m_GameObject: {fileID: $($ids[0])}
  serializedVersion: 2
  m_LocalRotation: {x: 0, y: 0, z: 0, w: 1}
  m_LocalPosition: {x: 0, y: 0, z: 0}
  m_LocalScale: {x: 1, y: 1, z: 1}
  m_ConstrainProportionsScale: 0
  m_Children: []
  m_Father: {fileID: 0}
  m_LocalEulerAnglesHint: {x: 0, y: 0, z: 0}
--- !u!114 &$($ids[2])
MonoBehaviour:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  m_GameObject: {fileID: $($ids[0])}
  m_Enabled: 1
  m_EditorHideFlags: 0
  m_Script: {fileID: 11500000, guid: $scriptGuid, type: 3}
  m_Name:
  m_EditorClassIdentifier:
  regimentName: $Regiment
  flagLength: $len
  spawnMenuIconSprite: {fileID: 21300000, guid: $gI, type: 3}
  flagPath: $flagName

"@
    $defPath = Join-Path $ModFolder "$defName.prefab"
    Write-Text $defPath ($yaml -replace "`r`n", "`n")
    New-Meta (Join-Path $ModFolder 'CustomUniformDefinition 0.prefab.meta') "$defPath.meta" | Out-Null
    Write-Host "definition  added    $defPath"
}

# 5. Cloth: rebuilt in Unity like the game's own flags (FlagCloth.cs; see the top of this file)
Invoke-UnityMethod $Project $Unity @('FlagCloth.cs') 'FlagCloth.Build' 'flag cloth' $Log @('-flagPrefab', "Assets/$ModName/$flagName.prefab",
    '-clothMesh', "Assets/$ModName/meshes/${Prefix}_Flag_Cloth.asset", '-clothScale', (F $ClothScale))
