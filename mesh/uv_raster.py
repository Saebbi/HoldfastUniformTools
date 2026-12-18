# SPDX-License-Identifier: GPL-3.0-or-later
"""Rasterise a mesh's per-corner positions into texture space: for every texel a triangle covers, the interpolated
x, y, z of the model. Writes <out>.npz (float32 maps, NaN where uncovered) and <out>_z.png, a height preview with
contours every 5 cm (white) and 10 cm (black). Islands shared by several parts (both sleeves use one) keep the
last part drawn. Needs numpy.
  python -I mesh/uv_raster.py mesh.json out_prefix [size=2048]"""
import json, struct, sys, zlib
import numpy as np

def write_png(path, rgb):
    h, w, _ = rgb.shape
    raw = b''.join(b'\x00' + rgb[y].astype(np.uint8).tobytes() for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) +
                           chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

d = json.load(open(sys.argv[1]))
out = sys.argv[2]
S = int(sys.argv[3]) if len(sys.argv) > 3 else 2048
C = np.array(d['corners'])
P, UV = C[:, :3], C[:, 3:5]
T = np.stack([UV[:, 0] * S, (1 - UV[:, 1]) * S], 1)
maps = np.full((3, S, S), np.nan, np.float32)
for poly in d['polys']:
    for k in range(1, len(poly) - 1):
        tri = [poly[0], poly[k], poly[k + 1]]
        a, b, c = T[tri]
        x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
        x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, S - 1), min(y1, S - 1)
        if x1 < x0 or y1 < y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-9: continue
        l1 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / den
        l2 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        if not inside.any(): continue
        pa, pb, pc = P[tri]
        for ax in range(3):
            v = l1 * pa[ax] + l2 * pb[ax] + l3 * pc[ax]
            sub = maps[ax, y0:y1 + 1, x0:x1 + 1]
            sub[inside] = v[inside]
np.savez_compressed(out + '.npz', x=maps[0], y=maps[1], z=maps[2])
z = maps[2]
img = np.zeros((S, S, 3), np.float32)
ok = ~np.isnan(z)
zn = np.where(ok, z, 0)
img[..., 0] = np.where(ok, 60 + 195 * zn / 190.0, 0)
img[..., 1] = np.where(ok, 60 + 120 * (1 - zn / 190.0), 0)
img[..., 2] = np.where(ok, 90, 0)
band = np.floor(zn / 5.0)
edge = np.zeros_like(ok)
edge[:, 1:] |= (band[:, 1:] != band[:, :-1]) & ok[:, 1:] & ok[:, :-1]
edge[1:, :] |= (band[1:, :] != band[:-1, :]) & ok[1:, :] & ok[:-1, :]
ten = np.floor(zn / 10.0)
edge10 = np.zeros_like(ok)
edge10[:, 1:] |= (ten[:, 1:] != ten[:, :-1]) & ok[:, 1:] & ok[:, :-1]
edge10[1:, :] |= (ten[1:, :] != ten[:-1, :]) & ok[1:, :] & ok[:-1, :]
img[edge] = [255, 255, 255]
img[edge10] = [0, 0, 0]
write_png(out + '_z.png', img)
print('covered texels', int(ok.sum()))
