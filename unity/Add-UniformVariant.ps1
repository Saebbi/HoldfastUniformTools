# SPDX-License-Identifier: GPL-3.0-or-later
<#
Adds a uniform for another Holdfast class by copying one you have already made in the SDK project, so the SDK's Uniform
System window isn't needed for retextures of the same model:
  textures\<Prefix>_<Name>_Diffuse.png   the new diffuse, with a copy of the template's import settings (.meta)
  textures\<Prefix>_<Name>_Normal.png, <Prefix>_<Name>_Specular.tga, <Prefix>_<Name>_AO.png
                                         only with -Normal / -Specular / -AO: the variant's own maps, with the template's
                                         import settings for that map (-SharedMaps <Other>: wear <Prefix>_<Other>_*'s instead)
  <Prefix>_<Name>_Uniform.mat            the template material with the new diffuse (and own maps); the rest stays shared
  Uniform-<Faction>-<Class> N.prefab     the template uniform prefab with the class and material swapped
  CustomUniformDefinition N.prefab       the template definition with the class, uniform name and first-person options swapped

The template is your first uniform. Make it once with the Uniform System window and name its files after the same pattern:
textures\<Prefix>_Line_Diffuse.png (and _Normal.png, _Specular.tga, _AO.png), <Prefix>_Line_Uniform.mat,
"Uniform-British-ArmyLineInfantry 0.prefab" and a CustomUniformDefinition that lists it. For another, give -Template,
-TemplateClass and -Faction.

With -Material <Name> in place of -Name and the maps, the class wears a coat another class already has: no texture or
material is made, and the uniform prefab and the definition use <Prefix>_<Name>_Uniform.mat. A class that wore another's coat
this way and is then given its own (-Name and -Diffuse) keeps its uniform prefab and definition: its
Uniform-<Faction>-<Class> 0 moves to the new material.

Files that already exist are left alone, so running it again only refreshes the texture. A class's uniform is found again by
its name (Uniform-<Faction>-<Class> N) and its material, and its definition by its class and a uniform of that class in its
list. Unity re-imports the files the next time it opens the project or gets focus.

  powershell -NoProfile -ExecutionPolicy Bypass -File unity\Add-UniformVariant.ps1 -ModName MyMod -Prefix My -Name Grenadier -PlayerClass Grenadier -Diffuse My_Grenadier_Diffuse.png
  ... -Name Light -PlayerClass LightInfantry -Diffuse <...Diffuse.png> -Normal <...Normal.png> -Specular <...Specular.tga> -AO <...AO.png>
  ... -PlayerClass Sapper -Material Grenadier
  ... -Name Music -PlayerClass Musician -Diffuse <...Diffuse.png> -SpecialCarryable FifeBritish
#>
param(
    [Parameter(Mandatory = $true)][string]$ModName,       # the mod's folder under Assets
    [Parameter(Mandatory = $true)][string]$Prefix,        # what the mod's files are called after: <Prefix>_<Name>_Diffuse.png
    [string]$Name,                                        # file-name key: <Prefix>_<Name>_Diffuse.png, <Prefix>_<Name>_Uniform.mat
    [Parameter(Mandatory = $true)][string]$PlayerClass,   # PlayerClass enum name, e.g. Grenadier, LightInfantry, Musician, Sergeant
    [string]$Diffuse,                                     # the generated diffuse PNG (with -Name)
    [string]$Material,                                    # in place of -Name and the maps: wear <Prefix>_<Material>_Uniform.mat, which exists
    [string]$Normal,                                      # optional: the variant's own normal map (else the template's is shared)
    [string]$Specular,                                    # optional: the variant's own specular map (else the template's is shared)
    [string]$AO,                                          # optional: the variant's own ambient occlusion map (else the template's is shared)
    [string]$SharedMaps,                                  # optional, in place of -Normal/-Specular/-AO: wear the own normal, specular and AO maps
                                                          # of the variant of this name
    [string]$Template = 'Line',                           # copy <Prefix>_<Template>_Uniform.mat and its uniform prefab and definition
    [string]$TemplateClass = 'ArmyLineInfantry',
    [string]$Faction = 'British',                         # the template's faction, as its uniform prefab names it
    [string]$CuffColor,                                   # FPColor name for the first-person arms; default: the template's
    [string]$SleeveColor,
    [string]$SpecialCarryable,                            # CarryableObjectType name (Musician: MarchingDrumBritish, FifeBritish; FlagBearer: BearingFlag)
    [string]$Project                                      # the SDK project; default: the one in the Steam library
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'HoldfastPaths.ps1')
$ModFolder = Find-ModFolder (Find-SdkProject $Project) $ModName

# Enum values from the SDK: Misc Scripts\PlayerClass.cs, FPModel.cs (FPColor), CarryableObjectType.cs
$classes = @{ None = 0; ArmyLineInfantry = 1; NavalMarine = 2; NavalCaptain = 3; NavalSailor = 4; NavalSailor2 = 5; ArmyInfantryOfficer = 6
    CoastGuard = 7; Carpenter = 8; Surgeon = 9; Rifleman = 10; LightInfantry = 11; FlagBearer = 12; Customs = 13; Guard = 16; Grenadier = 18
    Musician = 19; Sergeant = 20; Cannoneer = 21; Rocketeer = 22; Sapper = 23; Hussar = 24; Dragoon = 25 }
$fpColors = @{ Green = 0; Black = 1; Red = 2; White = 3; Brown = 4; Yellow = 5; Grey = 6; Blue = 7; Lightblue = 8; Pink = 9; DarkGrey = 10; LightGrey = 11 }
# Flag bearers take BearingFlag, as the game's own do: only BearingFlag (weapon 22 / carryable 51) is swapped for the
# regiment's flag. FlagBritish is the old faction flag, which pressing Q would put in the bearer's hand instead.
# A MarchingDrum* musician also needs a drum in his uniform mesh (the carryable is only the sticks): model one into it.
$carryables = @{ None = 0; FlagBritish = 7; MarchingDrumBritish = 10; FifeBritish = 11; BearingFlag = 51 }

if (-not $classes.ContainsKey($PlayerClass)) { throw "unknown PlayerClass '$PlayerClass'. One of: $($classes.Keys -join ', ')" }
foreach ($c in @($CuffColor, $SleeveColor) | Where-Object { $_ }) { if (-not $fpColors.ContainsKey($c)) { throw "unknown FPColor '$c'. One of: $($fpColors.Keys -join ', ')" } }
if ($SpecialCarryable -and -not $carryables.ContainsKey($SpecialCarryable)) { throw "unknown carryable '$SpecialCarryable'. One of: $($carryables.Keys -join ', ')" }
if ($Material) { if ($Name -or $Diffuse -or $Normal -or $Specular -or $AO -or $SharedMaps) { throw '-Material shares a material that exists: leave out -Name, -Diffuse, -Normal, -Specular, -AO and -SharedMaps' } }
elseif (-not $Name -or -not $Diffuse) { throw 'give -Name and -Diffuse (a new material), or -Material (one that exists)' }
if ($SharedMaps -and ($Normal -or $Specular -or $AO)) { throw '-SharedMaps wears another variant''s maps: leave out -Normal, -Specular and -AO' }
if ($Diffuse) { $Diffuse = (Resolve-Path $Diffuse).Path }
if ($Normal) { $Normal = (Resolve-Path $Normal).Path }
if ($Specular) { $Specular = (Resolve-Path $Specular).Path }
if ($AO) { $AO = (Resolve-Path $AO).Path }

$utf8 = New-Object System.Text.UTF8Encoding $false
function Read-Text([string]$p) { [System.IO.File]::ReadAllText($p) }
function Write-Text([string]$p, [string]$t) { [System.IO.File]::WriteAllText($p, $t, $utf8) }
function Get-AssetGuid([string]$metaPath) {
    if ((Read-Text $metaPath) -match '(?m)^guid: ([0-9a-f]{32})') { return $Matches[1] }
    throw "no guid in $metaPath"
}
function New-Meta([string]$templateMeta, [string]$newMeta) {
    $g = [guid]::NewGuid().ToString('N')
    Write-Text $newMeta ([regex]::Replace((Read-Text $templateMeta), '(?m)^guid: [0-9a-f]{32}', "guid: $g"))
    return $g
}
# Replace a pattern that must occur exactly $count times (guards against a template that changed shape).
function Set-Exact([string]$text, [string]$pattern, [string]$replacement, [int]$count, [string]$what) {
    $n = [regex]::Matches($text, $pattern).Count
    if ($n -ne $count) { throw "$what`: expected $count match(es) of /$pattern/, found $n" }
    return [regex]::Replace($text, $pattern, $replacement)
}
function Find-Prefab([string]$filter, [string]$pattern) {
    Get-ChildItem $ModFolder -Filter $filter | Where-Object { (Read-Text $_.FullName) -match $pattern } | Select-Object -First 1
}

$texDir = Join-Path $ModFolder 'textures'
$tplTex = Join-Path $texDir "${Prefix}_${Template}_Diffuse.png"
$tplMat = Join-Path $ModFolder "${Prefix}_${Template}_Uniform.mat"
if ($Material) {
    # 1-2. Another class's coat: its material as it is
    $newMat = Join-Path $ModFolder "${Prefix}_${Material}_Uniform.mat"
    if (-not (Test-Path "$newMat.meta")) { throw "no material $newMat; make it first (-Name $Material -Diffuse ...)" }
    $matGuid = Get-AssetGuid "$newMat.meta"
    Write-Host "material    shared   $newMat"
}
else {
    # 1. Texture
    $newTex = Join-Path $texDir "${Prefix}_${Name}_Diffuse.png"
    Copy-Item $Diffuse $newTex -Force
    if (Test-Path "$newTex.meta") { $texGuid = Get-AssetGuid "$newTex.meta"; Write-Host "texture     updated  $newTex" }
    else { $texGuid = New-Meta "$tplTex.meta" "$newTex.meta"; Write-Host "texture     added    $newTex" }

    # 1b. The variant's own normal / specular / ambient occlusion maps. Each becomes a GUID swap in the material:
    #     template map -> own map.
    $mapSwaps = @()
    foreach ($map in @(@{ File = $Normal; Kind = 'Normal'; Tpl = "${Prefix}_${Template}_Normal.png"; Slot = '_BumpMap' },
                       @{ File = $Specular; Kind = 'Specular'; Tpl = "${Prefix}_${Template}_Specular.tga"; Slot = '_SpecGlossMap' },
                       @{ File = $AO; Kind = 'AO'; Tpl = "${Prefix}_${Template}_AO.png"; Slot = '_OcclusionMap' })) {
        if (-not $map.File) { continue }
        $tplMap = Join-Path $texDir $map.Tpl
        if (-not (Test-Path "$tplMap.meta")) { throw "template $($map.Kind.ToLower()) map not found: $tplMap" }
        $dest = Join-Path $texDir ("${Prefix}_${Name}_$($map.Kind)" + [System.IO.Path]::GetExtension($map.File))
        Copy-Item $map.File $dest -Force
        if (Test-Path "$dest.meta") { $g = Get-AssetGuid "$dest.meta"; Write-Host ("{0,-11} updated  {1}" -f $map.Kind.ToLower(), $dest) }
        else { $g = New-Meta "$tplMap.meta" "$dest.meta"; Write-Host ("{0,-11} added    {1}" -f $map.Kind.ToLower(), $dest) }
        $mapSwaps += @{ From = (Get-AssetGuid "$tplMap.meta"); To = $g; What = "material $($map.Slot)" }
    }
    # 1c. Or another variant's own maps, worn as they are (-SharedMaps): the same GUID swap, to that variant's maps
    if ($SharedMaps) {
        foreach ($map in @(@{ Kind = 'Normal'; Ext = '.png'; Slot = '_BumpMap' }, @{ Kind = 'Specular'; Ext = '.tga'; Slot = '_SpecGlossMap' },
                           @{ Kind = 'AO'; Ext = '.png'; Slot = '_OcclusionMap' })) {
            $own = Join-Path $texDir ("${Prefix}_${SharedMaps}_$($map.Kind)" + $map.Ext)
            if (-not (Test-Path "$own.meta")) { throw "no $own; give the $SharedMaps its own maps first (-Normal, -Specular, -AO)" }
            $tplMap = Join-Path $texDir ("${Prefix}_${Template}_$($map.Kind)" + $map.Ext)
            $mapSwaps += @{ From = (Get-AssetGuid "$tplMap.meta"); To = (Get-AssetGuid "$own.meta"); What = "material $($map.Slot)" }
            Write-Host ("{0,-11} shared   {1}" -f $map.Kind.ToLower(), $own)
        }
    }

    # 2. Material
    $newMat = Join-Path $ModFolder "${Prefix}_${Name}_Uniform.mat"
    if (Test-Path $newMat) {
        # existing material: only wire in own maps it doesn't use yet
        $matGuid = Get-AssetGuid "$newMat.meta"
        $t = Read-Text $newMat; $changed = $false
        foreach ($s in $mapSwaps) { if ($t -match "guid: $($s.From)") { $t = Set-Exact $t "guid: $($s.From)" "guid: $($s.To)" 1 $s.What; $changed = $true } }
        if ($changed) { Write-Text $newMat $t; Write-Host "material    updated  $newMat" } else { Write-Host "material    exists   $newMat" }
    }
    else {
        $t = Read-Text $tplMat
        $t = Set-Exact $t "(?m)^  m_Name: ${Prefix}_${Template}_Uniform$" "  m_Name: ${Prefix}_${Name}_Uniform" 1 'material name'
        $t = Set-Exact $t "guid: $(Get-AssetGuid "$tplTex.meta")" "guid: $texGuid" 2 'material _BaseMap/_MainTex'
        foreach ($s in $mapSwaps) { $t = Set-Exact $t "guid: $($s.From)" "guid: $($s.To)" 1 $s.What }
        Write-Text $newMat $t
        $matGuid = New-Meta "$tplMat.meta" "$newMat.meta"
        Write-Host "material    added    $newMat"
    }
}

# 3. Uniform prefab (one per class and material; the SDK names them Uniform-<Faction>-<Class> N)
$tplMatGuid = Get-AssetGuid "$tplMat.meta"
$tplUniformName = "Uniform-${Faction}-$TemplateClass 0"
$uniform = Find-Prefab "Uniform-${Faction}-$PlayerClass *.prefab" "guid: $matGuid"
$firstUniform = Join-Path $ModFolder "Uniform-${Faction}-$PlayerClass 0.prefab"
if ($uniform) { $uniformName = $uniform.BaseName; Write-Host "uniform     exists   $($uniform.FullName)" }
elseif (-not $Material -and (Test-Path $firstUniform)) {
    # The class wore another class's coat (-Material) and now has its own: its "0" uniform
    # moves to the new material
    $t = Read-Text $firstUniform
    $was = @(Get-ChildItem $ModFolder -Filter "${Prefix}_*_Uniform.mat" | Where-Object { $t -match "guid: $(Get-AssetGuid "$($_.FullName).meta")" })
    if ($was.Count -ne 1) { throw "$firstUniform wears $($was.Count) of the mod's uniform materials; expected the one it shared" }
    $t = Set-Exact $t "guid: $(Get-AssetGuid "$($was[0].FullName).meta")" "guid: $matGuid" 5 'uniform materials (LOD0-4)'
    Write-Text $firstUniform $t
    $uniformName = "Uniform-${Faction}-$PlayerClass 0"
    Write-Host "uniform     moved    $firstUniform (from $($was[0].Name) to its own material)"
}
else {
    $n = 0; while (Test-Path (Join-Path $ModFolder "Uniform-${Faction}-$PlayerClass $n.prefab")) { $n++ }
    $uniformName = "Uniform-${Faction}-$PlayerClass $n"
    $t = Read-Text (Join-Path $ModFolder "$tplUniformName.prefab")
    $t = Set-Exact $t "(?m)^  m_Name: $([regex]::Escape($tplUniformName))$" "  m_Name: $uniformName" 1 'uniform root name'
    $t = Set-Exact $t '(?m)^  playerClass: \d+$' "  playerClass: $($classes[$PlayerClass])" 1 'uniform class'
    $t = Set-Exact $t "guid: $tplMatGuid" "guid: $matGuid" 5 'uniform materials (LOD0-4)'
    $path = Join-Path $ModFolder "$uniformName.prefab"
    Write-Text $path $t
    New-Meta (Join-Path $ModFolder "$tplUniformName.prefab.meta") "$path.meta" | Out-Null
    Write-Host "uniform     added    $path"
}

# 4. Spawn-menu definition. One per uniform, except that musicians and flag bearers get one per instrument or flag
#    (run the script once per -SpecialCarryable; the uniform, material and textures are shared). It is found by the
#    uniform's name in its list, or by its class and any uniform of that class in its list (a script of yours may have
#    pointed it at another uniform of the class).
$listed = '(?m)^  - {0}$'
$ofClass = $listed -f ([regex]::Escape("Uniform-${Faction}-$PlayerClass ") + '\d+')
$def = Get-ChildItem $ModFolder -Filter 'CustomUniformDefinition *.prefab' | Where-Object {
    $dt = Read-Text $_.FullName
    (($dt -match ($listed -f [regex]::Escape($uniformName))) -or
     (($dt -match "(?m)^  playerClass: $($classes[$PlayerClass])$") -and ($dt -match $ofClass))) -and
    (-not $SpecialCarryable -or $dt -match "(?m)^  allowedSpecialCarryableObject: $($carryables[$SpecialCarryable])$")
} | Select-Object -First 1
if ($def) { Write-Host "definition  exists   $($def.FullName)" }
else {
    $tplDef = Find-Prefab 'CustomUniformDefinition *.prefab' ($listed -f [regex]::Escape($tplUniformName))
    if (-not $tplDef) { throw "no CustomUniformDefinition lists $tplUniformName" }
    $n = 0; while (Test-Path (Join-Path $ModFolder "CustomUniformDefinition $n.prefab")) { $n++ }
    $defName = "CustomUniformDefinition $n"
    $t = Read-Text $tplDef.FullName
    $t = Set-Exact $t "(?m)^  m_Name: $([regex]::Escape($tplDef.BaseName))$" "  m_Name: $defName" 1 'definition name'
    $t = Set-Exact $t '(?m)^  playerClass: \d+$' "  playerClass: $($classes[$PlayerClass])" 1 'definition class'
    $t = Set-Exact $t ($listed -f [regex]::Escape($tplUniformName)) "  - $uniformName" 1 'definition uniform list'
    if ($CuffColor) {
        $t = Set-Exact $t '(?m)^  firstPersonCuffColor: \d+$' "  firstPersonCuffColor: $($fpColors[$CuffColor])" 1 'cuff colour'
        $t = Set-Exact $t '(?m)^  firstPersonCuffColors: [0-9a-f]{2}$' ('  firstPersonCuffColors: {0:x2}' -f $fpColors[$CuffColor]) 1 'cuff colours'
    }
    if ($SleeveColor) {
        $t = Set-Exact $t '(?m)^  firstPersonSleeveColor: \d+$' "  firstPersonSleeveColor: $($fpColors[$SleeveColor])" 1 'sleeve colour'
        $t = Set-Exact $t '(?m)^  firstPersonSleeveColors: [0-9a-f]{2}$' ('  firstPersonSleeveColors: {0:x2}' -f $fpColors[$SleeveColor]) 1 'sleeve colours'
    }
    if ($SpecialCarryable) {
        $t = Set-Exact $t '(?m)^  allowedSpecialCarryableObject: \d+$' "  allowedSpecialCarryableObject: $($carryables[$SpecialCarryable])" 1 'special carryable'
    }
    $path = Join-Path $ModFolder "$defName.prefab"
    Write-Text $path $t
    New-Meta "$($tplDef.FullName).meta" "$path.meta" | Out-Null
    Write-Host "definition  added    $path"
}
