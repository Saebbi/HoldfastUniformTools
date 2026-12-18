# SPDX-License-Identifier: GPL-3.0-or-later
<#
Makes a Steam Workshop preview (a square PNG on white, the logo centred) and installs it where the SDK's uploader looks for it:
<SDK upload folder>\<ModName>\<ModName>.png. With -Keep it saves a copy there too.
    powershell -NoProfile -ExecutionPolicy Bypass -File make-preview.ps1 -Logo <image> -ModName MyMod [-Size 512] [-Keep preview.png]
#>
param(
    [Parameter(Mandatory = $true)][string]$Logo,
    [Parameter(Mandatory = $true)][string]$ModName,
    [int]$Size = 512,
    [string]$Keep
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$src = [System.Drawing.Image]::FromFile((Resolve-Path $Logo).Path)
$canvas = New-Object System.Drawing.Bitmap $Size, $Size
$g = [System.Drawing.Graphics]::FromImage($canvas)
$g.Clear([System.Drawing.Color]::White)
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
$margin = [int]($Size * 0.06)
$scale = [Math]::Min(($Size - 2 * $margin) / $src.Width, ($Size - 2 * $margin) / $src.Height)
$w = [int]($src.Width * $scale); $h = [int]($src.Height * $scale)
$g.DrawImage($src, [int](($Size - $w) / 2), [int](($Size - $h) / 2), $w, $h)
$g.Dispose(); $src.Dispose()

$upload = Join-Path $env:USERPROFILE "AppData\LocalLow\Anvil Game Studio\Holdfast NaW - SDK\$ModName"
New-Item -ItemType Directory -Force -Path $upload | Out-Null
$preview = Join-Path $upload "$ModName.png"
$canvas.Save($preview, [System.Drawing.Imaging.ImageFormat]::Png)
$canvas.Dispose()

$bytes = (Get-Item $preview).Length
Write-Host ("preview {0}x{0}, {1:N0} bytes{2}" -f $Size, $bytes, $(if ($bytes -ge 1MB) { '  (TOO BIG: Steam limit is 1 MB)' } else { '' }))
Write-Host "installed: $preview"
if ($Keep) {
    $dir = Split-Path -Parent $Keep
    if ($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    Copy-Item $preview $Keep -Force
    Write-Host "kept:      $Keep"
}
