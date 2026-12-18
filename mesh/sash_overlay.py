# SPDX-License-Identifier: GPL-3.0-or-later
"""Paint a waist sash as an RGBA overlay for a uniform texture, using the model's height in texture space (from
mesh/uv_raster.py), so the band follows the coat exactly all the way round. texpaint's "overlay" op lays the
result over the diffuse. Needs numpy.
  python -I mesh/sash_overlay.py <sash.json>
sash.json: { "raster": "...npz", "output": "...png", "rect": [x,y,w,h] (texels the sash may cover: the coat's body),
             "z": [bottom, top] (cm), "color": "#RRGGBB", "stripe": {"color": "#RRGGBB", "width": fraction of the sash},
             "rib": cm between the worsted ribs, "shadow": cm of shadow cast on the coat below the sash,
             "mask": "...png" (optional: the sash's own coverage, white on black without the shadow, for texpaint's
             shape masks: what lies under the sash is cleared before it goes on),
             "relief": "...png" (optional: the same coverage carried on along each row for "relief_extend" texels (10)
             past the sash's ends where the texture's island ends (the coat's closure, where the fronts meet and the
             sash runs on), for texpaint's emboss: it rounds the sash's top and bottom edges, not its ends) }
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
z = np.load(res(cfg['raster']))['z'].astype(np.float64)
S = z.shape[0]
x0, y0, w, h = cfg['rect']
inrect = np.zeros_like(z, bool)
inrect[y0:y0 + h, x0:x0 + w] = True
ok = inrect & ~np.isnan(z)
zz = np.where(ok, z, -1e9)
zb, zt = cfg['z']
# height change per texel, for one-texel anti-aliased edges
gy, gx = np.gradient(np.where(ok, z, np.nan))
step = np.sqrt(np.nan_to_num(gx) ** 2 + np.nan_to_num(gy) ** 2)
step = np.where((step > 1e-4) & (step < 1.0), step, 0.08)
edge = lambda d: np.clip(d / step + 0.5, 0.0, 1.0)
band = edge(zz - zb) * edge(zt - zz) * ok
t = np.clip((zz - zb) / (zt - zb), 0, 1)
# colour: crimson, rounded (darker towards both edges), fine worsted ribs running round the body, a little noise
shade = (0.78 + 0.30 * np.sin(np.pi * t)) * (1.0 - 0.08 * (0.5 + 0.5 * np.cos(2 * np.pi * (zz - zb) / cfg.get('rib', 0.5))))
rng = np.random.default_rng(1810)
shade *= 1.0 + 0.05 * rng.standard_normal(z.shape)
col = rgb(cfg['color'])[None, None, :] * shade[..., None]
if cfg.get('stripe'):
    half = cfg['stripe']['width'] * (zt - zb) / 2
    mid = (zb + zt) / 2
    s = edge(half - np.abs(zz - mid))
    scol = rgb(cfg['stripe']['color'])[None, None, :] * shade[..., None]
    col = col * (1 - s[..., None]) + scol * s[..., None]
alpha = band
# shadow cast on the coat just below the sash
sh = cfg.get('shadow', 0)
if sh > 0:
    below = ok & (zz < zb) & (zz > zb - sh)
    sa = np.where(below, 0.35 * (1 - (zb - zz) / sh), 0.0)
    sa = sa * (1 - band)
    col = np.where((band > 0)[..., None], col, 0.0)
    alpha = np.maximum(alpha, sa)
rgba = np.zeros((S, S, 4), np.uint8)
rgba[..., :3] = np.clip(col * 255, 0, 255).astype(np.uint8)
rgba[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
out = res(cfg['output'])
os.makedirs(os.path.dirname(out), exist_ok=True)
write_png_rgba(out, rgba)
print('wrote %s: sash %d texels, z %.1f-%.1f cm' % (out, int((band > 0.5).sum()), zb, zt))
if cfg.get('mask'):
    cov = np.zeros((S, S, 4), np.uint8)
    cov[..., :3] = np.clip(band * 255 + 0.5, 0, 255).astype(np.uint8)[..., None]
    cov[..., 3] = 255
    mout = res(cfg['mask'])
    os.makedirs(os.path.dirname(mout), exist_ok=True)
    write_png_rgba(mout, cov)
    print('wrote %s: the sash\'s coverage' % mout)
if cfg.get('relief'):
    # an end of the sash in a row is a seam if the texel beyond it is off the mesh or on another piece (its height jumps
    # by more than 2 cm); the sash's own top and bottom edges run through the cloth, where the height changes smoothly
    ext = int(cfg.get('relief_extend', 10))
    rel = band.copy()
    seams = 0
    for y in range(y0, y0 + h):
        on = band[y] > 0
        if not on.any():
            continue
        d = np.diff(on.astype(np.int8))
        ends = [(x, 1) for x in np.nonzero(d == -1)[0]] + [(x + 1, -1) for x in np.nonzero(d == 1)[0]]
        for x, dx in ends:
            nx = x + dx
            if nx < 0 or nx >= S:
                continue
            if not (np.isnan(z[y, nx]) or abs(z[y, nx] - z[y, x]) > 2.0):
                continue
            seams += 1
            for k in range(1, ext + 1):
                px = x + dx * k
                if px < 0 or px >= S:
                    break
                rel[y, px] = max(rel[y, px], band[y, x])
    cov = np.zeros((S, S, 4), np.uint8)
    cov[..., :3] = np.clip(rel * 255 + 0.5, 0, 255).astype(np.uint8)[..., None]
    cov[..., 3] = 255
    rout = res(cfg['relief'])
    os.makedirs(os.path.dirname(rout), exist_ok=True)
    write_png_rgba(rout, cov)
    print('wrote %s: the sash\'s coverage for its relief, carried on %d texels past %d row ends at seams' % (rout, ext, seams))
