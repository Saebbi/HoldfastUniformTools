# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw coat details in centimetres on the body and write them as coverage masks in texture pixels for texpaint (any
shape op takes a .png in place of a shape file): lapels buttoned back from the collar to the waist (front.lapels) or a
coat buttoned across with only the tops turned back (front.revers), the loops on them, the line where they meet, and the
false pocket flaps on the back skirts with their pairs of laced buttons; it also writes where the new buttons go (texture
pixels), for an editor script of yours that moves the model's 3D buttons there. Each section of the config is optional, and
only what it holds is drawn. Needs numpy.
  python -I mesh/coat_design.py examples/lapels.json

Works from mesh/uv_raster.py's raster (uniform_lod0.npz: each texel's 3D point, cm, +x the figure's
right, -y forward, z up), the way mesh/sash_overlay.py does: a texel is inside a shape when its 3D point is, so
shapes follow the cloth and cross seams between texture pieces by themselves. Only the coat's own texels count (the
coat rect minus the kit inside it), and of those only the layer nearest the viewer (the front of the chest,
or the back of the skirts), so the lining and the kit behind stay out.

Design coordinates: front "a" is cm towards the figure's right from the front centre line (front.axis_x); back "b" is
cm towards the figure's right from the back centre line (the mean x of the texel column back.axis_u). Each side is
drawn on the figure's right and mirrored.
Outputs (next to the config): mask-revers.png (front.revers), mask-lapels.png (front.lapels; or each one's "out"), mask-loops.png
(front.revers_loops and back.flaps' loops), mask-flaps.png and mask-flap-edges.png (back.flaps), all white on black and
anti-aliased; and coat-buttons.json ({ "drop": which old buttons to remove, "buttons": [ { "side", "u", "v", "cm" } ] })
when the config has buttons or drop_buttons.
front.lapels: { "centre": a of the line the lapels lie symmetric about, "edge": [[half-width, z], ...] of the outer
edges from the top down (linear between), "inner": half-width of their inner edges (none: one piece across the front),
"bottom": z of their foot, "corner": radius of its corners, "above_neck", "out" (mask-lapels.png), "relief" (its relief
mask's name in place of front.seam_relief's "lapels", or false for none) }, or a list of them.
front.revers_loops: [ { "z", "button": a of the button (the loop's square end), "tip": a of its point }, ... ], each
drawn on both sides, mirrored about front.loops_centre (a, default 0), with a button at its square end.
front.meet: { "a", "bottom", "width", "out" (mask-meet.png) }: the line down the middle where lapels buttoned back meet.
front.seam_relief: { "px", "a": [lo, hi], "lapels", "loops" }: also writes the lapels' and the loops' masks carried on px
texels across the seam between the two front pieces (where a lies in [lo, hi]), under those names, for the relief and
the edge shading (emboss, emboss_shade), so a lapel crossing the seam gets no false edge there (seam_extend).
front.square_loops (loops set in pairs, say): square-ended loops of striped lace, painted as an RGBA overlay
(texpaint's overlay op) as mesh/chevron_overlay.py paints a drummer's chevrons, with their coverage as a mask:
{ "rows": [z, ...] (one loop each side and one button per row), "right" / "left": { "start": a of the loop's inner end
(cut square: under the button, or at the closure), "tips": [[z, a], ...] its outer end by height (linear between),
"rect": [x, y, w, h] the texels of that front piece (so a loop never spills onto the other) }, "button_a": a of the
buttons, "lace": { "width": cm, "color", "noise" }, "stripes": [ { "color", "from", "to" } ] (cm from the lace's middle
line, both sides; the outer end is mitred, so a stripe at the edge runs round it), "shadow": { "width", "alpha" },
"out" (overlay-loops.png), "mask" (mask-loops.png) }.
"""
import json, os, struct, sys, zlib
import numpy as np

cfg_path = sys.argv[1]
base = os.path.dirname(os.path.abspath(cfg_path))
cfg = json.load(open(cfg_path))
res = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
r = np.load(res(cfg['raster']))
RX, RY, RZ = r['x'].astype(np.float64), r['y'].astype(np.float64), r['z'].astype(np.float64)
S = RX.shape[0]


def write_png_grey(path, g):
    h, w = g.shape
    raw = b''.join(b'\x00' + g[y].tobytes() for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def write_png_rgba(path, rgba):
    h, w, _ = rgba.shape
    raw = b''.join(b'\x00' + rgba[y].tobytes() for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def rgb(hexstr):
    return np.array([int(hexstr[i:i + 2], 16) for i in (1, 3, 5)], np.float64) / 255.0


# --- the coat's texels and their size --------------------------------------------------------------------------
cov = ~np.isnan(RX)
coat = np.zeros_like(cov)
x0, y0, w, h = cfg['coat_rect']; coat[y0:y0 + h, x0:x0 + w] = True
for x0, y0, w, h in cfg.get('not_coat', []): coat[y0:y0 + h, x0:x0 + w] = False
coat &= cov
gx = [np.gradient(A, axis=1) for A in (RX, RY, RZ)]
gy = [np.gradient(A, axis=0) for A in (RX, RY, RZ)]
du = np.sqrt(sum(g ** 2 for g in gx)); dv = np.sqrt(sum(g ** 2 for g in gy))
tsize = np.sqrt(du * dv)                                # cm per texel
tsize = np.where(np.isfinite(tsize) & (tsize > 0.01) & (tsize < 0.5), tsize, 0.08)


def visible(side, region):
    """Texel indices (ty, tx) of the coat layer nearest the viewer within region (x lo, x hi, z lo, z hi), their design
    coordinates (x from the centre line, z) and how near the viewer each lies (cm)."""
    ty, tx = np.nonzero(coat)
    x, y, z = RX[ty, tx] - region['axis_x'], RY[ty, tx], RZ[ty, tx]
    xl, xh, zl, zh = region['box']
    k = (x >= xl) & (x <= xh) & (z >= zl) & (z <= zh)
    k &= (y <= region['y_limit']) if side == 'front' else (y >= region['y_limit'])
    ty, tx, x, y, z = ty[k], tx[k], x[k], y[k], z[k]
    cell = np.round(x / 0.25).astype(np.int64) * 100000 + np.round(z / 0.25).astype(np.int64)
    uniq, inv = np.unique(cell, return_inverse=True)
    depth = -y if side == 'front' else y
    best = np.full(len(uniq), -1e9); np.maximum.at(best, inv, depth)
    v = depth >= best[inv] - region.get('layer', 0.6)
    return ty[v], tx[v], np.stack([x[v], z[v]], 1), depth[v]


# --- signed distances (cm, negative inside) ----------------------------------------------------------------------
def sd_segments(Q, A, B):
    """Distance from points Q (n x 2) to the nearest of the segments A[i]-B[i]."""
    d = np.full(len(Q), np.inf)
    for a, b in zip(A, B):
        ab = b - a; L2 = max(float(ab @ ab), 1e-12)
        t = np.clip(((Q - a) @ ab) / L2, 0, 1)
        p = a + t[:, None] * ab
        d = np.minimum(d, np.sqrt(((Q - p) ** 2).sum(1)))
    return d


def sd_poly(Q, V):
    V = np.asarray(V, np.float64)
    A, B = V, np.roll(V, -1, 0)
    d = sd_segments(Q, A, B)
    inside = np.zeros(len(Q), bool)
    for a, b in zip(A, B):                                # crossing number
        c = ((a[1] > Q[:, 1]) != (b[1] > Q[:, 1]))
        xint = a[0] + (Q[:, 1] - a[1]) * (b[0] - a[0]) / np.where(b[1] != a[1], b[1] - a[1], 1e-12)
        inside ^= c & (Q[:, 0] < xint)
    return np.where(inside, -d, d)


def sd_line(Q, V, width):
    V = np.asarray(V, np.float64)
    return sd_segments(Q, V[:-1], V[1:]) - width / 2


def bezier(p0, p1, p2, n=48):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.asarray(p0, np.float64) + 2 * (1 - t) * t * np.asarray(p1, np.float64) + t ** 2 * np.asarray(p2, np.float64)


def loop_sd(Q, start, end, spec, scale=1.0):
    """A bastion loop of lace from start (its square end, under the button) to end (the point): the outline, minus the
    hole in the bastion and the buttonhole slit."""
    start, end = np.asarray(start, np.float64), np.asarray(end, np.float64)
    d = end - start; L = np.linalg.norm(d); d /= L; n = np.array([-d[1], d[0]])
    w, fw, fl = spec['width'] * scale / 2, spec['flare_width'] * scale / 2, spec['flare_length'] * scale
    back = spec['behind_button'] * scale
    P = lambda along, across: start + d * along + n * across
    outline = [P(-back, w), P(L - fl, w), P(L - fl * 0.55, fw), P(L, 0), P(L - fl * 0.55, -fw), P(L - fl, -w), P(-back, -w)]
    hl, hw = spec['hole'][0] * scale, spec['hole'][1] * scale / 2
    hc = L - fl * 0.5
    hole = [P(hc - hl / 2, 0), P(hc - hl * 0.1, hw), P(hc + hl / 2, 0), P(hc - hl * 0.1, -hw)]
    slit = [P(spec['slit_from'] * scale, 0), P(hc - hl / 2, 0)]
    return np.maximum.reduce([sd_poly(Q, outline), -sd_poly(Q, hole), -sd_line(Q, slit, spec['slit'] * scale)])


class Canvas:
    """Coverage over one visible region, from the union of signed distances."""

    def __init__(self, ty, tx, Q):
        self.ty, self.tx, self.Q = ty, tx, Q
        self.sd = np.full(len(Q), np.inf)
        self.ts = tsize[ty, tx]

    def add(self, sd): self.sd = np.minimum(self.sd, sd)

    def coverage(self):
        return np.clip(0.5 - self.sd / self.ts, 0, 1)


def shifted(A, dy, dx, fill=0):
    """A moved dy rows down and dx columns right, the vacated edge filled with fill (no wrapping round)."""
    B = np.full_like(A, fill)
    h, w = A.shape
    B[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = A[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return B


def seam_extend(img, n, a_range=None, gap=2.0):
    """img with what lies on the front carried on sideways, n texels, across the seams of the front's texture pieces:
    from each front texel whose neighbour that way is no part of the front and is either uncovered (the gutter, the
    texture's edge) or lies more than gap cm from it on the body (another piece), on through texels that are no part
    of the front. A relief or shading made from it then sees no edge where a shape crosses such a seam (the coat's
    closure, where the right front's piece stops beside the cuff's inner rim and the left front's starts at the
    texture's edge), only the shape's real edges; where the front runs on into the cloth beside it (the collar) nothing
    is carried. a_range: only from front texels whose a lies in it (the closure, not the collar's seam). Only for
    emboss and emboss_shade: their slope falls on the texels past the seam, which a recipe can cover again
    afterwards."""
    out = img.copy()
    for d in (1, -1):
        gone = lambda A, fill: shifted(A, 0, -d, fill)                   # each texel's neighbour d columns on
        dist = np.sqrt((gone(RX, np.nan) - RX) ** 2 + (gone(RY, np.nan) - RY) ** 2 + (gone(RZ, np.nan) - RZ) ** 2)
        at_seam = front_px & ~gone(front_px, False) & (~gone(cov, False) | (dist > gap))
        if a_range: at_seam &= (front_a >= a_range[0]) & (front_a <= a_range[1])
        cur = np.where(at_seam, img, 0.0)
        for _ in range(n):
            cur = np.where(front_px, 0.0, shifted(cur, 0, d))
            out = np.maximum(out, cur)
    return out


def write_mask(name, canvases, grow=2, relief=None):
    """Write the canvases' coverage as name; relief: (name, n, a_range) also writes it carried on n texels across the
    front's seams (seam_extend)."""
    img = np.zeros((S, S))
    for c in canvases:
        np.maximum.at(img, (c.ty, c.tx), c.coverage())
    for out_name, m in [(name, img)] + ([(relief[0], seam_extend(img, relief[1], relief[2]))] if relief else []):
        # bleed into the uncovered gutter round the islands, so filtering doesn't pull the old colour in at the edges
        for _ in range(grow):
            g = m.copy()
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                g = np.maximum(g, shifted(m, dy, dx))
            m = np.where(cov, m, g)
        path = os.path.join(base, out_name)
        write_png_grey(path, np.round(m * 255).astype(np.uint8))
        print('wrote %s (%d texels covered)' % (path, int((m > 0.5).sum())))


def texel_at(ty, tx, Q, depth, pt):
    """The texture position (px, texel centres at +0.5) of design point pt in a visible region: the mean of the texels
    within 0.15 cm of it on the texture piece nearest the viewer there (where two layers lie close, the outer one)."""
    d2 = ((Q - np.asarray(pt)) ** 2).sum(1)
    near = d2 < 0.15 ** 2
    if not near.any(): raise SystemExit('no visible coat texel near %s' % (pt,))
    i = np.nonzero(near)[0][np.argmax(depth[near])]
    near &= (np.abs(tx - tx[i]) < 25) & (np.abs(ty - ty[i]) < 25)
    wt = 1.0 / (np.sqrt(d2[near]) + 0.02)
    return float((tx[near] + 0.5) @ wt / wt.sum()), float((ty[near] + 0.5) @ wt / wt.sum())


fr, bk, ls = cfg['front'], cfg.get('back'), cfg.get('loop')
fty, ftx, FQ, FD = visible('front', fr)
front_px = np.zeros((S, S), bool); front_px[fty, ftx] = True
front_a = np.full((S, S), np.nan); front_a[fty, ftx] = FQ[:, 0]
seam = fr.get('seam_relief', {})       # { "px", "a", "lapels", "loops" }: the relief masks (seam_extend)
if bk:
    bk['axis_x'] = float(np.nanmean(RX[bk['axis_v'][0]:bk['axis_v'][1], bk['axis_u']]))
    bty, btx, BQ, BD = visible('back', bk)
    print('front: %d visible coat texels, centre line x %.2f cm; back: %d, centre line x %.2f cm' % (len(FQ), fr['axis_x'], len(BQ), bk['axis_x']))
else:
    print('front: %d visible coat texels, centre line x %.2f cm' % (len(FQ), fr['axis_x']))
mirror = lambda pts: [[-x, z] for x, z in pts]
buttons = []
neck = np.array(fr['neck'], np.float64)                               # [a, z] of the coat's top edge, left to right
loop_canvases = []

# --- front ------------------------------------------------------------------------------------------------------
if 'revers' in fr:
    rv = fr['revers']
    right = bezier(rv['point'], rv['control'], rv['top'])               # the folded edge, from the point up to the neck
    tan = right[-1] - right[-2]; tan /= np.linalg.norm(tan)
    up = right[-1] + tan * (155 - right[-1][1]) / tan[1]                  # carried on up past the neckline
    right = np.vstack([right, up])
    V = np.vstack([np.array(mirror(right[::-1].tolist())), right[1:]])     # left edge down to the point, right edge up
    canvas = Canvas(fty, ftx, FQ)
    sd = sd_poly(FQ, V)
    neck_z = np.interp(FQ[:, 0], neck[:, 0], neck[:, 1]) + rv['above_neck']
    canvas.add(np.maximum(sd, FQ[:, 1] - neck_z))
    write_mask('mask-revers.png', [canvas])

for lp in (fr['lapels'] if isinstance(fr.get('lapels'), list) else [fr['lapels']] if 'lapels' in fr else []):
    # broad lapels: facing colour from the neck to the waist, the outer edges an even
    # width outside the loops' tips either side of the loops' own centre line, the corners at the foot rounded, the neck
    # clipping the top. With "inner" (a half-width), two lapels with the coat between them, as on a coat worn open over
    # its waistcoat; without, one piece across the front, as lapels buttoned across.
    edge = np.array(lp['edge'], np.float64)                             # [half-width, z], top to bottom
    zz = np.linspace(edge[:, 1].max(), lp['bottom'], 160)
    hw = np.interp(zz, edge[::-1, 1], edge[::-1, 0])
    r = lp.get('corner', 0.0)
    c, top = lp['centre'], 155.0                                         # past the neck, which clips it
    outer = [[c + hw[0] - r, top]] + [[c + w - r, z] for w, z in zip(hw, zz)]
    outer[-1][1] = lp['bottom'] + r
    if 'inner' in lp:
        right = outer + [[c + lp['inner'] + r, lp['bottom'] + r], [c + lp['inner'] + r, top]]
        polys = [right, [[2 * c - x, z] for x, z in right]]
    else:
        polys = [outer + [[2 * c - x, z] for x, z in outer[::-1]]]
    canvas = Canvas(fty, ftx, FQ)
    sd = np.minimum.reduce([sd_poly(FQ, np.array(V)) for V in polys]) - r
    neck_z = np.interp(FQ[:, 0], neck[:, 0], neck[:, 1]) + lp['above_neck']
    canvas.add(np.maximum(sd, FQ[:, 1] - neck_z))
    rel = lp.get('relief', seam.get('lapels'))                          # "relief": false keeps one out of front.seam_relief
    write_mask(lp.get('out', 'mask-lapels.png'), [canvas], relief=(rel, seam['px'], seam.get('a')) if rel else None)

if 'revers_loops' in fr:
    # a loop each side per row, from its button (out) to its point (in), mirrored about front.loops_centre (default 0)
    lc0 = fr.get('loops_centre', 0.0)
    front_loops = Canvas(fty, ftx, FQ)
    for lp in fr['revers_loops']:
        for sg in (1, -1):
            front_loops.add(loop_sd(FQ, [lc0 + sg * lp['button'], lp['z']], [lc0 + sg * lp['tip'], lp['z']], ls))
            buttons.append(('front', lc0 + sg * lp['button'], lp['z']))
    loop_canvases.append(front_loops)
if 'meet' in fr:
    # where the two lapels meet down the middle, buttoned back and hooked together: a line from the neck to their foot
    mt = fr['meet']
    canvas = Canvas(fty, ftx, FQ)
    canvas.add(sd_line(FQ, [[mt['a'], 155.0], [mt['a'], mt['bottom']]], mt['width']))
    write_mask(mt.get('out', 'mask-meet.png'), [canvas])
if 'button_rows' in fr:
    rows = fr['button_rows']
    for i, z in enumerate(rows['z']):
        a = rows['a_top'] + (rows['a_bottom'] - rows['a_top']) * i / (len(rows['z']) - 1)
        for sg in (1, -1): buttons.append(('front', sg * a, z))


class Coverage:
    """A ready-made coverage over some texels, for write_mask."""

    def __init__(self, ty, tx, c): self.ty, self.tx, self.c = ty, tx, c

    def coverage(self): return self.c


if 'square_loops' in fr:
    # square-ended loops of striped lace, one a side per row. Each texel takes the loop
    # that covers it most (they don't touch), and its distance from that loop's middle line, mitred at the outer end,
    # gives the stripes, as chevron_overlay.py does for the drummers' chevrons
    sq = fr['square_loops']
    hw = sq['lace']['width'] / 2
    ts = tsize[fty, ftx]
    edge = lambda v: np.clip(v / ts + 0.5, 0.0, 1.0)
    lc = np.zeros(len(FQ)); dist = np.full(len(FQ), 1e9); shadow = np.zeros(len(FQ))
    sw, sa = sq.get('shadow', {}).get('width', 0.0), sq.get('shadow', {}).get('alpha', 0.0)
    for side in ('right', 'left'):
        sd_ = sq[side]
        x0, y0, w, h = sd_['rect']
        piece = (ftx >= x0) & (ftx < x0 + w) & (fty >= y0) & (fty < y0 + h)
        tips = np.array(sorted(sd_['tips']), np.float64)                   # by height, rising
        for z in sq['rows']:
            a0, a1 = sd_['start'], float(np.interp(z, tips[:, 0], tips[:, 1]))
            L, sgn = abs(a1 - a0), np.sign(a1 - a0)
            t = (FQ[:, 0] - a0) * sgn                                       # along the loop from its inner end
            c = np.abs(FQ[:, 1] - z)                                        # across it from its middle line
            D = np.where(t > L - hw, np.maximum(c, t - (L - hw)), c)
            k = edge(hw - D) * edge(t) * piece
            take = (k > lc) | ((lc == 0) & (k == 0) & piece & (D < dist) & (t > -0.3))
            lc = np.where(k > lc, k, lc)
            dist = np.where(take, D, dist)
            if sw > 0:
                shadow = np.maximum(shadow, sa * np.clip(1 - (D - hw) / sw, 0, 1) * (D > hw) * edge(t + 0.05) * piece)
            print('square loop %s z %.2f: a %.2f .. %.2f (%.2f cm), %d texels' % (side, z, a0, a1, L, int((k > 0.5).sum())))
        for z in sq['rows']:
            if side == 'right': buttons.append(('front', sq['button_a'], z))
    col = np.ones((len(FQ), 3)) * rgb(sq['lace']['color'])
    for st in sq.get('stripes', []):
        a, b = st['from'], st['to']
        m = edge(dist - a) * edge(b - dist) if a > 0 else edge(b - dist)
        col = col * (1 - m[:, None]) + rgb(st['color'])[None, :] * m[:, None]
    col *= (1.0 + sq['lace'].get('noise', 0.04) * np.random.default_rng(1802).standard_normal(len(FQ)))[:, None]
    alpha = lc + shadow * (1 - lc)
    col = np.where((alpha > 0)[:, None], col * (lc / np.maximum(alpha, 1e-6))[:, None], 0.0)
    rgba = np.zeros((S, S, 4), np.uint8)
    rgba[fty, ftx, :3] = np.clip(col * 255, 0, 255).astype(np.uint8)
    rgba[fty, ftx, 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    out_path = os.path.join(base, sq.get('out', 'overlay-loops.png'))
    write_png_rgba(out_path, rgba)
    print('wrote %s: lace %d texels, shadow %d' % (out_path, int((lc > 0.5).sum()), int(((shadow > 0.05) & (lc < 0.5)).sum())))
    write_mask(sq.get('mask', 'mask-loops.png'), [Coverage(fty, ftx, lc)])

# --- back -------------------------------------------------------------------------------------------------------
if bk and 'flaps' in bk:
    fl = bk['flaps']
    lerp = lambda pair, z: pair[0] + (pair[1] - pair[0]) * (fl['top'] - z) / (fl['top'] - fl['bottom'])
    flaps, edges, back_loops = Canvas(bty, btx, BQ), Canvas(bty, btx, BQ), Canvas(bty, btx, BQ)
    for sg in (1, -1):
        quad = [[sg * lerp(fl['inner'], fl['top']), fl['top']], [sg * lerp(fl['outer'], fl['top']), fl['top']],
                [sg * lerp(fl['outer'], fl['bottom']), fl['bottom']], [sg * lerp(fl['inner'], fl['bottom']), fl['bottom']]]
        flaps.add(sd_poly(BQ, quad))
        # the edging: down the inner side, along the bottom, up the outer side (the top runs into the waist seam)
        edges.add(sd_line(BQ, [quad[0], quad[3], quad[2], quad[1]], fl['edge']))
        for z in fl['loops_z']:
            bx = sg * (lerp(fl['outer'], z) - fl['button_in'])
            back_loops.add(loop_sd(BQ, [bx, z], [sg * (lerp(fl['inner'], z) + fl['tip_in']), z], ls, fl['loop_scale']))
            buttons.append(('back', bx, z))
    write_mask('mask-flaps.png', [flaps])
    write_mask('mask-flap-edges.png', [edges])
    loop_canvases.append(back_loops)
if loop_canvases:
    write_mask('mask-loops.png', loop_canvases, relief=(seam['loops'], seam['px'], seam.get('a')) if 'loops' in seam else None)

if 'drop_buttons' not in cfg and not buttons:
    sys.exit(0)
out = []
for side, x, z in buttons:
    u, v = texel_at(*((fty, ftx, FQ, FD) if side == 'front' else (bty, btx, BQ, BD)), [x, z])
    if side == 'back':
        # the cloth over the back of the waist wears the same texels on both sides, mirrored, and the raster keeps only one
        # side of it: where the other side has it outside this side's layer, the button goes on it here too (MoveButtons
        # tells the sides apart by cm)
        depth_at = lambda X: BD[((BQ - np.array([X, z])) ** 2).sum(1) < 0.15 ** 2].max()
        if depth_at(-x) > depth_at(x) + 0.2: u, v = texel_at(bty, btx, BQ, BD, [-x, z])
    out.append({'side': side, 'u': round(u, 1), 'v': round(v, 1), 'cm': [round(x, 2), z]})
path = os.path.join(base, 'coat-buttons.json')
with open(path, 'w') as f:
    f.write('{\n  "_about": "Written by mesh/coat_design.py from %s, for a script that moves the model\'s 3D buttons: take off the old ones that drop matches (cm: height above the soles, across from the coat\'s centre line, front or back) and put a button on the coat at each texture position here (px; cm: across from the centre line, height in the raster)",\n'
            % os.path.basename(cfg_path))
    f.write('  "drop": %s,\n' % json.dumps(cfg['drop_buttons']))
    f.write('  "buttons": [\n' + ',\n'.join('    ' + json.dumps(b, separators=(', ', ': ')) for b in out) + '\n  ]\n}\n')
print('wrote', path, len(out), 'buttons')
