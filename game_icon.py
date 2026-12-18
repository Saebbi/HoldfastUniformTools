# SPDX-License-Identifier: GPL-3.0-or-later
"""One of the game's own player icons (the class logos of its spawn menu and scoreboard: Grenadier, Guard, Surgeon, ...).

Read-only: finds the Sprite of that name in the game's resources.assets, reads its part of the sheet it is on
(HoldfastPlayerIcons, DXT5) out of the streamed image data, and writes it as a PNG, upright. The game's files carry no type
trees: they are borrowed from a .umod of your own, as stock_hat.py does.

  python -I game_icon.py Grenadier grenadier.png [--game <Holdfast NaW_Data>] [--umod <a .umod of yours>]
Run it again after a game update that changes the icon.
"""
import mmap
import os
import struct
import sys

import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import holdfast_paths  # noqa: E402
import umod_reader as ur  # noqa: E402
from png_io import write_png  # noqa: E402

args = sys.argv[1:]
if len(args) < 2 or args[0].startswith('--'):
    sys.exit(__doc__)


def opt(name, default):
    return args[args.index(name) + 1] if name in args else default


GAME = opt('--game', None) or holdfast_paths.game_data()
UMOD = opt('--umod', None) or holdfast_paths.own_umod()
SPRITE, TEXTURE, DXT5 = 213, 28, 12


class MR(ur.R):
    def cstr(self):
        end = self.d.find(b'\0', self.p)
        s = self.d[self.p:end].decode('utf-8', 'replace'); self.p = end + 1; return s


def type_trees():
    r, blocks, nodes, _ = ur.read_bundle(ur.read_umod(UMOD)['bundle'])
    sf = ur.read_serialized(ur.extract_node(r, blocks, [n for n in nodes if not n[3].endswith(('.resS', '.resource'))][0]))
    return {t['cid']: (t['nodes'], ur.children_of(t['nodes'])) for t in sf['types'] if t['cid'] in (SPRITE, TEXTURE) and t['nodes']}


def dxt5(data, w, h):
    """DXT5 blocks to RGBA rows, in the order they are stored."""
    b = np.frombuffer(data, np.uint8).reshape(-1, 16)
    a0, a1 = b[:, 0].astype(int), b[:, 1].astype(int)
    bits = np.zeros(len(b), np.uint64)
    for i in range(6):
        bits |= b[:, 2 + i].astype(np.uint64) << np.uint64(8 * i)
    A = np.zeros((len(b), 8), int)
    A[:, 0], A[:, 1] = a0, a1
    for i in range(1, 7):
        seven = ((7 - i) * a0 + i * a1) // 7
        five = ((5 - i) * a0 + i * a1) // 5 if i < 5 else np.full(len(b), 0 if i == 5 else 255)
        A[:, i + 1] = np.where(a0 > a1, seven, five)
    c = b[:, 8:12].copy().view('<u2').astype(int)
    C = np.zeros((len(b), 4, 3), int)
    for k in (0, 1):
        C[:, k] = np.stack([(c[:, k] >> 11) * 255 // 31, (c[:, k] >> 5 & 63) * 255 // 63, (c[:, k] & 31) * 255 // 31], 1)
    C[:, 2], C[:, 3] = (2 * C[:, 0] + C[:, 1]) // 3, (C[:, 0] + 2 * C[:, 1]) // 3
    ci = b[:, 12:16].copy().view('<u4')[:, 0]
    row = np.arange(len(b))
    out = np.zeros((len(b), 16, 4), np.uint8)
    for i in range(16):
        out[:, i, :3] = C[row, ci >> np.uint32(2 * i) & np.uint32(3)]
        out[:, i, 3] = A[row, (bits >> np.uint64(3 * i) & np.uint64(7)).astype(int)]
    return out.reshape(h // 4, w // 4, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)


def main():
    name, path = args[0], args[1]
    tt = type_trees()
    if SPRITE not in tt or TEXTURE not in tt:
        sys.exit('%s has no type trees for sprites and textures; give --umod another' % UMOD)
    assets = os.path.join(GAME, 'resources.assets')
    with open(assets, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        sf = ur.read_serialized(bytes(m[:struct.unpack_from('>Q', m, 0x20)[0]]) + b'\0' * 16)

        def decode(o):
            rr = MR(m, sf['endian']); rr.p = o['start']
            return ur._Decoder([]).read(*tt[o['cid']], 0, rr)
        n = struct.pack('<i', len(name)) + name.encode()
        found = [o for o in sf['objs'] if o['cid'] == SPRITE and m[o['start']:o['start'] + len(n)] == n]
        if len(found) != 1:
            sys.exit('%d sprites named %r in %s' % (len(found), name, assets))
        rd = decode(found[0])['m_RD']
        if rd['texture']['m_FileID']:
            sys.exit('the icon is on a sheet in another file')
        t = decode(next(o for o in sf['objs'] if o['pid'] == rd['texture']['m_PathID']))
    w, h, sd = t['m_Width'], t['m_Height'], t['m_StreamData']
    if t['m_TextureFormat'] != DXT5 or not sd['size']:
        sys.exit('%s: expected streamed DXT5, got format %d' % (t['m_Name'], t['m_TextureFormat']))
    with open(os.path.join(GAME, os.path.basename(sd['path'])), 'rb') as f:
        f.seek(sd['offset'])
        sheet = dxt5(f.read(w * h), w, h)                             # bottom row first
    r = {k: int(round(v)) for k, v in rd['textureRect'].items()}
    icon = sheet[r['y']:r['y'] + r['height'], r['x']:r['x'] + r['width']][::-1]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    write_png(path, icon)
    print('%s on %s (%d x %d): %d x %d px -> %s' % (name, t['m_Name'], w, h, r['width'], r['height'], path))


if __name__ == '__main__':
    main()
