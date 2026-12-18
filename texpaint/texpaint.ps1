# SPDX-License-Identifier: GPL-3.0-or-later
<#
Repaints a texture from a JSON recipe. Windows PowerShell 5.1, no installs needed.
    powershell -NoProfile -ExecutionPolicy Bypass -File texpaint\texpaint.ps1 examples\recipe.json

Recipe: { "source": "...png", "output": "...png", "ops": [ { "op": "...", "note": "...", "group": "...", ... } ] }
Source and output can be .png or .tga (uncompressed, like the SDK's specular maps); .tga keeps the alpha channel as data.
Relative paths resolve against the folder of the recipe that holds them. Rects are [x, y, w, h] in texture pixels.
"group" is an optional tag on any op, so that a recipe including this one can skip it (see include).
"island": { "uvmap", "seed": [x,y], "dilate": 2 } on recolor, hueshift or tint limits it to one UV island (within its rects);
"exclude_islands": { "uvmap", "seeds": [[x,y],...], "dilate": 2 } keeps it off those islands instead;
"islands": { "uvmap", "seeds": [[x,y],...] } limits it to those islands and their share of the gutter and border lines (each
such pixel goes to the island nearest in a straight line, a tie to the other one), so it never reaches another island's padding;
"shape_mask": "file.json" limits it to a shape (see shape), e.g. recolouring the cloth inside a chevron keeps its folds.
"exclude_shape": "file.json" keeps it out of a shape instead (with any of the above), e.g. a coat recolour that leaves the lapels.
"spare": a trim selection as mask_recolor's (rects, exclude?, select, close, near, source?), inline or the path of a JSON file
holding it, is kept out too: a recolour of the cloth under lace keeps the lace's stripes, even one as red as the cloth.
These go with recolor, hueshift, tint, gradient_map, mask_recolor and paste.
Ops:
  stats     rects
  recolor   rects, exclude?, hue [lo,hi], sat_min, val [lo,hi], color "#RRGGBB", contrast (default 1), neutral (false: grey/dark pixels match any hue)
  alpha_rects  rects, exclude?
  mask_recolor rects, exclude?, island/exclude_islands/shape_mask?, select [ { hue [lo,hi]? (any), sat_min (0), sat_max (1), val [lo,hi] }, ... ],
               close (2), near (0), source? (the image the selections read; default the texture itself), color, contrast (1), alpha (-1)
               or mask "file.json" holding the first line's fields and source, shared by a diffuse and its specular recipe
               recolours trim with its stripes as one piece (worsted lace -> silver lace): the pixels any selection matches, plus
               the gaps up to about 2 x close px wide between them (a stripe the selections can't tell from the cloth), take the
               colour, keeping their brightness relative to the mask's mean. near > 0: only within that many px of what the
               first selection matches (the trim's body), so the same colour elsewhere (a facing as blue as a stripe) stays out
  hueshift  rects, exclude?, hue [lo,hi], sat_min, val [lo,hi], to_hue, sat_mul (1), val_mul (1)
  tint      rects, exclude?, color, strength (1), sat_max (0.25)
  alpha_island  uvmap, seed [x,y], clip [x,y,w,h], dilate (2)
  tint_island   uvmap, seed [x,y], dilate (2), color, strength (1), contrast (1)
  pad_island    uvmap, seed [x,y] (or seeds [[x,y],...]), width (4)   bleeds each island's edge colours over its border and the gutter (after a
                recolour, so filtering and mipmaps don't pick up the old colour). Gutter pixels go to whichever island is
                nearer, so other islands and their share of a narrow gutter are never painted
  normal_detail normalmap, uvmap, seed [x,y], dilate (2), amount (0.5), gain (2)
  copy      src [x,y,w,h], dst [x,y]
  circle    center [x,y], radius, color, noise (0), alpha (-1)
  text      text, font, size, bold, color, center [x,y], angle (0), alpha (-1)
            alpha 0-255 also paints the alpha channel, for maps whose alpha is data (a specular map's smoothness);
            -1 leaves alpha alone, as a diffuse needs
  include   recipe, skip_groups ([]), replace ({ "old": "new", ... })   runs another recipe's ops here (not its source or output), minus ops
            tagged with a skipped group. replace: text changed in that recipe first (a colour, a file's name), but not in recipes it
            includes in turn; each must occur in it (an officer's gold for another's silver)
  gradient_map  rects, exclude?, island/exclude_islands/shape_mask?, stops [[brightness 0-1, "#RRGGBB"], ...], strength (1),
                lum [lo, hi] (only pixels in that brightness range)
                maps each pixel's brightness onto a colour ramp (grey cords -> crimson and gold; a dark finial -> gilt)
  inpaint   mask { normalmap, rects, threshold (0.1), dilate (2), exclude? } or mask { rects, exclude?, alpha_below? }
            or mask { shape, threshold (128), rects?, exclude?, within? } (within: a shape or coverage the fill draws from alone,
            the mask kept inside it: the lace under a painted-on sash, filled from the cloth under the rest of the sash)
            or mask { rects, exclude?, select, close (2), near (0), source?, island/exclude_islands/islands/shape_mask?, dilate (0) },
            dilate? (overrides the mask's), donor [x,y,w,h]?, grain ("noise" | "copy"), alpha (false), iterations (400)
            fills the mask from the pixels around it, e.g. to take an embossed device off a plate. With a normalmap the mask is
            the relief inside the rects, grown by dilate, minus exclude. With select it is what a trim selection picks out
            (mask_recolor's fields; source may be another map, so the diffuse's marks can be taken off a specular map too),
            grown by dilate but kept inside its area (the rects minus exclude, within its island limit), and filled from that
            area alone, so a neighbouring island's padding never bleeds into the fill: marks told apart from a plain surface
            by their colour, such as the dirt on the SDK's crossbelts. donor: a plain patch of the same surface; by default
            the fill gets noise with the spread of its grain, "copy" lays the donor's own grain over the fill instead.
            alpha: fill alpha too. mask may also be the path of a JSON file holding that object (its own paths resolve
            against its folder), so recipes can share it
  smooth_along  rects, exclude?, island/islands/...?, axis ("y": down the columns, or "x"), radius (40), trim (0.25),
                fade (0), alpha (false)
                smooths a strip along its length: each pixel becomes the trimmed mean (the middle of the sorted window, trim
                dropped at each end) of the pixels within radius of it in its column (row), inside the rects and island limit
                only, so relief across the strip (a strap's rounded edges) stays while bumps, scratches and dents along it go,
                as on the crossbelts' normal and AO maps. fade: the change fades in over that many px from each end of a run
  emboss        shape, blur (1.2), strength (3)     raises a shape in a normal map (strength = height in pixels)
  emboss_shade  shape, blur, strength, amount (0.6), gain (2.5), alpha (false)
                darkens a colour map where that emboss slopes, like normal_detail does for existing relief
  shape     shape, color, opacity (1), alpha (-1), grow (0)   paints the shape flat; grow widens every stroke (for an outline pass)
            "shape" is a JSON file: { "at": [x,y], "scale": 1, "rotate": 0, "shapes": [ ... ] } in its own coordinates, placed at "at"
            (an op may override at/scale/rotate). Each shape is one of circle [cx,cy,r], ellipse [cx,cy,rx,ry], poly [[x,y],...],
            closed_curve [[x,y],...], line [[x,y],...], curve [[x,y],...], arc [cx,cy,r,start,sweep]; with "fill": true and/or
            "w": stroke width, "cap" (round | flat | square), "join" (round | miter | bevel), "tension" for curves,
            "erase": true to cut it out of what came before. Any op that takes a shape (shape_mask and inpaint's mask too)
            also takes a .png of the texture's size: white-on-black coverage already drawn (mesh/coat_design.py)
            emboss and emboss_shade take, in place of "shape", a text op's fields (text, font, size, bold, center, angle): the
            numerals struck into a button (strength below 0)
  overlay   image, opacity (1), shading (0)   lays an RGBA image of the same size over the texture (e.g. mesh/sash_overlay.py's
            sash); shading 0-1 carries the texture's own light and dark (baked folds) into it
  paste     image, at [x,y], alpha (false), island/exclude_islands/shape_mask?   puts a smaller image made elsewhere into the
            texture with its top-left corner at `at` (a cap badge's maps): RGB replaced, alpha too when
            alpha is true (a diffuse's cut-outs, a specular map's smoothness). With a mask, only there, and every masked
            pixel must lie inside the image
#>
param([Parameter(Mandatory = $true)][string]$Recipe)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Add-Type -Path (Join-Path $here 'TexPaint.cs') -ReferencedAssemblies System.Drawing

function Resolve-RecipePath([string]$dir, [string]$p) { if ([System.IO.Path]::IsPathRooted($p)) { $p } else { [System.IO.Path]::GetFullPath((Join-Path $dir $p)) } }
function Get-Rects($list) {
    $l = New-Object 'System.Collections.Generic.List[int[]]'
    if ($null -ne $list) { foreach ($x in @($list)) { $l.Add([int[]]@($x[0], $x[1], $x[2], $x[3])) } }
    return , $l
}
function Get-Color([string]$hex) { [System.Drawing.ColorTranslator]::FromHtml($hex) }
function Get-Num($v, [double]$default) { if ($null -eq $v) { $default } else { [double]$v } }

function ConvertTo-Points($list) { [System.Drawing.PointF[]]@($list | ForEach-Object { New-Object System.Drawing.PointF ([single]$_[0]), ([single]$_[1]) }) }

function Add-Shape($g, $s, [double]$grow = 0) {
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $closed = $true
    if ($s.circle) { $c = $s.circle; $path.AddEllipse([single]($c[0] - $c[2]), [single]($c[1] - $c[2]), [single](2 * $c[2]), [single](2 * $c[2])) }
    elseif ($s.ellipse) { $e = $s.ellipse; $path.AddEllipse([single]($e[0] - $e[2]), [single]($e[1] - $e[3]), [single](2 * $e[2]), [single](2 * $e[3])) }
    elseif ($s.poly) { $path.AddPolygon((ConvertTo-Points $s.poly)) }
    elseif ($s.closed_curve) { $path.AddClosedCurve((ConvertTo-Points $s.closed_curve), [single](Get-Num $s.tension 0.5)) }
    elseif ($s.line) { $path.AddLines((ConvertTo-Points $s.line)); $closed = $false }
    elseif ($s.curve) { $path.AddCurve((ConvertTo-Points $s.curve), [single](Get-Num $s.tension 0.5)); $closed = $false }
    elseif ($s.arc) { $a = $s.arc; $path.AddArc([single]($a[0] - $a[2]), [single]($a[1] - $a[2]), [single](2 * $a[2]), [single](2 * $a[2]), [single]$a[3], [single]$a[4]); $closed = $false }
    else { throw "unknown shape $($s | ConvertTo-Json -Compress)" }
    $color = if ($s.erase) { [System.Drawing.Color]::Black } else { [System.Drawing.Color]::White }
    if ($closed -and $s.fill) { $b = New-Object System.Drawing.SolidBrush $color; $g.FillPath($b, $path); $b.Dispose() }
    $w = Get-Num $s.w 0
    if ($w -gt 0) {
        $pen = New-Object System.Drawing.Pen $color, ([single]($w + $grow))
        $cap = [Enum]::Parse([System.Drawing.Drawing2D.LineCap], $(if ($s.cap) { $s.cap } else { 'Round' }), $true)
        $pen.StartCap = $cap; $pen.EndCap = $cap
        $pen.LineJoin = [Enum]::Parse([System.Drawing.Drawing2D.LineJoin], $(if ($s.join) { $s.join } else { 'Round' }), $true)
        $g.DrawPath($pen, $path); $pen.Dispose()
    }
    $path.Dispose()
}

# An op's optional "island": { uvmap, seed [x,y], dilate (2) } limits recolor/hueshift/tint to that UV island;
# "exclude_islands": { uvmap, seeds [[x,y],...], dilate (2) } keeps them off those islands; "islands": { uvmap,
# seeds [[x,y],...] } limits them to those islands and their share of the gutter. None of these: $null.
# "spare": a trim selection like mask_recolor's (inline, or the path of a JSON file holding it) is then taken out of that,
# so a recolour of the cloth under lace keeps the lace's stripes, even one as red as the cloth.
function Get-IslandOnly($op, [string]$dir) {
    $only = $null
    if ($op.island) {
        $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.island.uvmap))
        $n = 0
        $only = [TexOps]::IslandMask($uv, $op.island.seed[0], $op.island.seed[1], $null, [int](Get-Num $op.island.dilate 2), [ref]$n)
    }
    elseif ($op.exclude_islands) {
        $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.exclude_islands.uvmap))
        $seeds = [int[]]@($op.exclude_islands.seeds | ForEach-Object { $_[0]; $_[1] })
        $only = [TexOps]::IslandsMask($uv, $seeds, [int](Get-Num $op.exclude_islands.dilate 2), $true)
    }
    elseif ($op.islands) {
        $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.islands.uvmap))
        $seeds = [int[]]@($op.islands.seeds | ForEach-Object { $_[0]; $_[1] })
        $only = [TexOps]::IslandsWithGutter($uv, $seeds)
    }
    elseif ($op.shape_mask) {
        $only = [TexOps]::CoverageMask((Get-ShapeCoverage $op $dir $op.shape_mask), 128)
    }
    if ($op.exclude_shape) {
        $only = [TexOps]::AndNot($only, [TexOps]::CoverageMask((Get-ShapeCoverage $op $dir $op.exclude_shape), 128))
    }
    if ($op.spare) {
        $t = Get-TrimSpec $op.spare $dir
        $only = [TexOps]::AndNot($only, [TexOps]::TrimMask($t.Source, $t.Rects, $t.Exclude, $null, $t.Select, $t.Close, $t.Near))
    }
    return , $only
}

# A trim selection (mask_recolor's fields: rects, exclude?, select, close, near, source?), given inline or as the path of
# a JSON file holding it; also returns that file's island/shape fields and folder, for mask_recolor.
function Get-TrimSpec($spec, [string]$dir) {
    $m = $spec; $mdir = $dir
    if ($spec -is [string]) { $mf = Resolve-RecipePath $dir $spec; $m = Get-Content $mf -Raw | ConvertFrom-Json; $mdir = Split-Path -Parent $mf }
    $sel = New-Object 'System.Collections.Generic.List[double[]]'
    foreach ($q in @($m.select)) {
        $sel.Add([double[]]@($(if ($q.hue) { $q.hue[0] } else { -1 }), $(if ($q.hue) { $q.hue[1] } else { -1 }),
                (Get-Num $q.sat_min 0), (Get-Num $q.sat_max 1), $q.val[0], $q.val[1]))
    }
    $src = if ($m.source) { [TexImage]::Load((Resolve-RecipePath $mdir $m.source)) } else { $img }
    if ($src.W -ne $img.W -or $src.H -ne $img.H) { throw "trim source is $($src.W)x$($src.H), the texture $($img.W)x$($img.H)" }
    return @{ Spec = $m; Dir = $mdir; Source = $src; Rects = (Get-Rects $m.rects); Exclude = (Get-Rects $m.exclude); Select = $sel.ToArray();
        Close = [int](Get-Num $m.close 2); Near = [int](Get-Num $m.near 0) }
}

# Renders an op's shape file white on black (anti-aliased) at the texture's size: the coverage the shape ops work from.
# A .png in place of the shape file is that coverage already (its red channel; e.g. mesh/coat_design.py's masks).
function Get-ShapeCoverage($op, [string]$dir, [string]$shapeFile) {
    if (-not $shapeFile) { $shapeFile = $op.shape }
    if (-not $shapeFile -and $op.text) {
        $cov = New-Object TexImage
        $cov.W = $img.W; $cov.H = $img.H; $cov.P = New-Object byte[] ($img.W * $img.H * 4)
        for ($i = 3; $i -lt $cov.P.Length; $i += 4) { $cov.P[$i] = 255 }
        [TexOps]::Text($cov, $op.text, $op.font, $op.size, [bool]$op.bold, [System.Drawing.Color]::White, $op.center[0], $op.center[1], (Get-Num $op.angle 0), -1)
        return $cov
    }
    if ($shapeFile -match '\.png$') {
        $cov = [TexImage]::Load((Resolve-RecipePath $dir $shapeFile))
        if ($cov.W -ne $img.W -or $cov.H -ne $img.H) { throw "coverage $shapeFile is $($cov.W)x$($cov.H), the texture $($img.W)x$($img.H)" }
        return $cov
    }
    $doc = Get-Content (Resolve-RecipePath $dir $shapeFile) -Raw | ConvertFrom-Json
    $at = if ($op.at) { $op.at } else { $doc.at }
    $scale = Get-Num $(if ($null -ne $op.scale) { $op.scale } else { $doc.scale }) 1
    $rotate = Get-Num $(if ($null -ne $op.rotate) { $op.rotate } else { $doc.rotate }) 0
    $bmp = New-Object System.Drawing.Bitmap $img.W, $img.H, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    try {
        $g.Clear([System.Drawing.Color]::Black)
        $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $g.TranslateTransform([single]$at[0], [single]$at[1])
        $g.RotateTransform([single]$rotate)
        $g.ScaleTransform([single]$scale, [single]$scale)
        foreach ($s in $doc.shapes) { Add-Shape $g $s (Get-Num $op.grow 0) }
        $g.Flush()
    } finally { $g.Dispose() }
    $cov = New-Object TexImage
    $cov.W = $img.W; $cov.H = $img.H; $cov.P = New-Object byte[] ($img.W * $img.H * 4)
    $cov.CopyFrom($bmp); $bmp.Dispose()
    return $cov
}

function Invoke-Ops($ops, [string]$dir, [string[]]$skipGroups, [int]$depth) {
    $indent = '  ' * $depth
    foreach ($op in $ops) {
        $label = '{0}{1,-12} {2}' -f $indent, $op.op, $op.note
        if ($op.group -and $skipGroups -contains $op.group) { Write-Host "$label -> skipped (group $($op.group))"; continue }
        switch ($op.op) {
            'stats' { foreach ($rc in @($op.rects)) { Write-Host ([TexOps]::Stats($img, [int[]]@($rc[0], $rc[1], $rc[2], $rc[3]))) } }
            'recolor' {
                $res = [TexOps]::Recolor($img, (Get-Rects $op.rects), (Get-Rects $op.exclude), $op.hue[0], $op.hue[1], (Get-Num $op.sat_min 0.2), $op.val[0], $op.val[1], (Get-Color $op.color), (Get-Num $op.contrast 1), [bool]$op.neutral, (Get-IslandOnly $op $dir))
                Write-Host "$label -> $res"
            }
            'mask_recolor' {
                # the selection may live in a shared file (op.mask), so a diffuse and its specular map paint the same trim
                $t = Get-TrimSpec $(if ($op.mask) { $op.mask } else { $op }) $dir
                $res = [TexOps]::MaskRecolor($img, $t.Source, $t.Rects, $t.Exclude, (Get-IslandOnly $t.Spec $t.Dir), $t.Select,
                    $t.Close, $t.Near, (Get-Color $op.color), (Get-Num $op.contrast 1), [int](Get-Num $op.alpha (-1)))
                Write-Host "$label -> $res"
            }
            'alpha_rects' {
                $res = [TexOps]::AlphaRects($img, (Get-Rects $op.rects), (Get-Rects $op.exclude))
                Write-Host "$label -> $res"
            }
            'hueshift' {
                $res = [TexOps]::HueShift($img, (Get-Rects $op.rects), (Get-Rects $op.exclude), $op.hue[0], $op.hue[1], (Get-Num $op.sat_min 0.2), $op.val[0], $op.val[1], $op.to_hue, (Get-Num $op.sat_mul 1), (Get-Num $op.val_mul 1), (Get-IslandOnly $op $dir))
                Write-Host "$label -> $res"
            }
            'tint' {
                $res = [TexOps]::Tint($img, (Get-Rects $op.rects), (Get-Rects $op.exclude), (Get-Color $op.color), (Get-Num $op.strength 1), (Get-Num $op.sat_max 0.25), (Get-IslandOnly $op $dir))
                Write-Host "$label -> $res"
            }
            'alpha_island' {
                $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.uvmap))
                $clip = if ($op.clip) { [int[]]@($op.clip[0], $op.clip[1], $op.clip[2], $op.clip[3]) } else { $null }
                $res = [TexOps]::AlphaIsland($img, $uv, $op.seed[0], $op.seed[1], $clip, [int](Get-Num $op.dilate 2))
                Write-Host "$label -> $res"
            }
            'tint_island' {
                $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.uvmap))
                $res = [TexOps]::TintIsland($img, $uv, $op.seed[0], $op.seed[1], [int](Get-Num $op.dilate 2), (Get-Color $op.color), (Get-Num $op.strength 1), (Get-Num $op.contrast 1))
                Write-Host "$label -> $res"
            }
            'pad_island' {
                $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.uvmap))
                if ($op.seeds) { $seeds = @($op.seeds) } else { $seeds = @(, $op.seed) }
                foreach ($s in $seeds) {
                    $res = [TexOps]::PadIsland($img, $uv, $s[0], $s[1], [int](Get-Num $op.width 4))
                    Write-Host "$label [$($s -join ',')] -> $res"
                }
            }
            'normal_detail' {
                $uv = [TexImage]::Load((Resolve-RecipePath $dir $op.uvmap))
                $nm = [TexImage]::Load((Resolve-RecipePath $dir $op.normalmap))
                $res = [TexOps]::NormalDetail($img, $nm, $uv, $op.seed[0], $op.seed[1], [int](Get-Num $op.dilate 2), (Get-Num $op.amount 0.5), (Get-Num $op.gain 2))
                Write-Host "$label -> $res"
            }
            'copy' { [TexOps]::CopyRect($img, [int[]]@($op.src[0], $op.src[1], $op.src[2], $op.src[3]), $op.dst[0], $op.dst[1]); Write-Host $label }
            'circle' { [TexOps]::FillCircle($img, $op.center[0], $op.center[1], $op.radius, (Get-Color $op.color), [int](Get-Num $op.noise 0), 38, [int](Get-Num $op.alpha (-1))); Write-Host $label }
            'text' { [TexOps]::Text($img, $op.text, $op.font, $op.size, [bool]$op.bold, (Get-Color $op.color), $op.center[0], $op.center[1], (Get-Num $op.angle 0), [int](Get-Num $op.alpha (-1))); Write-Host $label }
            'inpaint' {
                # a mask given as a file: its own paths resolve against its folder, so recipes elsewhere can share it
                $m = $op.mask; $mdir = $dir
                if ($m -is [string]) { $mf = Resolve-RecipePath $dir $m; $m = Get-Content $mf -Raw | ConvertFrom-Json; $mdir = Split-Path -Parent $mf }
                $area = $null
                if ($m.shape) {
                    # a shape (or coverage .png) at threshold (128), cut to rects (minus exclude) if given; within: a coverage
                    # the fill draws from alone, as if the rest weren't there (and the mask is kept inside it), e.g. the
                    # lace under a painted-on sash, filled from the cloth under the rest of the sash
                    $thr = [int](Get-Num $m.threshold 128)
                    $mask = [TexOps]::CoverageMask((Get-ShapeCoverage $op $mdir $m.shape), $thr)
                    if ($m.rects) { $mask = [TexOps]::And($mask, [TexOps]::RectMask($img, (Get-Rects $m.rects), (Get-Rects $m.exclude))) }
                    if ($m.within) { $area = [TexOps]::CoverageMask((Get-ShapeCoverage $op $mdir $m.within), $thr); $mask = [TexOps]::And($mask, $area) }
                } elseif ($m.normalmap) {
                    $nm = [TexImage]::Load((Resolve-RecipePath $mdir $m.normalmap))
                    $dil = if ($null -ne $op.dilate) { $op.dilate } else { $m.dilate }
                    $mask = [TexOps]::ReliefMask($nm, (Get-Rects $m.rects), (Get-Num $m.threshold 0.1), [int](Get-Num $dil 2), (Get-Rects $m.exclude))
                } elseif ($m.select) {
                    # marks picked out by colour (a trim selection, whose source may be another map), grown over their soft
                    # edges but kept inside its area (rects minus exclude, and its island/exclude_islands/islands/shape_mask),
                    # and filled only from that area, so the fill never reaches a neighbouring island nor takes its colour
                    $t = Get-TrimSpec $op.mask $dir
                    $only = Get-IslandOnly $t.Spec $t.Dir
                    $trim = [TexOps]::TrimMask($t.Source, $t.Rects, $t.Exclude, $only, $t.Select, $t.Close, $t.Near)
                    $dil = if ($null -ne $op.dilate) { $op.dilate } else { $m.dilate }
                    $area = [TexOps]::And([TexOps]::RectMask($img, $t.Rects, $t.Exclude), $only)
                    $mask = [TexOps]::And([TexOps]::Grow($trim, $img.W, $img.H, [int](Get-Num $dil 0)), $area)
                } else { $mask = [TexOps]::RectMask($img, (Get-Rects $m.rects), (Get-Rects $m.exclude), [int](Get-Num $m.alpha_below 256)) }
                $donor = if ($op.donor) { [int[]]@($op.donor[0], $op.donor[1], $op.donor[2], $op.donor[3]) } else { $null }
                $res = [TexOps]::Inpaint($img, $mask, $donor, [bool]$op.alpha, [int](Get-Num $op.iterations 400), ($op.grain -eq 'copy'), $area)
                Write-Host "$label -> $res"
            }
            'smooth_along' {
                $area = [TexOps]::And([TexOps]::RectMask($img, (Get-Rects $op.rects), (Get-Rects $op.exclude)), (Get-IslandOnly $op $dir))
                $res = [TexOps]::SmoothAlong($img, $area, ($op.axis -ne 'x'), [int](Get-Num $op.radius 40), (Get-Num $op.trim 0.25), [int](Get-Num $op.fade 0), [bool]$op.alpha)
                Write-Host "$label -> $res"
            }
            'emboss' {
                $res = [TexOps]::Emboss($img, (Get-ShapeCoverage $op $dir), (Get-Num $op.blur 1.2), (Get-Num $op.strength 3))
                Write-Host "$label -> $res"
            }
            'emboss_shade' {
                $res = [TexOps]::EmbossShade($img, (Get-ShapeCoverage $op $dir), (Get-Num $op.blur 1.2), (Get-Num $op.strength 3), (Get-Num $op.amount 0.6), (Get-Num $op.gain 2.5), [bool]$op.alpha)
                Write-Host "$label -> $res"
            }
            'gradient_map' {
                $stops = @($op.stops)
                $res = [TexOps]::GradientMap($img, (Get-Rects $op.rects), (Get-Rects $op.exclude), (Get-IslandOnly $op $dir),
                    [double[]]@($stops | ForEach-Object { [double]$_[0] }), [System.Drawing.Color[]]@($stops | ForEach-Object { Get-Color $_[1] }), (Get-Num $op.strength 1),
                    $(if ($op.lum) { [double]$op.lum[0] } else { 0.0 }), $(if ($op.lum) { [double]$op.lum[1] } else { 1.0 }))
                Write-Host "$label -> $res"
            }
            'overlay' {
                $res = [TexOps]::Overlay($img, [TexImage]::Load((Resolve-RecipePath $dir $op.image)), (Get-Num $op.opacity 1), (Get-Num $op.shading 0))
                Write-Host "$label -> $res"
            }
            'paste' {
                $res = [TexOps]::Paste($img, [TexImage]::Load((Resolve-RecipePath $dir $op.image)), [int]$op.at[0], [int]$op.at[1], (Get-IslandOnly $op $dir), [bool]$op.alpha)
                Write-Host "$label -> $res"
            }
            'shape' {
                $res = [TexOps]::PaintCoverage($img, (Get-ShapeCoverage $op $dir), (Get-Color $op.color), (Get-Num $op.opacity 1), [int](Get-Num $op.alpha (-1)))
                Write-Host "$label -> $res"
            }
            'include' {
                if ($depth -ge 4) { throw "include nested too deep at '$($op.recipe)'" }
                $incPath = Resolve-RecipePath $dir $op.recipe
                $incText = Get-Content $incPath -Raw
                if ($op.replace) {
                    foreach ($pair in $op.replace.PSObject.Properties) {
                        if (-not $incText.Contains($pair.Name)) { throw "include '$($op.recipe)': nothing to replace for '$($pair.Name)'" }
                        $incText = $incText.Replace($pair.Name, [string]$pair.Value)
                    }
                }
                $inc = $incText | ConvertFrom-Json
                $skip = @($skipGroups) + @($op.skip_groups) | Where-Object { $_ }
                Write-Host "$label <- $incPath$(if ($skip) { ' (skipping groups: ' + ($skip -join ', ') + ')' })"
                Invoke-Ops $inc.ops (Split-Path -Parent $incPath) $skip ($depth + 1)
            }
            default { throw "unknown op '$($op.op)'" }
        }
    }
}

$recipePath = (Resolve-Path $Recipe).Path
$recipeDir = Split-Path -Parent $recipePath
$r = Get-Content $recipePath -Raw | ConvertFrom-Json

$img = [TexImage]::Load((Resolve-RecipePath $recipeDir $r.source))
Invoke-Ops $r.ops $recipeDir @() 0
if ($r.output) {
    $out = Resolve-RecipePath $recipeDir $r.output
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $out) | Out-Null
    $img.Save($out)
    Write-Host "wrote $out"
}
