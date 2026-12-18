#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paints breeches, a buttoned knee band, stockings and half-gaiters onto a uniform's trouser legs, as an overlay that a
recipe lays over the texture (texpaint's overlay op) or a script composes itself.

    python -I mesh/breeches.py examples/breeches.json

The legs of a 1770s light infantryman: white breeches to just below the knee, closed there by a band buckled on the
outside with a few buttons above it, white stockings, and short black gaiters to the middle of the calf, buttoned up
the outside. The colours and heights are the config's.

Works in each leg's own frame, from mesh/uv_raster.py's raster through tartan.leg_frame (the same seeds, UV map
and kept texels as a tartan.json): V the height above the soles in cm, U the distance round the leg from its front
crease in cm, growing outward on both legs. Every trouser texel takes the colour of its height: the breeches above
"breeches_from", the band below it, then the stockings, then the gaiters below "gaiter_top" (on a body whose trousers
come off below the knee those parts are hidden, but far LODs' long triangles may still show a little of them). The
band's buckle, the buttons above it and (with "gaiter_buttons") the gaiters' buttons sit on the outer side: where each
ring of texels reaches furthest out from between the legs, a little forward of it ("forward", cm).

"slim_leg" (the SDK's body): its trousers hide a slim lower leg, long buttoned gaiters from the shoe to just below the
knee (one island for both legs, under "seed" and inside "box", its triangles those of "mesh" (mesh/fbx_mesh.py's
JSON) there below "below" cm; its rows are level rings, their heights a line fitted to the raster's points on it, and its
top must be "breeches_from"; "button_x" its buttons' column). With "flat_normal" and "flat_ao" it also writes overlays
(their "output") that soften its relief and occlusion by their "strength" over the stockings and the band, for the normal
and occlusion recipes: a knitted stocking is smooth, and the gaiters' occlusion was baked with the trousers round them.
The SDK's uniforms keep them under the trousers: to show them, tuck the mesh's trousers into them, so they are the legs
below the knee band. On them the band and the stockings are painted over the gaiter cloth, the cloth below
"gaiter_top" and its own buttons left as they are, and a lighter rim along the gaiter's new top. Their own buttons
above it go from the normal and occlusion maps by the recipes (texpaint's inpaint).

Writes "output" (the trousers) and the slim legs' "output": RGBA images of the texture's size, their alpha the coverage
(0 where the texture stays as it is). Two, so that a recipe can carry the trousers' baked folds into theirs (overlay's
shading) and paint the slim legs flat: their cloth under the stockings is black, with light buttons.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tartan as tt                                                            # noqa: E402


def colour(s):
    return tt.hex_rgb(s)


def step(x, w):
    """0 below 0, 1 above, a linear ramp w wide (a texel's footprint) round it."""
    return np.clip(x / np.maximum(w, 1e-6) + 0.5, 0, 1)


def disc(du, dv, r, f):
    """Coverage of a disc of radius r (cm) at offsets du, dv (cm), f the texel's footprint (cm)."""
    return step(r - np.hypot(du, dv), f)


def dome(du, dv, r):
    """A domed button's shading: lighter towards its top (+v), a darker rim."""
    d = np.clip(np.hypot(du, dv) / r, 0, 1)
    return np.clip(1.0 + 0.32 * dv / r - 0.28 * d ** 4 - 0.25 * step(d - 0.84, 0.12), 0.45, 1.4)


class Paint:
    """The overlay being built: colour (0..255, premultiplied by the coverage) and coverage per texel."""

    def __init__(self, H, W):
        self.C = np.zeros((H, W, 3))
        self.A = np.zeros((H, W))

    def put(self, m, rgb, a=1.0):
        """Over what is there in mask m (its texels in row-major order), by coverage a (per texel, or one number)."""
        n = int(m.sum())
        a = np.broadcast_to(np.asarray(a, float), (n,))
        c = self.C[m]; old = self.A[m]
        rgb = np.broadcast_to(np.asarray(rgb, float), c.shape)
        self.C[m] = c * (1 - a[:, None]) + rgb * a[:, None]
        self.A[m] = old + (1 - old) * a


def outer_side(f, leg, xb):
    """Per row of a leg's island, U (cm) at the texel furthest out from between the legs (its outer side), smoothed."""
    M, ok, rows = leg['M'], leg['ok'], leg['rows']
    out = 1.0 if leg['xc'] > xb else -1.0
    us, rs = [], []
    for r in rows:
        c = np.flatnonzero(ok[r])
        if len(c) < 8: continue
        j = c[np.argmax(out * f['X'][r, c])]
        if not np.isnan(f['U'][r, j]):
            us.append(f['U'][r, j]); rs.append(r)
    us, rs = np.array(us), np.array(rs)
    sm = np.array([np.median(us[np.abs(rs - r) <= 12]) for r in rs])
    return np.interp(rows, rs, sm)


def legs_paint(cfg, f, P):
    """The trousers: every texel by its height, with the band, its buckle and the buttons."""
    U, V, FU, FV, keep = f['U'], f['V'], f['FU'], f['FV'], f['keep']
    col = {k: colour(v) for k, v in cfg['colors'].items()}
    top = float(cfg['breeches_from'])
    band_lo = top - float(cfg['band'])
    gtop = float(cfg['gaiter_top'])
    xb = np.mean([l['xc'] for l in f['legs']]) if len(f['legs']) > 1 else 0.0
    kb, bk, gb = cfg['knee_buttons'], cfg['buckle'], cfg.get('gaiter_buttons')
    report = []
    for leg in f['legs']:
        M = leg['M'] & ~np.isnan(U) & ~keep
        side = np.full(U.shape, np.nan)
        for r, u in zip(leg['rows'], outer_side(f, leg, xb)): side[r, M[r]] = u
        u, v, fu, fv = U[M], V[M], FU[M], FV[M]
        fp = np.hypot(fu, fv) / np.sqrt(2)
        s = side[M]
        # the cloth by height: breeches over the band over the stockings over the gaiters
        c = np.broadcast_to(col['gaiters'], (len(v), 3)).copy()
        for name, at in (('stockings', gtop), ('breeches', band_lo)):
            k = step(v - at, fv)[:, None]
            c = c * (1 - k) + col[name] * k
        k = np.ones(len(v))
        # shadows and seams: under the band on the stocking, the band's two seams, the breeches blousing over it, and
        # over the gaiter's top on the stocking; the gaiter's rim lighter
        k *= 1 - 0.16 * np.clip(1 - (band_lo - v) / 0.5, 0, 1) * (v < band_lo)
        k *= 1 - 0.10 * np.exp(-((v - band_lo - 0.18) / 0.12) ** 2) - 0.10 * np.exp(-((v - top + 0.18) / 0.12) ** 2)
        k *= 1 - 0.12 * np.clip(1 - (v - top) / 0.45, 0, 1) * (v >= top)
        k *= 1 - 0.14 * np.clip(1 - (v - gtop) / 0.35, 0, 1) * (v >= gtop)
        k *= 1 + 0.45 * np.clip(1 - (gtop - v) / 0.25, 0, 1) * (v < gtop)
        c *= k[:, None]
        # the knee band's buckle: a white-metal frame round the strap, its prong down the middle
        du, dv = u - (s - bk['forward']), v - (band_lo + top) / 2
        w2, h2, bar = bk['w'] / 2, bk['h'] / 2, bk['bar']
        outer = step(w2 - np.abs(du), fp) * step(h2 - np.abs(dv), fp)
        inner = step(w2 - bar - np.abs(du), fp) * step(h2 - bar - np.abs(dv), fp)
        prong = step(bar * 0.45 - np.abs(du), fp) * step(h2 - bar * 0.5 - np.abs(dv), fp)
        metal = np.clip(outer - inner + prong * inner, 0, 1)
        lit = np.clip(1.05 + 0.25 * dv / h2 - 0.2 * (np.abs(du) > w2 - bar), 0.6, 1.3)
        c = c * (1 - metal[:, None]) + (col['buckle'] * lit[:, None]) * metal[:, None]
        c *= (1 - 0.35 * np.clip(outer - metal, 0, 1) * (np.abs(dv) < h2 - bar))[:, None]   # the strap under it, in shadow
        nb = 0
        # the buttons up the outer side above the band, and the gaiters' up the outer side below their top
        spots = [(top + kb['first'] + i * kb['pitch'], kb['r'], kb['forward'], col['buttons']) for i in range(kb['count'])]
        if gb:
            h = gtop - gb['first']
            while h > float(gb.get('lowest', 0)):
                spots.append((h, gb['r'], gb['forward'], col['gaiter_buttons'])); h -= gb['pitch']
        for h, r, fw, rgb in spots:
            du, dv = u - (s - fw), v - h
            near = (np.abs(du) < r + 0.3) & (np.abs(dv) < r + 0.3)
            if not near.any(): continue
            a = disc(du[near], dv[near], r, fp[near])
            sh = dome(du[near], dv[near], r)
            cc = c[near]
            # a soft shadow under it first, then the button
            sd = disc(du[near], dv[near] + 0.12, r + 0.12, fp[near] + 0.1) * (1 - a)
            cc *= (1 - 0.3 * sd)[:, None]
            c[near] = cc * (1 - a[:, None]) + (rgb * sh[:, None]) * a[:, None]
            nb += 1
        P.put(M, c)
        report.append('leg at %s: %d texels, outer side at U %.1f..%.1f cm; %d buttons' % (
            leg['seed'], M.sum(), np.nanmin(s), np.nanmax(s), nb))
    return report


def slim_leg_paint(cfg, P, res):
    """The SDK body's slim lower legs: the band and the stockings over the gaiter cloth above the gaiters' new top."""
    sl = cfg['slim_leg']
    col = {k: colour(v) for k, v in cfg['colors'].items()}
    uv = tt.read_png(res(cfg['uvmap']))[:, :, :3].astype(np.int32)
    r_, g_, b_ = uv[:, :, 0], uv[:, :, 1], uv[:, :, 2]
    isl = ~((g_ > r_ + 40) & (g_ > b_ + 40)) & ((0.299 * r_ + 0.587 * g_ + 0.114 * b_) > 24)
    M = tt.flood(isl, *sl['seed'])
    x0, y0, x1, y1 = sl['box']
    ys, xs = np.nonzero(M)
    if xs.min() < x0 or xs.max() > x1 or ys.min() < y0 or ys.max() > y1:
        raise SystemExit('slim_leg: its island (x %d..%d, y %d..%d) is not inside its box %s' % (xs.min(), xs.max(), ys.min(), ys.max(), sl['box']))
    # its rows' heights: a line fitted to the raster's points on it (a few texels there are another piece's, far higher)
    ras = np.load(res(cfg['raster']))
    Z = ras['z'].astype(np.float64)
    chk = M & ~np.isnan(Z) & (Z < float(sl['below']))
    cy = np.nonzero(chk)[0]
    slope, icpt = np.polyfit(cy, Z[chk], 1)
    err = np.abs(Z[chk] - (icpt + slope * cy))
    if np.median(err) > 0.3 or slope >= 0:
        raise SystemExit('slim_leg: its rows are not level rings (a line through their heights is %.2f cm off at the median)' % np.median(err))
    hz = float(Z[chk].max())
    top = float(cfg['breeches_from'])
    if abs(hz - top) > 0.5:
        raise SystemExit('slim_leg: its top is %.1f cm up, "breeches_from" %.1f: they should meet' % (hz, top))
    band_lo = top - float(cfg['band'])
    gtop = float(cfg['gaiter_top'])
    mm = -slope                                                          # cm a row (about as much across a row)
    bx = float(sl['button_x'])
    bk = cfg['buckle']
    box = np.zeros(M.shape, bool); box[y0:y1 + 1, x0:x1 + 1] = True
    # every texel its triangles cover (from the mesh: the UV map's island misses those where other pieces' outlines
    # are drawn over it, and texels it shares with them, such as the wings' ends', take its colours too), and the gutter
    # round it inside the box that no other island's texels claim: far LODs' long triangles reach into that
    cover = tt_grow(slim_cover(res(sl['mesh']), tt_grow(M, 2), float(sl['below']), M.shape), 1)
    others = isl & ~cover & ~M
    area = box & (cover | M | ~tt_grow(others, 3))
    yy, xx = np.nonzero(area)
    v = icpt + slope * yy
    above = v >= gtop - 0.3
    yy, xx, v = yy[above], xx[above], v[above]
    f = mm
    c = np.broadcast_to(col['stockings'], (len(v), 3)).copy()
    k = step(v - band_lo, f)[:, None]
    c = c * (1 - k) + col['breeches'] * k
    kk = np.ones(len(v))
    kk *= 1 - 0.16 * np.clip(1 - (band_lo - v) / 0.5, 0, 1) * (v < band_lo)
    kk *= 1 - 0.10 * np.exp(-((v - band_lo - 0.18) / 0.12) ** 2) - 0.10 * np.exp(-((v - top + 0.18) / 0.12) ** 2)
    kk *= 1 - 0.14 * np.clip(1 - (v - gtop) / 0.35, 0, 1) * (v >= gtop)
    c *= kk[:, None]
    # the buckle on the band, on the outer side (the gaiters' button row)
    du, dv = (xx - bx) * mm, v - (band_lo + top) / 2
    w2, h2, bar = bk['w'] / 2, bk['h'] / 2, bk['bar']
    outer = step(w2 - np.abs(du), f) * step(h2 - np.abs(dv), f)
    inner = step(w2 - bar - np.abs(du), f) * step(h2 - bar - np.abs(dv), f)
    prong = step(bar * 0.45 - np.abs(du), f) * step(h2 - bar * 0.5 - np.abs(dv), f)
    metal = np.clip(outer - inner + prong * inner, 0, 1)
    lit = np.clip(1.05 + 0.25 * dv / h2 - 0.2 * (np.abs(du) > w2 - bar), 0.6, 1.3)
    c = c * (1 - metal[:, None]) + (col['buckle'] * lit[:, None]) * metal[:, None]
    c *= (1 - 0.35 * np.clip(outer - metal, 0, 1) * (np.abs(dv) < h2 - bar))[:, None]
    # coverage: the stockings and band whole; below the gaiters' top only their lighter rim, over the cloth
    a = step(v - gtop, f)
    rim = (1 - a) * np.clip(1 - (gtop - v) / 0.3, 0, 1)
    rgb = c * a[:, None] + (col['gaiters'] * 1.5) * (1 - a)[:, None]
    alpha = np.clip(a + 0.55 * rim, 0, 1)
    m = np.zeros(M.shape, bool); m[yy, xx] = True                       # yy, xx are in row-major order, as m[...] reads
    P.put(m, rgb, alpha)
    # its relief and occlusion softened where it is stocking and band (a knitted stocking is smooth, and the gaiters'
    # occlusion was baked with the trousers round them), the gaiters' below their top as they are
    for key, flat in (('flat_normal', (128, 128, 255)), ('flat_ao', (255, 255, 255))):
        if key in sl:
            Q = Paint(*M.shape)
            Q.put(m, flat, a * float(sl[key]['strength']))
            write(Q, res(sl[key]['output']))
    return 'slim legs: island x %d..%d, y %d..%d, its top %.1f cm up, %.3f cm a row (the raster\'s heights %.2f cm off at the median); painted %d texels from %.1f cm up (rows %d..%d), the buckle at x %.0f' % (
        xs.min(), xs.max(), ys.min(), ys.max(), hz, mm, np.median(err), m.sum(), gtop, y0, yy.max(), bx)


def slim_cover(path, isle, below, shape):
    """The texels the slim legs' triangles cover: those of the mesh (mesh/fbx_mesh.py's JSON: corners x, y, z
    in cm and u, v; polygons) whose texture's middle lies on their island (ISLE) and which are lower than BELOW cm."""
    d = json.load(open(path))
    C = np.array(d['corners'], float)
    tris = np.array([[p[0], p[i], p[i + 1]] for p in d['polys'] for i in range(1, len(p) - 1)])
    H, W = shape
    px = np.stack([C[:, 3] * W, (1 - C[:, 4]) * H], 1)
    c = px[tris].mean(1)
    pick = isle[np.clip(c[:, 1].astype(int), 0, H - 1), np.clip(c[:, 0].astype(int), 0, W - 1)] & (C[tris][:, :, 2].max(1) < below)
    m = np.zeros(shape, bool)
    for t in tris[pick]:
        (xa, ya), (xb, yb), (xc, yc) = px[t]
        lx, hx = int(np.floor(min(xa, xb, xc))), int(np.ceil(max(xa, xb, xc)))
        ly, hy = int(np.floor(min(ya, yb, yc))), int(np.ceil(max(ya, yb, yc)))
        den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if abs(den) < 1e-9: continue
        xs, ys = np.meshgrid(np.arange(lx, hx + 1) + 0.5, np.arange(ly, hy + 1) + 0.5)
        l1 = ((yb - yc) * (xs - xc) + (xc - xb) * (ys - yc)) / den
        l2 = ((yc - ya) * (xs - xc) + (xa - xc) * (ys - yc)) / den
        ins = (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
        sub = m[max(ly, 0):hy + 1, max(lx, 0):hx + 1]
        sub |= ins[max(0, -ly):max(0, -ly) + sub.shape[0], max(0, -lx):max(0, -lx) + sub.shape[1]]
    return m


def tt_grow(m, n):
    g = m.copy()
    for _ in range(n):
        h = g.copy()
        h[1:] |= g[:-1]; h[:-1] |= g[1:]; h[:, 1:] |= g[:, :-1]; h[:, :-1] |= g[:, 1:]
        g = h
    return g


def main():
    cfg_path = sys.argv[1]
    base = os.path.dirname(os.path.abspath(cfg_path))
    cfg = json.load(open(cfg_path))
    res = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    f = tt.leg_frame(cfg, res)
    H, W = f['U'].shape
    P = Paint(H, W)
    for line in legs_paint(cfg, f, P): print(line)
    write(P, res(cfg['output']))
    if cfg.get('slim_leg'):
        Q = Paint(H, W)
        print(slim_leg_paint(cfg, Q, res))
        write(Q, res(cfg['slim_leg']['output']))


def write(P, path):
    out = np.zeros(P.A.shape + (4,), np.uint8)
    on = P.A > 0
    out[on, :3] = np.round(np.clip(P.C[on] / P.A[on, None], 0, 255)).astype(np.uint8)
    out[on, 3] = np.round(P.A[on] * 255).astype(np.uint8)
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tt.write_png_rgba(path, out)
    print('wrote %s: %d texels' % (path, on.sum()))


if __name__ == '__main__':
    main()
