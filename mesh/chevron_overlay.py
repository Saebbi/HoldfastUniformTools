# SPDX-License-Identifier: GPL-3.0-or-later
"""Paint lace chevrons on a sleeve as an RGBA overlay for a uniform texture. They are laid out on the model's own
surface (from mesh/uv_raster.py), so the lace keeps its true width all round the arm and the chevrons their true
shape. texpaint's "overlay" op lays the result over the diffuse. Needs numpy.
  python -I mesh/chevron_overlay.py <chevrons.json>
chevrons.json: { "raster": "...npz", "output": "...png",
  "rect": [x,y,w,h]      texels of the sleeve the chevrons may cover (stop it at the cuff),
  "centre_x": cm         the body's centre in the raster's x (the arms lie along x in the T-pose),
  "apexes": [cm, ...]    each chevron's point: its distance from the body's centre, on the sleeve's outer line,
  "drop": cm             how much further from the body a chevron's two ends are than its point (so it points to the
                         shoulder: "point up" once the arm hangs),
  "overshoot": cm        how far round the arm the ends reach past the sleeve's front and back,
  "lace": { "width": cm, "color": "#RRGGBB", "noise": 0.04 },
  "stripes": [ { "color": "#RRGGBB", "from": cm, "to": cm } ]   woven stripes, measured from the lace's middle line
                         outwards and repeated on both sides (from 0: one stripe down the middle),
  "shadow": { "width": cm, "alpha": 0-1 }   a soft shadow on the cloth round the lace }
Surface coordinates: in each texel column of the sleeve (which runs round the arm), the outer line is the highest texel
(the top of the T-pose arm, the outer side once it hangs), the front and back are the most forward and backward texels,
and a texel's place round the arm is its arc length from the outer line. Its place along the arm is its distance from the
body's centre. The chevrons are drawn in those two lengths, both in cm, so the lace's width comes out the same everywhere.
Relative paths resolve against the JSON's folder.
"""
import json, os, struct, sys, zlib
import numpy as np


def write_png_rgba(path, rgba):
    h, w, _ = rgba.shape
    raw = b''.join(b'\x00' + rgba[y].tobytes() for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def rgb(hexstr):
    return np.array([int(hexstr[i:i + 2], 16) for i in (1, 3, 5)], np.float64) / 255.0


cfg_path = sys.argv[1]
base = os.path.dirname(os.path.abspath(cfg_path))
cfg = json.load(open(cfg_path))
res = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
d = np.load(res(cfg['raster']))
X, Y, Z = (d[k].astype(np.float64) for k in ('x', 'y', 'z'))
S = Z.shape[0]
x0, y0, w, h = cfg['rect']
C = cfg['centre_x']

# --- surface coordinates, column by column
along = np.full((h, w), np.nan)    # distance from the body's centre (cm)
round_ = np.full((h, w), np.nan)   # arc length from the outer line, + towards the front (cm)
cols = []
for j in range(w):
    tx = x0 + j
    z = Z[y0:y0 + h, tx]
    if np.all(np.isnan(z)):
        continue
    top = int(np.nanargmax(z))
    P = np.stack([X[y0:y0 + h, tx], Y[y0:y0 + h, tx], Z[y0:y0 + h, tx]], 1)
    # the run of texels joined to the top one (the sleeve), up and down the column
    r0 = top
    while r0 > 0 and not np.isnan(z[r0 - 1]) and np.linalg.norm(P[r0 - 1] - P[r0]) < 2.0:
        r0 -= 1
    r1 = top
    while r1 < h - 1 and not np.isnan(z[r1 + 1]) and np.linalg.norm(P[r1 + 1] - P[r1]) < 2.0:
        r1 += 1
    if r1 - r0 < 50:
        continue
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P[r0:r1 + 1, 1:], axis=0), axis=1))])
    yy = P[r0:r1 + 1, 1]
    # front and back: the middle of the texels within 2 mm of the most forward (least y) and backward (most y) point,
    # since a flat-fronted sleeve has no single extreme texel
    front = np.nonzero(yy <= yy.min() + 0.2)[0].mean()
    back = np.nonzero(yy >= yy.max() - 0.2)[0].mean()
    cols.append((j, r0, r1, cum, top, front, back, abs(X[y0 + top, tx] - C)))
# smooth the outer line's row across the columns (it moves a pixel at a time), then measure round the arm from it
jj = np.array([c[0] for c in cols], np.float64)
top_fit = np.polyval(np.polyfit(jj, np.array([c[4] for c in cols], np.float64), 2), jj)
s_top, fronts, backs = [], [], []
for (j, r0, r1, cum, top, front, back, s0), t in zip(cols, top_fit):
    idx = np.arange(len(cum))
    a0 = np.interp(t - r0, idx, cum)
    round_[r0:r1 + 1, j] = cum - a0
    along[r0:r1 + 1, j] = np.abs(X[y0 + r0:y0 + r1 + 1, x0 + j] - C)
    s_top.append(s0)
    fronts.append(np.interp(front, idx, cum) - a0)
    backs.append(np.interp(back, idx, cum) - a0)
s_top = np.array(s_top)
front_fit = np.polyfit(s_top, np.array(fronts), 2)
back_fit = np.polyfit(s_top, np.array(backs), 2)
ok = ~np.isnan(along)
print('sleeve: %d texels; outer line at row %.0f..%.0f, %.1f..%.1f cm from the body\'s centre; front %.1f..%.1f cm and back %.1f..%.1f cm round from it' % (
    ok.sum(), y0 + top_fit.max(), y0 + top_fit.min(), s_top.min(), s_top.max(), min(fronts), max(fronts), -max(backs), -min(backs)))

# --- the chevrons
lw = cfg['lace']['width']
drop = cfg['drop']
over = cfg.get('overshoot', 0.0)
cov = np.zeros((h, w))        # lace coverage
dist = np.full((h, w), 1e9)   # |distance from the lace's middle line| of the nearest chevron (cm)
shadow = np.zeros((h, w))
sh = cfg.get('shadow', {})
sw, sa = sh.get('width', 0.0), sh.get('alpha', 0.0)
s_f = np.where(ok, along, 0.0)
a_f = np.where(ok, round_, 0.0)


def edge(v, step):
    return np.clip(v / step + 0.5, 0.0, 1.0)


for k, apex in enumerate(cfg['apexes']):
    end = apex + drop
    a_front = np.polyval(front_fit, end) + over
    a_back = np.polyval(back_fit, end) - over
    legs = []
    for a_end in (a_front, a_back):
        u = np.array([drop, a_end]); L = np.linalg.norm(u); u /= L
        # normal pointing out of the chevron: towards the shoulder, and towards the leg's own side
        n = np.array([-abs(u[1]), np.sign(a_end) * u[0]])
        legs.append((u, n, L))
    ds = s_f - apex
    da = a_f
    d_leg = [n[0] * ds + n[1] * da for (u, n, L) in legs]
    t_leg = [u[0] * ds + u[1] * da for (u, n, L) in legs]
    D = np.maximum(d_leg[0], d_leg[1])             # signed distance from the middle line, mitred at the point
    first = d_leg[0] >= d_leg[1]
    t = np.where(first, t_leg[0], t_leg[1])
    L = np.where(first, legs[0][2], legs[1][2])
    gy, gx = np.gradient(np.where(ok, D, np.nan))
    stepD = np.sqrt(np.nan_to_num(gx) ** 2 + np.nan_to_num(gy) ** 2)
    stepD = np.where((stepD > 1e-4) & (stepD < 1.0), stepD, 0.075)
    gy, gx = np.gradient(np.where(ok, t, np.nan))
    stept = np.sqrt(np.nan_to_num(gx) ** 2 + np.nan_to_num(gy) ** 2)
    stept = np.where((stept > 1e-4) & (stept < 1.0), stept, 0.075)
    capc = edge(L - t, stept)
    c = edge(lw / 2 - np.abs(D), stepD) * capc * ok
    # the chevrons don't touch, so each texel takes the one that covers it most (or, uncovered, the nearest)
    take = (c > cov) | ((cov == 0) & (c == 0) & (np.abs(D) < dist))
    cov = np.where(c > cov, c, cov)
    dist = np.where(take, np.abs(D), dist)
    if sw > 0:
        s_ = sa * np.clip(1 - (np.abs(D) - lw / 2) / sw, 0, 1) * (np.abs(D) > lw / 2) * capc * ok
        shadow = np.maximum(shadow, s_)
    deg = [np.degrees(np.arctan2(drop, abs(a))) for a in (a_front, a_back)]
    print('chevron %d: point %.1f cm, ends %.1f cm, %.1f cm to the front and %.1f cm to the back (%.0f and %.0f degrees), %d texels' % (
        k + 1, apex, end, a_front, -a_back, deg[0], deg[1], int((c > 0.5).sum())))

# --- colour: the lace, its woven stripes and a little grain; then the shadow round it
gy, gx = np.gradient(np.where(cov > 0, dist, np.nan))
step = np.sqrt(np.nan_to_num(gx) ** 2 + np.nan_to_num(gy) ** 2)
step = np.where((step > 1e-4) & (step < 1.0), step, 0.075)
col = np.ones((h, w, 3)) * rgb(cfg['lace']['color'])
for st in cfg.get('stripes', []):
    a, b = st['from'], st['to']
    m = edge(dist - a, step) * edge(b - dist, step) if a > 0 else edge(b - dist, step)
    col = col * (1 - m[..., None]) + rgb(st['color'])[None, None, :] * m[..., None]
rng = np.random.default_rng(1812)
col *= (1.0 + cfg['lace'].get('noise', 0.04) * rng.standard_normal((h, w)))[..., None]
alpha = cov + shadow * (1 - cov)
col = np.where((alpha > 0)[..., None], col * (cov / np.maximum(alpha, 1e-6))[..., None], 0.0)

rgba = np.zeros((S, S, 4), np.uint8)
rgba[y0:y0 + h, x0:x0 + w, :3] = np.clip(col * 255, 0, 255).astype(np.uint8)
rgba[y0:y0 + h, x0:x0 + w, 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
out = res(cfg['output'])
os.makedirs(os.path.dirname(out), exist_ok=True)
write_png_rgba(out, rgba)
print('wrote %s: lace %d texels, shadow %d' % (out, int((cov > 0.5).sum()), int(((shadow > 0.05) & (cov < 0.5)).sum())))
