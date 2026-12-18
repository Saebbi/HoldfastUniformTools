# SPDX-License-Identifier: GPL-3.0-or-later
"""Weave a tartan onto a uniform's trousers: an RGBA overlay of the texture's size for texpaint's "overlay" op (use it
with "shading", so the cloth keeps the trousers' folds and wear). The sett is laid out on the cloth in centimetres, from
the model's position in texture space (mesh/uv_raster.py): the weft (the stripes across the leg) by height, the
warp (the stripes down it) by the distance round the leg from its front crease, measured along the surface. So the
checks come out square and the same size from the waist to the ankle however the UV map stretches the leg, and a pivot
of the sett lies on each leg's front crease: the legs mirror each other and the front of each is symmetric, as a tailor
would cut them. Colours cross as in a 2/2 twill: half warp, half weft, mixed as light (linear), with a faint diagonal.
Needs numpy.
  python -I mesh/tartan.py <tartan.json>
tartan.json: {
  "raster": "...npz" (uv_raster.py's x, y, z of every texel, in cm, z up, the model facing -y),
  "uvmap": "...png" (the SDK's UV map, read as texpaint reads it: islands grey/white, gutter black, borders green),
  "seeds": [[x, y], ...] (a texel on each trouser leg's island),
  "output": "...png",
  "colors": { "R": "#RRGGBB", ... } (the sett's colour codes),
  "sett": "K/4 R32 K32 Y/4" (the thread count: colour code and threads per stripe; a slash on the first and last stripe
          marks the pivots, where the sett mirrors, each counted once; without slashes the sett repeats as written),
  "sett_cm": 10 (one full repeat on the cloth),
  "warp_pivot": 0 (the pivot on each leg's front crease: 0 the first, 1 the last),
  "weft_pivot": 0, "weft_at": 50 (cm above the soles where that pivot's middle lies),
  "twill": 0.12 (0-0.5: how strongly the twill's diagonals show where two colours cross), "twill_cm": 0.35,
  "keep": { "circles": [[x, y, r], ...], "image": "...png", "below": 0.75 } (left out of the overlay: the trousers' buttons,
           the texels in the circles darker in the image than "below" times the islands' median brightness; without an
           image, the whole circles) }
Relative paths resolve against the JSON's folder.
"""
import json, os, re, struct, sys, zlib
import numpy as np


def read_png(path):
    """8-bit, non-interlaced PNG -> (h, w, 4) uint8."""
    d = open(path, 'rb').read()
    if d[:8] != b'\x89PNG\r\n\x1a\n': raise SystemExit('%s is not a PNG' % path)
    p, idat, plte = 8, [], None
    while p < len(d):
        ln, t = struct.unpack('>I4s', d[p:p + 8]); body = d[p + 8:p + 8 + ln]; p += 12 + ln
        if t == b'IHDR': w, h, bd, ct, _, _, il = struct.unpack('>IIBBBBB', body)
        elif t == b'IDAT': idat.append(body)
        elif t == b'PLTE': plte = np.frombuffer(body, np.uint8).reshape(-1, 3)
    if bd != 8 or il != 0: raise SystemExit('%s: only 8-bit, non-interlaced PNGs' % path)
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    stride = w * ch
    rows = np.frombuffer(zlib.decompress(b''.join(idat)), np.uint8).reshape(h, stride + 1)
    out = np.zeros((h, stride), np.uint8)
    prev = np.zeros(stride, np.int32)
    for y in range(h):
        f, line = rows[y, 0], rows[y, 1:].astype(np.int32)
        if f == 0: cur = line
        elif f == 1: cur = (np.cumsum(line.reshape(w, ch), 0) & 255).reshape(-1)
        elif f == 2: cur = (line + prev) & 255
        else:                                                    # average, Paeth: byte by byte
            c, up = line.tolist(), prev.tolist()
            for i in range(stride):
                a = c[i - ch] if i >= ch else 0
                if f == 3: c[i] = (c[i] + ((a + up[i]) >> 1)) & 255
                else:
                    b = up[i]; cc = up[i - ch] if i >= ch else 0
                    pa, pb, pc = abs(b - cc), abs(a - cc), abs(a + b - 2 * cc)
                    c[i] = (c[i] + (a if pa <= pb and pa <= pc else (b if pb <= pc else cc))) & 255
            cur = np.array(c, np.int32)
        out[y] = cur; prev = cur
    a = out.reshape(h, w, ch)
    if ct == 3: a = plte[a[:, :, 0]]
    elif ch in (1, 2): a = np.repeat(a[:, :, :1], 3, 2)
    if a.shape[2] == 3: a = np.concatenate([a, np.full((h, w, 1), 255, np.uint8)], 2)
    return a


def write_png_rgba(path, rgba):
    h, w, _ = rgba.shape
    raw = b''.join(b'\x00' + rgba[y].tobytes() for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def flood(isl, sx, sy):
    """The island under (sx, sy): 4-connected texels where isl is true (scanline fill)."""
    H, W = isl.shape
    m = np.zeros_like(isl)
    if not isl[sy, sx]: raise SystemExit('seed %d,%d is not on an island' % (sx, sy))
    stack = [(sx, sy)]
    while stack:
        x, y = stack.pop()
        if m[y, x] or not isl[y, x]: continue
        free = isl[y] & ~m[y]
        lft = np.flatnonzero(~free[:x]); x0 = lft[-1] + 1 if len(lft) else 0
        rgt = np.flatnonzero(~free[x + 1:]); x1 = x + rgt[0] if len(rgt) else W - 1
        m[y, x0:x1 + 1] = True
        for ny in (y - 1, y + 1):
            if 0 <= ny < H:
                seg = isl[ny, x0:x1 + 1] & ~m[ny, x0:x1 + 1]
                for i in np.flatnonzero(seg & ~np.r_[False, seg[:-1]]): stack.append((x0 + int(i), ny))
    return m


def hex_rgb(s):
    return np.array([int(s[i:i + 2], 16) for i in (1, 3, 5)], np.float64)


def to_linear(c):
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(l):
    l = np.clip(l, 0, 1)
    return np.where(l <= 0.0031308, l * 12.92, 1.055 * l ** (1 / 2.4) - 0.055) * 255


def parse_sett(text, colors):
    toks = re.findall(r'([A-Za-z]+)(/?)(\d+(?:\.\d+)?)', text)
    if not toks: raise SystemExit('no stripes in sett %r' % text)
    seq = [(c.upper(), float(n)) for c, _, n in toks]
    for c, _ in seq:
        if c not in colors: raise SystemExit('the sett\'s colour %s has no entry in "colors"' % c)
    if toks[0][1] == '/' and toks[-1][1] == '/':           # symmetric: mirror at both pivots, each counted once
        full = seq + seq[-2:0:-1]
        pivots = [seq[0][1] / 2, sum(n for _, n in seq[:-1]) + seq[-1][1] / 2]
    else:
        full, pivots = seq, [0.0, 0.0]
    return full, pivots


class Sett:
    """One repeat of the sett, sampled finely in linear light, for box-filtered lookups (texels span 2-3 threads)."""
    SUB = 16

    def __init__(self, full, colors):
        self.N = sum(n for _, n in full)
        t = (np.arange(int(round(self.N * self.SUB))) + 0.5) / self.SUB
        idx = np.searchsorted(np.cumsum([n for _, n in full]), t, side='right')
        lin = np.array([to_linear(hex_rgb(colors[c])) for c, _ in full])[np.minimum(idx, len(full) - 1)]
        self.C = np.concatenate([np.zeros((1, 3)), np.cumsum(lin, 0) / self.SUB])

    def integral(self, x):
        n = np.floor(x / self.N)
        r = (x - n * self.N) * self.SUB
        i = np.clip(np.floor(r).astype(int), 0, len(self.C) - 2)
        f = (r - i)[:, None]
        return n[:, None] * self.C[-1] + self.C[i] + f * (self.C[i + 1] - self.C[i])

    def mean(self, t, w):
        """Mean linear colour over threads [t - w/2, t + w/2]."""
        w = np.maximum(w, 1e-3)
        return (self.integral(t + w / 2) - self.integral(t - w / 2)) / w[:, None]


def extrapolate(xs, xp, fp):
    """np.interp, but carried on straight past the ends (along the slope of the last few points)."""
    out = np.interp(xs, xp, fp)
    if len(xp) >= 2:
        k = min(5, len(xp) - 1)
        lo, hi = xs < xp[0], xs > xp[-1]
        out[lo] = fp[0] + (xs[lo] - xp[0]) * (fp[k] - fp[0]) / (xp[k] - xp[0])
        out[hi] = fp[-1] + (xs[hi] - xp[-1]) * (fp[-1] - fp[-1 - k]) / (xp[-1] - xp[-1 - k])
    return out


def leg_frame(cfg, res):
    """Each trouser leg's texels on the cloth (cfg's raster, uvmap, seeds and keep; RES resolves its paths): V the
    height above the soles (cm), U the distance round the leg from its front crease (cm, growing outward on both legs,
    so they mirror), FU and FV a texel's footprint in each; KEEP the texels left out. Also used by breeches.py."""
    ras = np.load(res(cfg['raster']))
    X, Y, Z = (ras[k].astype(np.float64) for k in ('x', 'y', 'z'))
    H, W = Z.shape
    uv = read_png(res(cfg['uvmap']))[:, :, :3].astype(np.int32)
    if uv.shape[:2] != (H, W): raise SystemExit('the UV map is %dx%d, the raster %dx%d' % (uv.shape[1], uv.shape[0], W, H))
    r_, g_, b_ = uv[:, :, 0], uv[:, :, 1], uv[:, :, 2]
    isl = ~((g_ > r_ + 40) & (g_ > b_ + 40)) & ((0.299 * r_ + 0.587 * g_ + 0.114 * b_) > 24)
    U = np.full((H, W), np.nan); V = np.full((H, W), np.nan)
    FU = np.full((H, W), np.nan); FV = np.full((H, W), np.nan)
    legs = []
    for sx, sy in cfg['seeds']:
        M = flood(isl, int(sx), int(sy))
        ok = M & ~np.isnan(Z)
        rows = np.flatnonzero(M.any(1))
        # the leg's middle (x), from its full loops below the crotch
        mids = [(X[r][ok[r]].min() + X[r][ok[r]].max()) / 2 for r in rows if ok[r].sum() > 8 and 20 < np.nanmedian(Z[r][ok[r]]) < 65]
        if not mids: raise SystemExit('seed %d,%d: no rows between 20 and 65 cm up' % (sx, sy))
        legs.append(dict(M=M, ok=ok, rows=rows, xc=float(np.median(mids)), seed=(sx, sy)))
    xb = np.mean([l['xc'] for l in legs]) if len(legs) > 1 else 0.0   # between the legs

    keep = np.zeros((H, W), bool)
    kc = cfg.get('keep', {})
    yy, xx = np.mgrid[0:H, 0:W]
    for cx, cy, rad in kc.get('circles', []):
        keep |= (xx - cx) ** 2 + (yy - cy) ** 2 <= rad * rad
    if keep.any() and kc.get('image'):
        im = read_png(res(kc['image']))[:, :, :3].astype(np.float64) @ np.array([0.299, 0.587, 0.114])
        allm = np.zeros((H, W), bool)
        for leg in legs: allm |= leg['M']
        dark = keep & (im < float(kc.get('below', 0.75)) * np.median(im[allm]))
        grow = dark.copy()                                       # and their anti-aliased edge
        grow[1:] |= dark[:-1]; grow[:-1] |= dark[1:]; grow[:, 1:] |= dark[:, :-1]; grow[:, :-1] |= dark[:, 1:]
        keep = grow & keep

    for leg in legs:
        M, ok, rows, xc = leg['M'], leg['ok'], leg['rows'], leg['xc']
        outward = 1.0 if xc > xb else -1.0
        # weft: every row of the island is one height (the UV map unrolls the legs in horizontal rings)
        zr = np.array([np.median(Z[r][ok[r]]) if ok[r].any() else np.nan for r in rows])
        have = ~np.isnan(zr)
        zr = extrapolate(rows.astype(float), rows[have].astype(float), zr[have])
        fz = np.abs(np.gradient(zr)) if len(zr) > 1 else np.full(len(zr), 0.1)
        width = np.median([ok[r].sum() for r in rows])
        done, signs = {}, []
        for i, r in enumerate(rows):
            cols = np.flatnonzero(M[r])
            V[r, cols] = zr[i]; FV[r, cols] = fz[i]
            vc = np.flatnonzero(ok[r])
            if len(vc) < 0.85 * width: continue                     # a partial ring (the hem): from its neighbours below
            P = np.stack([X[r, vc], Y[r, vc], Z[r, vc]], 1)
            s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
            # the front crease: where the ring crosses the leg's middle on its front half (the model faces -y)
            front = P[:, 1] < (P[:, 1].min() + P[:, 1].max()) / 2
            d = P[:, 0] - xc
            cross = np.flatnonzero(front[:-1] & front[1:] & (np.sign(d[:-1]) != np.sign(d[1:])))
            if len(cross):
                j = cross[np.argmin(P[cross, 1])]
                f = d[j] / (d[j] - d[j + 1])
                sc = s[j] + f * (s[j + 1] - s[j])
                dx = P[j + 1, 0] - P[j, 0]
            else:
                j = np.flatnonzero(front)[np.argmin(np.abs(d[front]))]
                sc = s[j]
                dx = P[min(j + 1, len(P) - 1), 0] - P[max(j - 1, 0), 0]
            signs.append(1.0 if dx * outward > 0 else -1.0)
            u = extrapolate(cols.astype(float), vc.astype(float), s - sc)
            U[r, cols] = u
            FU[r, cols] = np.clip(np.abs(np.gradient(u)), 0.03, 0.6) if len(u) > 1 else 0.1
            done[r] = cols
        if not done: raise SystemExit('seed %d,%d: no full rings' % leg['seed'])
        drows = np.array(sorted(done))
        for r in rows:                                            # partial rings: the nearest full ring's columns
            if r in done: continue
            rf = drows[np.argmin(np.abs(drows - r))]
            cols = np.flatnonzero(M[r])
            U[r, cols] = extrapolate(cols.astype(float), done[rf].astype(float), U[rf, done[rf]])
            FU[r, cols] = np.interp(cols, done[rf], FU[rf, done[rf]])
        sign = 1.0 if np.median(signs) > 0 else -1.0                 # u grows outward on both legs: they mirror
        U[M] *= sign
        rings = [np.nanmax(U[r][M[r]]) - np.nanmin(U[r][M[r]]) for r in drows]
        print('island at %s: %d texels, %d rows (%d full rings), %.1f..%.1f cm up, middle x %.1f, rings %.0f..%.0f cm round' % (
            leg['seed'], M.sum(), len(rows), len(drows), zr.min(), zr.max(), xc, min(rings), max(rings)))
    return dict(X=X, Y=Y, Z=Z, U=U, V=V, FU=FU, FV=FV, keep=keep, legs=legs)


def main():
    cfg_path = sys.argv[1]
    base = os.path.dirname(os.path.abspath(cfg_path))
    cfg = json.load(open(cfg_path))
    res = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    colors = {k.upper(): v for k, v in cfg['colors'].items()}
    full, pivots = parse_sett(cfg['sett'], colors)
    sett = Sett(full, colors)
    tw = float(cfg['sett_cm']) / sett.N                              # cm per thread
    warp0 = pivots[int(cfg.get('warp_pivot', 0))]
    weft0 = pivots[int(cfg.get('weft_pivot', 0))]
    weft_at = float(cfg.get('weft_at', 50))
    print('sett: %d stripes, %g threads a repeat, %.3f mm a thread; pivots at threads %g and %g' % (
        len(full), sett.N, tw * 10, pivots[0], pivots[1]))

    f = leg_frame(cfg, res)
    U, V, FU, FV, keep = f['U'], f['V'], f['FU'], f['FV'], f['keep']
    H, W = U.shape

    m = ~np.isnan(U) & ~keep
    u, v = U[m], V[m]
    warp = sett.mean(u / tw + warp0, FU[m] / tw)
    weft = sett.mean((v - weft_at) / tw + weft0, FV[m] / tw)
    k = float(cfg.get('twill', 0.12)) * np.sin(2 * np.pi * (u + v) / float(cfg.get('twill_cm', 0.35)))
    lin = (0.5 + k)[:, None] * warp + (0.5 - k)[:, None] * weft
    out = np.zeros((H, W, 4), np.uint8)
    out[m, :3] = np.round(to_srgb(lin)).astype(np.uint8)
    out[m, 3] = 255
    path = res(cfg['output'])
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    write_png_rgba(path, out)
    print('wrote %s: %d texels (%d kept out)' % (path, m.sum(), (keep & ~np.isnan(U)).sum()))


if __name__ == '__main__':
    main()
