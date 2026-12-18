# SPDX-License-Identifier: GPL-3.0-or-later
"""Paint the brass of a sash buckle, and its shadow on the sash. The buckle itself has to be modelled onto the mesh (the same
file holds its sizes, in cm); its texture is this tile, laid on it straight from the front. Needs numpy.
  python -I mesh/sash_buckle.py examples/buckle.json
Writes into the file's "out" folder:
  buckle-diffuse.png, buckle-normal.png, buckle-specular.png (smoothness in its alpha), buckle-ao.png
                      the tile, for a recipe to paste at "tile": brass of the colour ramp and highlight of "finish" (that
                      key of the JSON file it names, so a badge and a buckle can share one), brightest along the middle of
                      each bar. The relief is the model's, so the normal map is flat
  buckle_shadow.png   texture size: the buckle's shadow on the sash round it, for the diffuse's overlay step
and "preview": the buckle on a crimson sash at four times the tile's size, the sash's stripe in "preview_stripe" (#RRGGBB).
Relative paths resolve against the JSON's folder.
"""
import json, os, struct, sys, zlib
import numpy as np

def write_png(path, img):
    h, w, c = img.shape
    raw = b''.join(b'\x00' + img[y].tobytes() for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {3: 2, 4: 6}[c], 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

to8 = lambda a: np.clip(np.round(a), 0, 255).astype(np.uint8)

def rounded(s, t, hw, hh, r):
    """Signed distance to a rounded rectangle about 0,0 (negative inside)."""
    qx, qy = np.abs(s) - (hw - r), np.abs(t) - (hh - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r

def bars(s, t, c):
    """Distance (cm) to the nearest bar's middle line as a share of its half width (0 on the line, 1 at its edge), and
    the distance to the buckle's outline (negative on the metal), at s (cm to the viewer's right) and t (cm up)."""
    b = c['bar'] / 2
    line = np.abs(rounded(s, t, c['width'] / 2 - b, c['height'] / 2 - b, max(c['corner'] - b, 0.01)))
    share, out = line / b, line - b
    cb = c['centre_bar'] / 2
    d = np.where(np.abs(t) < c['height'] / 2 - b, np.abs(s), np.inf)
    share, out = np.minimum(share, d / cb), np.minimum(out, d - cb)
    p = c['prong'] / 2
    for at in c['prongs']:
        along = np.maximum(np.maximum(-cb - s, s - (c['width'] / 2 - b)), 0)
        d = np.hypot(along, t - at)
        share, out = np.minimum(share, d / p), np.minimum(out, d - p)
    return share, out

def main(path):
    base = os.path.dirname(os.path.abspath(path))
    res = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    c = json.load(open(path))
    fin = json.load(open(res(c['finish'])))['finish']
    out = res(c['out']); os.makedirs(out, exist_ok=True)
    tx, ty, tw, th = c['tile']
    need = max(c['width'], c['height']) * c['scale'] + 6
    if need > min(tw, th): sys.exit('the buckle needs %.0f px with its margin, the tile is %d x %d' % (need, tw, th))
    stops = fin['colour_ramp']
    ramp = lambda v: np.stack([np.interp(v, [q[0] for q in stops], [q[1][i] for q in stops]) for i in range(3)], -1)

    # the tile: brass all over, so nothing else bleeds in at its edges
    def brass(px_per_texel):
        n = px_per_texel
        X, Y = np.meshgrid((np.arange(tw * n) + 0.5) / n - tw / 2, (np.arange(th * n) + 0.5) / n - th / 2)
        share, sd = bars(X / c['scale'], -Y / c['scale'], c)
        v = c['brightness'] + (c['edge'] - c['brightness']) * np.clip(share, 0, 1) ** 2
        return v, sd
    v4, sd4 = brass(4)
    v = v4.reshape(th, 4, tw, 4).mean((1, 3))
    rng = np.random.default_rng(38)
    g = rng.standard_normal((th, tw))
    g = (g + np.roll(g, 1, 1) + np.roll(g, 2, 1)) / 3 ** 0.5           # fine polishing marks, running across
    v = np.clip(v * (1 + c['grain'] * g), 0, 1)
    write_png(os.path.join(out, 'buckle-diffuse.png'), np.dstack([to8(ramp(v)), np.full((th, tw), 255, np.uint8)]))
    write_png(os.path.join(out, 'buckle-normal.png'), np.dstack([np.full((th, tw), q, np.uint8) for q in (128, 128, 255)]))
    spec = np.array(fin['highlight'], float) * (fin['highlight_low'] + (1 - fin['highlight_low']) * v)[..., None]
    write_png(os.path.join(out, 'buckle-specular.png'), np.dstack([to8(spec), np.full((th, tw), to8(c['smoothness'] * 255), np.uint8)]))
    write_png(os.path.join(out, 'buckle-ao.png'), np.full((th, tw, 3), 255, np.uint8))

    # its shadow on the coat's front, by each texel's place on the model
    z = np.load(res(c['raster']))
    X, Y, Z = z['x'].astype(float), z['y'].astype(float), z['z'].astype(float)
    S = Z.shape[0]
    s, t = X - c['middle'], Z - c['z']
    front = np.zeros((S, S), bool); front[0:660, 0:1300] = True
    with np.errstate(invalid='ignore'):
        near = front & (np.abs(s) < c['width']) & (np.abs(t) < c['height']) & (Y < -200)
    sh = c['shadow']
    a = np.zeros((S, S))
    _, d = bars(s[near], t[near] + sh['drop'], c)
    a[near] = sh['strength'] * np.clip(1 - np.maximum(d, 0) / sh['reach'], 0, 1) ** 2
    img = np.zeros((S, S, 4), np.uint8); img[..., 3] = to8(a * 255)
    write_png(os.path.join(out, 'buckle_shadow.png'), img)
    if c.get('preview'):
        ground = np.array([125, 20, 38.0])
        q = c.get('preview_stripe', '#FFFFFF')
        stripe = np.array([int(q[i:i + 2], 16) for i in (1, 3, 5)], float)
        Yc = np.abs((np.arange(th * 4) + 0.5) / 4 - th / 2) / c['scale']
        bg = np.where((Yc < 0.8)[:, None, None], stripe, ground) * np.ones((th * 4, tw * 4, 1))
        write_png(res(c['preview']), to8(np.where((sd4 < 0)[..., None], ramp(v4), bg * (1 - sh['strength'] * np.clip(1 - np.maximum(sd4, 0) / sh['reach'], 0, 1) ** 2)[..., None])))
    print('wrote %s: the buckle\'s brass, %d x %d px at %d,%d; its shadow on %d texels of the sash' % (out, tw, th, tx, ty, int((a > 0.02).sum())))

main(sys.argv[1])
