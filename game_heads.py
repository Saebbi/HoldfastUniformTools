# SPDX-License-Identifier: GPL-3.0-or-later
"""How a hat sits on the game's own heads: the gap all round its lower edge on each of them, and a check picture.

The game fits no hat to any head and a uniform can't change with the head, so one hat serves all 29. The SDK's example
heads are 0.5-0.8 cm bigger round the sides and back, so a hat fitted to them, or to the shako's base ring, stands off in
game. This measures the real ones.

Read-only: the heads' LOD0 meshes are read out of the game's sharedassets7 for measuring only. They are brought into the
uniform's mesh space by inv(uniform's bind pose of Head) x (head's bind pose of Head). A head's skin is its largest connected
piece (face and scalp, short hair painted on); long hair, beards and spectacles are pieces of their own, drawn brown in the
picture and left out of the gaps.

usage:
  python -I umod_uniform.py <your .umod> "Uniform-British-Sapper 1" <folder>       (the built uniform's meshes)
  python -I game_heads.py <folder>/stock_body.json <hat's material> [<out.png>] [--front-left|--side|--back]
  python -I game_heads.py <folder>/stock_body.json [--head 5]
      without a hat's material: the heads' own radii (mm) at heights over the shako's lowest point, for the middle and the
      broadest of them, and with --head for that one
"""
import json
import os
import re
import struct
import sys

import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from png_io import write_png  # noqa: E402

ARGS = sys.argv[1:]
HEAD = None                        # --head: one head to print by itself
if '--head' in ARGS[:-1]:
    HEAD = int(ARGS.pop(ARGS.index('--head') + 1))
ARGS = [a for a in ARGS if not a.startswith('--')]
if not ARGS:
    sys.exit(__doc__)
RING_Y, RING_Z = 0.0446, 0.565     # the SDK example's shako: its base ring's middle, its lowest point
VIEWS = {'front': (0, -1.3, .60), 'front-left': (-.75, -1.05, .68), 'side': (-1.3, .02, .64), 'back': (-.35, 1.25, .70)}
LOOK_AT, FOV = np.array([0, .03, .64]), 21

# the game's files are read as stock_hat.py reads them: its definitions, up to where it opens its prefab
_src = open(os.path.join(HERE, 'stock_hat.py'), encoding='utf-8').read().split('# ---------------------------------------------------------------- the prefab')[0]
_argv, sys.argv = sys.argv, ['stock_hat.py', '-']
_sh = {'__file__': os.path.join(HERE, 'stock_hat.py'), '__name__': 'stock_hat'}
exec(compile(_src, 'stock_hat.py', 'exec'), _sh)
sys.argv = _argv


def pieces(V, T):
    """Each triangle's connected piece (joined through vertices at the same place)."""
    _, at = np.unique(np.round(V, 5), axis=0, return_inverse=True)
    e = at.ravel()[T]
    lab = np.arange(e.max() + 1)
    while True:
        m, new = lab[e].min(1), lab.copy()
        for k in range(3):
            np.minimum.at(new, e[:, k], m)
        new = new[new]
        if (new == lab).all():
            return lab[e[:, 0]]
        lab = new


def game_heads(bind_head):
    """{number: (vertices, triangles, which triangles are skin)} in the uniform's mesh space."""
    g = _sh['GameFile'](os.path.join(_sh['GAME'], 'sharedassets7.assets'))
    out = {}
    for o in g.sf['objs']:
        if o['cid'] != 43:
            continue
        b = g.raw(o['pid'])
        n = struct.unpack_from('<i', b, 0)[0]
        m = re.match(r'Head_(\d+)_(?:LOD0_)?LOD0$', b[4:4 + n].decode('utf8', 'replace'))
        if not m or int(m.group(1)) in out:              # (Head_34 is there twice)
            continue
        ch, tris, bind = _sh['mesh_arrays'](g, o['pid'])
        head = int(np.argmax(np.bincount(ch[13].astype(int).ravel(), weights=ch[12].ravel(), minlength=len(bind))))
        M = np.linalg.inv(bind_head) @ bind[head]
        V, T = ch[0] @ M[:3, :3].T + M[:3, 3], np.concatenate(tris)
        lab = pieces(V, T)
        area = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
        out[int(m.group(1))] = (V, T, lab == np.argmax(np.bincount(lab, weights=area)))
    return dict(sorted(out.items()))


def radii(V, T, zs, degs):
    """The farthest the mesh stands from the ring's middle at each height (over RING_Z) and angle (0 the front, 90 his
    left, 180 the back); nan where it isn't."""
    P, R = V[T], np.full((len(zs), len(degs)), np.nan)
    for i, z in enumerate(zs):
        d = P[:, :, 2] - z - RING_Z
        m = (d.min(1) < 0) & (d.max(1) >= 0)
        if not m.any():
            continue
        Q, d = P[m][:, :, :2] - [0, RING_Y], d[m]
        ends = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            cut = (d[:, a] < 0) != (d[:, b] < 0)
            t = np.where(cut, d[:, a] / np.where(cut, d[:, a] - d[:, b], 1), np.nan)
            ends.append(Q[:, a] + (Q[:, b] - Q[:, a]) * t[:, None])
        S = np.stack(ends, 1)
        order = np.argsort(np.isnan(S[:, :, 0]), axis=1, kind='stable')          # the two sides that are cut first
        p, q = (S[np.arange(len(S)), order[:, k]] for k in (0, 1))
        for j, deg in enumerate(np.radians(degs)):
            u = np.array([-np.sin(deg), -np.cos(deg)])
            cp, cq = p[:, 0] * u[1] - p[:, 1] * u[0], q[:, 0] * u[1] - q[:, 1] * u[0]
            c = (cp < 0) != (cq < 0)
            if c.any():
                t = cp[c] / (cp[c] - cq[c])
                r = (p[c] + (q[c] - p[c]) * t[:, None]) @ u
                if r.max() > 0:
                    R[i, j] = r.max()
    return R


def render(parts, eye, N):
    """A quick shaded picture by sampling the triangles: parts (vertices, triangles, colour)."""
    eye = np.array(eye, float)
    f = LOOK_AT - eye
    f /= np.linalg.norm(f)
    left = np.cross(f, [0, 0, 1.])
    left /= np.linalg.norm(left)
    up, light = np.cross(left, f), np.array([.35, -.75, .6]) / np.linalg.norm([.35, -.75, .6])
    foc = N / 2 / np.tan(np.radians(FOV) / 2)
    img, depth = np.full((N * N, 3), .83), np.full(N * N, 1e9)
    for V, T, colour in parts:
        fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        vn = np.zeros_like(V)
        for k in range(3):
            np.add.at(vn, T[:, k], fn)
        dist = np.linalg.norm(V[T].mean(1) - eye, axis=1)
        n = np.ceil(np.linalg.norm(fn, axis=1) * (foc / dist) ** 2 * 3 + 4).astype(int)
        I, rng = np.repeat(np.arange(len(T)), n), np.random.default_rng(1)
        w = rng.random((len(I), 2))
        over = w.sum(1) > 1
        w[over] = 1 - w[over]
        w = np.column_stack([1 - w.sum(1), w])
        q = np.einsum('ij,ijk->ik', w, V[T[I]]) - eye
        nn = np.einsum('ij,ijk->ik', w, vn[T[I]])
        nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-20
        nn[(nn * q).sum(1) > 0] *= -1
        shade = .35 + .65 * np.clip(nn @ light, 0, 1) + .25 * np.clip(1 + (nn * q).sum(1) / np.linalg.norm(q, axis=1), 0, 1) ** 3
        d = q @ f
        x, y = (q @ left / d * foc + N / 2).astype(int), (N / 2 - q @ up / d * foc).astype(int)
        ok = (x >= 0) & (x < N) & (y >= 0) & (y < N)
        px, d, shade = (y * N + x)[ok], d[ok], shade[ok]
        o = np.argsort(-d)
        near, tone = np.full(N * N, 1e9), np.zeros(N * N)
        near[px[o]], tone[px[o]] = d[o], shade[o]
        win = near < depth
        depth[win] = near[win]
        img[win] = np.array(colour) * tone[win][:, None]
    return (np.clip(img, 0, 1) * 255).astype(np.uint8).reshape(N, N, 3)


body = json.load(open(ARGS[0], encoding='utf-8'))
L = next(x for x in body['lods'] if x['lod'] == 0)
heads = game_heads(np.array(L['bindposes'][L['bones'].index('Head')]).reshape(4, 4))
degs = np.arange(0, 360, 15)
zs = np.arange(-.02, .10, .0025)
skin = {k: radii(V, T[s], zs, degs) for k, (V, T, s) in heads.items()}
if len(ARGS) < 2:
    both = {k: np.fmax(r, r[:, (-np.arange(len(degs))) % len(degs)])[:, :13] for k, r in skin.items()}
    allr = np.stack(list(both.values()))
    if HEAD is not None and HEAD not in both:
        sys.exit('no Head_%d; there are %s' % (HEAD, ', '.join(map(str, both))))
    one = [('Head_%d' % HEAD, both[HEAD])] if HEAD is not None else []
    for name, r in one + [('the middle head', np.nanmedian(allr, 0)), ('the broadest', np.nanmax(allr, 0))]:
        print('%s: mm from the ring\'s middle, every 15 degrees from the front to the back' % name)
        for i in range(len(zs))[::-3]:
            print('%6.1f ' % (zs[i] * 1000) + ' '.join('%4.0f' % (x * 1000) for x in r[i]))
    sys.exit()
V = np.array(L['v'], float).reshape(-1, 3)
names = [m['name'] if isinstance(m, dict) else m for m in body['materials']]
sub = [i for i, m in enumerate(L['mats']) if names[m] == ARGS[1]]
if not sub:
    sys.exit('no %s among %s' % (ARGS[1], names))
T = np.concatenate([np.array(L['tris'][i]).reshape(-1, 3) for i in sub])
T = T[V[T][:, :, 2].min(1) > RING_Z - .03]               # the hat only, not what else is in its material
hat = radii(V, T, zs, degs)
# the edge: the lowest height from which the hat goes up, not out (the lining of a cocked hat, which lies across its foot,
# is met lower down and nearer the middle)
first = [np.nonzero(np.abs(np.diff(hat[:, j])) < .004)[0][0] for j in range(len(degs))]
for j, i in enumerate(first):
    hat[:i, j] = np.nan
print('%s on %s: the lower edge %s mm over the shako\'s lowest point' % (ARGS[1], body.get('prefab', ''), ' '.join('%.0f' % (zs[i] * 1000) for i in first[:13])))
print('the gap (mm) from each head\'s skin to the edge, every 30 degrees from the front (90 his left); + the hat outside')
for k, r in skin.items():
    gap = np.array([hat[i, j] - r[i, j] for j, i in enumerate(first)]) * 1000
    out = np.where(r > hat, r - hat, 0) * 1000
    reach = max([0] + [(zs[i] - zs[first[j]]) * 1000 for i, j in zip(*np.nonzero(out > 0))])
    print('Head_%-3d %5.1f on average |' % (k, np.nanmean(gap)), ' '.join('%4.0f' % x for x in gap[::2]),
          '| skin through it by %.0f mm at most, up to %.0f mm over the edge' % (out.max(), reach))
if len(ARGS) > 2:
    N, cols = 190, 10
    eye = next((VIEWS[v] for v in VIEWS if '--' + v in sys.argv), VIEWS['front-left'])
    ims = [render([(hv, ht[hs], (.85, .6, .5)), (hv, ht[~hs], (.45, .28, .15)), (V, T, (.30, .29, .32))], eye, N) for hv, ht, hs in heads.values()]
    ims += [np.full((N, N, 3), 211, np.uint8)] * (-len(ims) % cols)
    write_png(ARGS[2], np.concatenate([np.concatenate(ims[i:i + cols], 1) for i in range(0, len(ims), cols)], 0))
    print('wrote', ARGS[2])
