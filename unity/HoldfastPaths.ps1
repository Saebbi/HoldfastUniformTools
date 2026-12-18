# SPDX-License-Identifier: GPL-3.0-or-later
# Shared by the scripts here (dot-sourced): finds the SDK project and Unity, and runs an editor script in batch mode.
# Set HOLDFAST_SDK to the SDK project's folder ("...\Holdfast NaW Project - SDK") or UNITY_EXE to Unity.exe when they
# aren't found, or give the scripts -Project and -Unity.

function Find-SdkProject([string]$Given) {
    if (-not $Given) { $Given = $env:HOLDFAST_SDK }
    $candidates = @()
    if ($Given) { $candidates += $Given }
    else {
        foreach ($root in @((Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath,
                            (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam' -ErrorAction SilentlyContinue).InstallPath) | Where-Object { $_ }) {
            $libraries = @($root)
            $vdf = Join-Path $root 'steamapps\libraryfolders.vdf'
            if (Test-Path $vdf) { $libraries += [regex]::Matches([System.IO.File]::ReadAllText($vdf), '"path"\s+"([^"]+)"') | ForEach-Object { $_.Groups[1].Value -replace '\\\\', '\' } }
            $candidates += $libraries | ForEach-Object { [System.IO.Path]::Combine($_, 'steamapps\common\Holdfast Nations At War - SDK\Holdfast NaW Project - SDK') }
        }
    }
    foreach ($p in $candidates) { if (Test-Path (Join-Path $p 'Assets\Holdfast Common')) { return (Resolve-Path $p).Path } }
    throw "the Holdfast SDK project was not found$(if ($Given) { " at $Given" }); give -Project <...\Holdfast NaW Project - SDK> or set HOLDFAST_SDK"
}

# The Unity the SDK project asks for (ProjectSettings\ProjectVersion.txt), from Unity Hub's folder
function Find-Unity([string]$Given, [string]$Project) {
    if (-not $Given) { $Given = $env:UNITY_EXE }
    if ($Given) {
        if (Test-Path $Given) { return $Given }
        throw "no Unity at $Given"
    }
    $version = [regex]::Match([System.IO.File]::ReadAllText((Join-Path $Project 'ProjectSettings\ProjectVersion.txt')), 'm_EditorVersion: (\S+)').Groups[1].Value
    $exe = Join-Path $env:ProgramFiles "Unity\Hub\Editor\$version\Editor\Unity.exe"
    if (Test-Path $exe) { return $exe }
    throw "Unity $version was not found at $exe; give -Unity <...\Unity.exe> or set UNITY_EXE"
}

function Find-ModFolder([string]$Project, [string]$ModName) {
    $folder = Join-Path $Project "Assets\$ModName"
    if (-not (Test-Path $folder)) { throw "no mod folder $folder; -ModName is the mod's folder under Assets" }
    return $folder
}

function Assert-UnityClosed {
    if (Get-Process | Where-Object { $_.ProcessName -eq 'Unity' }) { throw 'Unity is running; close it first (batch mode cannot open a project that is already open).' }
}

# Copies the editor scripts into Assets\HoldfastTools\Editor (outside the mod's folder, so they are never built into the
# .umod), runs Method in batch mode and prints the lines of its log that carry [Tag]. Unity must be closed.
function Invoke-UnityMethod([string]$Project, [string]$Unity, [string[]]$Scripts, [string]$Method, [string]$Tag, [string]$Log, [string[]]$Arguments = @()) {
    Assert-UnityClosed
    $editor = Join-Path $Project 'Assets\HoldfastTools\Editor'
    New-Item -ItemType Directory -Force $editor | Out-Null
    foreach ($s in $Scripts) { Copy-Item (Join-Path $PSScriptRoot $s) $editor -Force }
    $all = @('-batchmode', '-projectPath', "`"$Project`"", '-executeMethod', $Method, '-quit', '-logFile', "`"$Log`"") +
        @($Arguments | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } })
    # -PassThru and WaitForExit, not -Wait: -Wait also waits for the C# compiler server Unity leaves running (about 10 minutes)
    $p = Start-Process -FilePath $Unity -ArgumentList $all -PassThru
    $null = $p.Handle
    $p.WaitForExit()
    Select-String -Path $Log -Pattern "\[$Tag\]|error CS|Exception|Exiting batchmode|Aborting batchmode" | ForEach-Object { Write-Host $_.Line.Trim() }
    if ($p.ExitCode -ne 0) { throw "Unity exited with $($p.ExitCode); see $Log" }
}
