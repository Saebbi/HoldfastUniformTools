# SPDX-License-Identifier: GPL-3.0-or-later
"""A hat, or a whole uniform, out of the game's own files: its mesh on every LOD and where its textures are.

Read-only: the game's files carry no type trees, so these are borrowed from a .umod of your own (any uniform mod built
with the SDK; see holdfast_paths.py). It writes two files, for a script of yours that changes the hat or uniform, and for
unity/StockTextures.cs, which decodes the textures. unity/Get-StockUniform.ps1 runs both.

  stock_hat.json       the hat on each of the stock prefab's five LODs: the triangles skinned wholly to Head (on the static
                       far LOD, which has no bones, those textured from the skinned LOD0 hat's own islands and standing
                       above the collar), with their vertices, normals and tangents in the Head bone's own space (the stock
                       mesh's bind pose for Head) on the skinned LODs, in the prefab's space on the static one; texture
                       coordinates in the hat's tile (0..1); and the Head bone's bind-pose place in the prefab
                       (head_to_prefab, row-major 4 x 4)
  stock_textures.json  where the stock material's diffuse, normal, specular and occlusion atlases are in
                       resources.assets.resS (crunched DXT, which only Unity reads), and the hat's tile

With --body it writes only stock_textures.json, for the tile that holds most of the prefab's LOD0 mesh (its body: coat,
trousers, kit), and reads no hat.

With --uniform it writes the whole uniform instead of its hat:
  stock_body.json      every LOD's mesh as the game stores it, in the LOD's own space (the same LOD transform as the SDK's
                       example): vertices, normals, tangents, texture coordinates on the game's atlas, four bone weights and
                       indices a vertex (skinned LODs), the triangles, the bone names the game binds the LOD to (its
                       skinnedBonesString) and their bind poses; `hat` marks the triangles of the hat, found as above; the
                       body's tile and the hands' (part of a tile)
  stock_textures.json  the maps of the body's tile (diffuse, normal, specular, occlusion) and of the hands' part of theirs
                       (hands-diffuse, ...)

How the game's uniforms differ, all handled here:
  - Most (Uniform-British-*, ...) share one 8192 px character atlas in 4 x 4 tiles.
  - The American Revolution's (Uniform-ARBritish-ArmyLineInfantry-1) have maps of their own, the body's one tile whole,
    and their hands in a second material, the game's "Heads" atlas, whose bottom left quarter holds them: there each LOD's
    `hands` lists the triangles in that material, their texture coordinates are on that atlas (hands_tile is null,
    hands_crop their part of it), and the body's may run a tile over (the texture repeats: its mirrored halves).
  - Some have a side arm in the second material and the hands on their own atlas (Uniform-British-Cannoneer-2 and
    Uniform-British-Hussar-1, a sabre): with --other sabre that material's triangles and maps go by that name (each LOD's
    `sabre`, sabre_material, sabre-diffuse, ...).
  - Some have their buttons on another tile, a whole atlas too far right (Uniform-British-Surgeon-1; the texture repeats):
    they are brought back onto the atlas and that tile is named (stray_tile).
  - Some have their hat on a tile of its own (Uniform-British-Guard-1's bearskin: hat_tile).

Run it again after a game update: the atlases' places in resources.assets.resS move.

usage:
  python -I stock_hat.py <out folder> [--prefab <name>] [--body | --uniform [--other <name>]] [--prefix <text>]
                         [--game <Holdfast NaW_Data>] [--umod <a .umod of yours>]
    --prefab  the game's uniform prefab (default Uniform-British-FlagBearer-1)
    --prefix  put before the names of the files it writes, e.g. mymod_
"""
import json
import mmap
import os
import re
import struct
import sys

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holdfast_paths  # noqa: E402
import umod_reader as ur  # noqa: E402

args = sys.argv[1:]
if not args or args[0].startswith('--'):
    sys.exit(__doc__)
out_dir = args[0]


def opt(name, default):
    return args[args.index(name) + 1] if name in args else default


GAME = opt('--game', None) or holdfast_paths.game_data()
UMOD = opt('--umod', None) or holdfast_paths.own_umod()
PREFIX = opt('--prefix', '')  # before the names of the files it writes
PREFAB = opt('--prefab', 'Uniform-British-FlagBearer-1')
BODY = '--body' in args  # only the maps of the body's tile, no hat
UNIFORM = '--uniform' in args  # the whole uniform, its hat marked
OTHER = opt('--other', 'hands')  # what the uniform's second material is for, where it has one
if BODY and UNIFORM:
    sys.exit('give --body or --uniform, not both')
TILES = 4              # the character atlas is laid out in 4 x 4 tiles (2048 px of the 8192 px maps)
STATIC_ABOVE = 1.20     # on the static far LOD, the hat is what stands above this (m over the prefab's origin) in its tile

# ---------------------------------------------------------------- type trees from a .umod
pkg = ur.read_umod(UMOD)
_r, _blocks, _nodes, _rev = ur.read_bundle(pkg['bundle'])
_sf = ur.read_serialized(ur.extract_node(_r, _blocks, [n for n in _nodes if not n[3].endswith(('.resS', '.resource'))][0]))
TT = {}
for t in _sf['types']:
    if t['cid'] != 114 and t['nodes'] and t['cid'] not in TT:
        TT[t['cid']] = (t['nodes'], ur.children_of(t['nodes']))


class MR(ur.R):
    def cstr(self):
        end = self.d.find(b'\0', self.p)
        s = self.d[self.p:end].decode('utf-8', 'replace'); self.p = end + 1; return s


class OffDec(ur._Decoder):
    """umod_reader's decoder, but raw data and long arrays of numbers come back as where they are (off, len)."""
    def read(self, nodes, ch, i, r):
        n = nodes[i]
        if n['type'] == 'TypelessData':
            ln = r.i32(); off = r.p; r.p += ln
            if n['meta'] & 0x4000:
                r.align(4)
            return dict(off=off, len=ln)
        if ch[i] and nodes[ch[i][0]]['type'] == 'Array' and n['type'] != 'string':
            arr = ch[i][0]; elem = ch[arr][1]; et = nodes[elem]['type']
            if et in ur.PRIM and not ch[elem]:
                f, s = ur.PRIM[et]
                size = r.i32(); off = r.p; r.p += size * s
                if nodes[elem]['meta'] & 0x4000 or nodes[arr]['meta'] & 0x4000 or n['meta'] & 0x4000:
                    r.align(4)
                return dict(off=off, len=size, fmt=f)
        return super().read(nodes, ch, i, r)


class GameFile:
    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        self.m = mmap.mmap(self.f.fileno(), 0, access=mmap.ACCESS_READ)
        version = struct.unpack_from('>I', self.m, 8)[0]
        doff = struct.unpack_from('>Q', self.m, 0x20)[0] if version >= 22 else struct.unpack_from('>I', self.m, 12)[0]
        self.sf = ur.read_serialized(bytes(self.m[:doff]) + b'\0' * 16)
        self.byid = {o['pid']: o for o in self.sf['objs']}

    def decode(self, pid, offsets=False):
        o = self.byid[pid]
        nodes, ch = TT[o['cid']]
        rr = MR(self.m, self.sf['endian']); rr.p = o['start']
        return (OffDec([]) if offsets else ur._Decoder([])).read(nodes, ch, 0, rr)

    def raw(self, pid):
        o = self.byid[pid]
        return bytes(self.m[o['start']:o['start'] + o['size']])

    def external(self, file_id):
        return os.path.join(os.path.dirname(self.path), os.path.basename(self.sf['externals'][file_id - 1]))


def find_prefab(name):
    for fn in sorted(os.listdir(GAME)):
        if not re.match(r'sharedassets\d+\.assets$', fn):
            continue
        p = os.path.join(GAME, fn)
        with open(p, 'rb') as f:
            if name.encode() not in f.read():
                continue
        g = GameFile(p)
        for o in g.sf['objs']:
            if o['cid'] == 1 and g.decode(o['pid'])['m_Name'] == name:
                return g, o['pid']
    sys.exit('no GameObject %r in %s' % (name, GAME))


def quat(q):
    x, y, z, w = q['x'], q['y'], q['z'], q['w']
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def local_matrix(t):
    M = np.eye(4)
    s = t['m_LocalScale']; p = t['m_LocalPosition']
    M[:3, :3] = quat(t['m_LocalRotation']) @ np.diag([s['x'], s['y'], s['z']])
    M[:3, 3] = [p['x'], p['y'], p['z']]
    return M


def mesh_arrays(g, pid):
    mv = g.decode(pid, offsets=True)
    vd = mv['m_VertexData']; n = vd['m_VertexCount']; chans = vd['m_Channels']
    if vd['m_DataSize']['len']:
        buf = bytes(g.m[vd['m_DataSize']['off']:vd['m_DataSize']['off'] + vd['m_DataSize']['len']])
    else:
        sd = mv['m_StreamData']
        with open(os.path.join(os.path.dirname(g.path), os.path.basename(sd['path'])), 'rb') as f:
            f.seek(sd['offset']); buf = f.read(sd['size'])
    strides = {}
    for c in chans:
        if c['dimension'] & 15:
            strides[c['stream']] = max(strides.get(c['stream'], 0), c['offset'] + ur._VFMT[c['format']][1] * (c['dimension'] & 15))
    start, off = {}, 0
    for s in sorted(strides):   # streams follow each other, each 16-byte aligned
        start[s] = off
        off = (off + strides[s] * n + 15) & ~15
    ch = {}
    for ci, c in enumerate(chans):
        dim = c['dimension'] & 15
        if not dim:
            continue
        f, size = ur._VFMT[c['format']]
        a = np.frombuffer(buf, dtype=np.uint8, count=strides[c['stream']] * n, offset=start[c['stream']])
        rows = a.reshape(n, strides[c['stream']])[:, c['offset']:c['offset'] + size * dim]
        v = np.frombuffer(rows.tobytes(), dtype='<' + f).reshape(n, dim).astype(np.float64)
        scale = {2: 255.0, 3: 127.0, 4: 65535.0, 5: 32767.0}.get(c['format'])
        if scale and ci != 13:
            v = v / scale
        ch[ci] = v
    ib = mv['m_IndexBuffer']
    wide = mv['m_IndexFormat'] == 1
    idx = np.frombuffer(bytes(g.m[ib['off']:ib['off'] + ib['len']]), dtype='<u4' if wide else '<u2').astype(np.int64)
    tris = []
    for s in mv['m_SubMeshes']:
        if s['topology'] != 0:
            raise ValueError('submesh topology %d' % s['topology'])
        first = s['firstByte'] // (4 if wide else 2)
        tris.append(idx[first:first + s['indexCount']].reshape(-1, 3) + s['baseVertex'])
    bind = [np.array([[b['e%d%d' % (r, c)] for c in range(4)] for r in range(4)]) for b in mv['m_BindPose']]
    return ch, tris, bind


def renderer_bones(g, go):
    """The bone names the game binds a renderer to (ClientModelRenderer's skinnedBonesString)."""
    for c in go['m_Component']:
        cp = c['component']
        if cp['m_FileID'] or g.byid[cp['m_PathID']]['cid'] != 114:
            continue
        for s in re.findall(rb'[\x20-\x7e]{16,}', g.raw(cp['m_PathID'])):
            names = s.decode().split(',')
            if 'Head' in names:
                return names
    return None


def texture_info(g, pptr):
    tg = g if pptr['m_FileID'] == 0 else GameFile(g.external(pptr['m_FileID']))
    v = tg.decode(pptr['m_PathID'])
    sd = v['m_StreamData']
    if not sd['size']:
        raise ValueError('%s: image data inside the .assets, not streamed' % v['m_Name'])
    return dict(name=v['m_Name'], file=os.path.join(os.path.dirname(tg.path), os.path.basename(sd['path'])).replace('\\', '/'),
                offset=sd['offset'], size=sd['size'], width=v['m_Width'], height=v['m_Height'], format=v['m_TextureFormat'],
                mips=v['m_MipCount'], colorSpace=v['m_ColorSpace'], usage=v.get('m_LightmapFormat'))


# ---------------------------------------------------------------- the prefab
g, root_go = find_prefab(PREFAB)
print('%s in %s' % (PREFAB, os.path.basename(g.path)))
gos = {o['pid']: g.decode(o['pid']) for o in g.sf['objs'] if o['cid'] == 1}
# (RectTransforms, 224, only where the .umod has their type tree: sharedassets5 holds menus' besides the uniforms')
trs = {o['pid']: g.decode(o['pid']) for o in g.sf['objs'] if o['cid'] in (4, 224) and o['cid'] in TT}
root_tr = next(pid for pid, t in trs.items() if t['m_GameObject']['m_PathID'] == root_go)

_files = {}


def file_of(pptr):
    """The file an object of the prefab's refers to: the prefab's own, or another (the American Revolution's meshes)."""
    if pptr['m_FileID'] == 0:
        return g
    path = g.external(pptr['m_FileID'])
    if path not in _files:
        _files[path] = GameFile(path)
    return _files[path]


def base_map_width(material):
    """The width (px) of a material's diffuse map: the game's character atlases are 8192 px, in 2048 px tiles; the
    American Revolution's uniforms have maps of their own, 2048 px, a tile each."""
    mg = file_of(material)
    mat = mg.decode(material['m_PathID'])
    te = next(x['second'] for x in mat['m_SavedProperties']['m_TexEnvs'] if x['first'] == '_BaseMap')
    return texture_info(mg, te['m_Texture'])['width']


children = []
for chp in trs[root_tr]['m_Children']:
    t = trs[chp['m_PathID']]
    go = gos[t['m_GameObject']['m_PathID']]
    m_lod = re.search(r'LOD(\d)(?: \(\d+\))?$', go['m_Name'])   # the American Revolution's are "Uniform_1_LOD0 (1)"
    if m_lod:
        children.append((int(m_lod.group(1)), chp['m_PathID'], t, go))
children.sort(key=lambda c: c[:2])                   # the skinned LODs first: the static far LOD's submesh follows theirs

lods, material, hands_material, tile, stray_tile, head_to_prefab = [], None, None, None, None, None
for lod, _pid, t, go in children:
    comps = {g.byid[c['component']['m_PathID']]['cid']: g.decode(c['component']['m_PathID'])
             for c in go['m_Component'] if not c['component']['m_FileID'] and g.byid[c['component']['m_PathID']]['cid'] in (23, 33, 137)}
    skinned = 137 in comps
    rend = comps[137] if skinned else comps[23]
    mesh_pp = comps[137]['m_Mesh'] if skinned else comps[33]['m_Mesh']
    ch, tris, bind = mesh_arrays(file_of(mesh_pp), mesh_pp['m_PathID'])
    pos, nrm, tan, uv = ch[0], ch[1][:, :3], ch[2], ch[4].copy()
    mats = rend['m_Materials']
    bones, on = None, None
    if skinned:
        bones = renderer_bones(g, go)
        if bones is None or len(bones) != len(bind):
            sys.exit('%s: no bone list matching its %d bind poses' % (go['m_Name'], len(bind)))
        hb = bones.index('Head')
        head_w = (ch[12] * (ch[13].astype(int) == hb)).sum(1)
        on = head_w >= 0.99
    # the uniform's triangles: all of them in its one material; where the hands have a material of their own (the
    # American Revolution's uniforms: the uniform's maps and the game's "Heads_metallic"), the submesh holding the hat
    # (the most triangles wholly on Head) on the skinned LODs, and the submesh in their material on the static far LOD
    if len(mats) == 1:
        sub = None
    elif len(mats) != len(tris):
        sys.exit('%s: %d materials for %d submeshes' % (go['m_Name'], len(mats), len(tris)))
    elif BODY:
        sys.exit('%s: %d materials; expected one' % (go['m_Name'], len(mats)))
    elif skinned:
        sub = int(np.argmax([on[s].all(1).sum() for s in tris]))
    elif material in mats:
        sub = mats.index(material)
    else:
        sys.exit('%s: none of its materials is the skinned LODs\' hat\'s' % go['m_Name'])
    mat_pp = mats[0 if sub is None else sub]
    if material is None:
        material = mat_pp
        TILES = max(1, base_map_width(material) // 2048)
        print('the uniform\'s maps: %d x %d tiles of 2048 px%s' % (TILES, TILES, '' if sub is None else
              ' (submesh %d of %d, %d triangles; the others in other materials)' % (sub, len(tris), len(tris[sub]))))
    elif mat_pp != material:
        sys.exit('%s: another material' % go['m_Name'])
    allt = np.concatenate(tris) if sub is None else tris[sub]
    if TILES > 1 and skinned:                          # on the atlas: triangles a whole atlas off it come back (it repeats)
        off = np.floor(uv[allt][:, :, :2].mean(1))
        if off.any():
            shift = np.zeros((len(uv), 2))
            shift[allt.ravel()] = np.repeat(off, 3, axis=0)
            if (shift[allt] != off[:, None]).any():
                sys.exit('%s: triangles of different repeats of the atlas share vertices' % go['m_Name'])
            uv[:, :2] -= shift
    hands = None
    if UNIFORM and sub is not None:                    # the hands: the other submeshes, all in one other material
        others = [i for i in range(len(tris)) if i != sub]
        if any(mats[i] != mats[others[0]] for i in others) or (hands_material is not None and mats[others[0]] != hands_material):
            sys.exit('%s: its other submeshes are not all in the hands\' material' % go['m_Name'])
        hands_material = mats[others[0]]
        hands = np.concatenate([tris[i] for i in others])
    if BODY:
        if lod == 0:                                   # the body's tile: the one most of LOD0's vertices lie in
            tu = np.floor(uv[np.unique(allt)] * TILES - 1e-6).astype(int)
            tiles, count = np.unique(tu, axis=0, return_counts=True)
            tile = tuple(int(x) for x in tiles[count.argmax()])
            print('%s: %d vertices, in tiles %s' % (go['m_Name'], len(np.unique(allt)),
                  ', '.join('u %d v %d: %d' % (a[0], a[1], b) for a, b in zip(tiles, count))))
        continue
    if skinned:
        hat_rows = on[allt].all(1)
        hat = allt[hat_rows]
        M = bind[hb]                                   # mesh -> the Head bone's space
        if lod == 0:                                   # the Head bone's space -> the prefab's, in the bind pose
            head_to_prefab = local_matrix(t) @ np.linalg.inv(M)
        space = 'Head'
    else:
        P = local_matrix(t)                            # mesh -> the prefab's space
        hpos = pos @ P[:3, :3].T + P[:3, 3]
        hat_rows = (hpos[allt, 1] > STATIC_ABOVE).all(1)
        hat = allt[hat_rows]                           # cut to the hat's tile below, once the tile is known
        M = P
        space = 'prefab'
    # the hat's tile: one 2048 px tile of the atlas holds the whole hat on the skinned LODs
    tu = np.floor(uv[np.unique(hat)] * TILES - 1e-6).astype(int)
    if skinned:
        spans, many = np.unique(tu, axis=0, return_counts=True)
        if len(spans) > (2 if UNIFORM else 1):
            sys.exit('%s: the hat spans tiles %s' % (go['m_Name'], spans))
        most = tuple(int(x) for x in spans[many.argmax()])
        if tile is None:
            tile = most
        elif most != tile:
            sys.exit('%s: the hat is in another tile' % go['m_Name'])
        for sp in (tuple(int(x) for x in q) for q in spans):
            if sp != tile and stray_tile not in (None, sp):
                sys.exit('%s: the hat is on a third tile' % go['m_Name'])
            stray_tile = sp if sp != tile else stray_tile
    lods.append(dict(lod=lod, name=go['m_Name'], skinned=skinned, M=M, pos=pos, nrm=nrm, tan=tan, uv=uv, hat=hat, space=space,
                     allt=allt, hat_rows=hat_rows, hands=hands, weights=ch.get(12), indices=ch.get(13), bind=bind, bones=bones, local=local_matrix(t)))


def material_maps(material, tile):
    """The material's diffuse, normal, specular and occlusion maps, each cropped to the tile (jobs for
    StockTextures.Extract), and its settings."""
    mg = file_of(material)
    mat = mg.decode(material['m_PathID'])
    print('material %s' % mat['m_Name'])
    jobs = []
    for key, name in (('_BaseMap', 'diffuse'), ('_BumpMap', 'normal'), ('_SpecGlossMap', 'specular'), ('_OcclusionMap', 'occlusion')):
        te = next(x['second'] for x in mat['m_SavedProperties']['m_TexEnvs'] if x['first'] == key)
        if not te['m_Texture']['m_PathID']:
            continue
        ti = texture_info(mg, te['m_Texture'])
        tw, th = ti['width'] // TILES, ti['height'] // TILES
        jobs.append(dict(name=name, file=ti['file'], offset=ti['offset'], size=ti['size'], width=ti['width'], height=ti['height'],
                         format=ti['format'], mips=ti['mips'], cropX=tile[0] * tw, cropY=tile[1] * th, cropW=tw, cropH=th))
        print('  %s: %s %dx%d format %d, %d mips, colour space %s, usage %s -> tile %dx%d' % (
            key, ti['name'], ti['width'], ti['height'], ti['format'], ti['mips'], ti['colorSpace'], ti['usage'], tw, th))
    floats = {x['first']: x['second'] for x in mat['m_SavedProperties']['m_Floats']}
    settings = dict(name=mat['m_Name'], alphaClip=floats.get('_AlphaClip'), cutoff=floats.get('_Cutoff'), cull=floats.get('_Cull'),
                    smoothness=floats.get('_Smoothness'), bumpScale=floats.get('_BumpScale'), occlusion=floats.get('_OcclusionStrength'))
    print('  alpha clip %s, cutoff %s, cull %s, smoothness %s, bump scale %s, occlusion %s' % tuple(settings[k] for k in (
        'alphaClip', 'cutoff', 'cull', 'smoothness', 'bumpScale', 'occlusion')))
    return jobs, settings


if BODY:
    print('the body\'s tile: u %d/%d, v %d/%d' % (tile[0], TILES, tile[1], TILES))
    jobs, _ = material_maps(material, tile)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, PREFIX + 'stock_textures.json'), 'w') as f:
        json.dump(dict(textures=jobs), f, indent=1)
    print('wrote %s' % os.path.join(out_dir, PREFIX + 'stock_textures.json'))
    sys.exit(0)

lods.sort(key=lambda d: d['lod'])
print('the hat\'s tile: u %d/%d, v %d/%d' % (tile[0], TILES, tile[1], TILES))

def island_mask(uv, tris, size=512, grow=3):
    """Where the triangles lie on the tile (uv in tile units), as a size x size mask grown by `grow` texels."""
    mask = np.zeros((size, size), bool)
    P = uv * size
    for t in tris:
        (x0, y0), (x1, y1), (x2, y2) = P[t]
        lx, hx = int(max(0, np.floor(min(x0, x1, x2)))), int(min(size - 1, np.ceil(max(x0, x1, x2))))
        ly, hy = int(max(0, np.floor(min(y0, y1, y2)))), int(min(size - 1, np.ceil(max(y0, y1, y2))))
        if lx > hx or ly > hy:
            continue
        xs, ys = np.meshgrid(np.arange(lx, hx + 1) + 0.5, np.arange(ly, hy + 1) + 0.5)
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12:
            mask[int(np.clip(y0, 0, size - 1)), int(np.clip(x0, 0, size - 1))] = True
            continue
        a = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / den
        b = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / den
        mask[ly:hy + 1, lx:hx + 1] |= (a >= -0.02) & (b >= -0.02) & (1 - a - b >= -0.02)
    for _ in range(grow):
        m = mask.copy()
        m[1:] |= mask[:-1]; m[:-1] |= mask[1:]; m[:, 1:] |= mask[:, :-1]; m[:, :-1] |= mask[:, 1:]
        mask = m
    return mask


# the static far LOD shares the hat's tile with its collar and shoulders: its hat is what is textured from the skinned
# LOD0 hat's own islands (and stands above STATIC_ABOVE)
ref = lods[0]
assert ref['skinned'] and ref['lod'] == 0
islands = island_mask(ref['uv'] * TILES - np.array(tile), ref['hat'])


def static_hat_rows(d, tile=tile):                     # the hat's tile, which is not always the body's
    """On the static far LOD: which of the triangles standing above STATIC_ABOVE are textured from the hat's islands."""
    uvl = d['uv'] * TILES - np.array(tile)
    px = np.clip((uvl * islands.shape[0]).astype(int), 0, islands.shape[0] - 1)
    inside = islands[px[:, 1], px[:, 0]] & (uvl >= 0).all(1) & (uvl <= 1).all(1)
    cen = np.clip((uvl[d['allt']].mean(1) * islands.shape[0]).astype(int), 0, islands.shape[0] - 1)
    return d['hat_rows'] & inside[d['allt']].all(1) & islands[cen[:, 1], cen[:, 0]]


if UNIFORM:
    # the whole uniform: every LOD as stored, its hat marked; the body's tile is the hat's (checked), the hands' is the
    # other tile most of LOD0's vertices lie in, and of it the part (a quarter, half or the whole tile) their texture
    # coordinates fall in; hands in a material of their own have that material's maps for their tile
    second = ref['hands'] is not None                  # a second material: the hands', or another part's (OTHER)
    own_hands = second and OTHER == 'hands'
    tu0 = np.floor(ref['uv'][np.unique(ref['allt'])] * TILES - 1e-6).astype(int)
    tiles0, count0 = np.unique(tu0, axis=0, return_counts=True)
    hat_tile = tile
    tile = tuple(int(x) for x in tiles0[count0.argmax()])
    if hat_tile != tile:                               # the guard's bearskin: not on the body's tile
        print('the hat is on a tile of its own: u %d v %d' % hat_tile)
    if own_hands:
        hands_tile = None
        hl = ref['uv'][np.unique(ref['hands'])]
    else:
        others = [(int(c), tuple(int(x) for x in tl)) for tl, c in zip(tiles0, count0) if tuple(tl) not in (tile, hat_tile, stray_tile)]
        hands_tile = max(others)[1]
        on_hands = (np.floor(ref['uv'] * TILES - 1e-6).astype(int) == np.array(hands_tile)).all(1)
        hl = ref['uv'][on_hands] * TILES - np.array(hands_tile)
    part = 0.25 if (hl <= 0.25).all() else 0.5 if (hl <= 0.5).all() else 1.0
    if (hl < 0).any():
        sys.exit('the hands\' texture coordinates run off their tile')
    hands_crop = [0.0, 0.0, part, part]
    print('the body\'s tile: u %d v %d; the hands\': %s, its part u 0..%g v 0..%g; %s' % (
        tile[0], tile[1], 'in a material of their own' if own_hands else 'u %d v %d' % hands_tile, part, part,
        ', '.join('u %d v %d: %d vertices' % (tl[0], tl[1], c) for c, tl in [(c, tuple(t_)) for t_, c in zip(tiles0, count0)])))
    body = dict(prefab=PREFAB, source=os.path.basename(g.path), tiles=TILES, body_tile=list(tile),
                hands_tile=None if own_hands else list(hands_tile), hands_crop=hands_crop, lods=[])
    if hat_tile != tile:
        body['hat_tile'] = list(hat_tile)
    if second and not own_hands:
        body['other'] = OTHER
    if stray_tile:
        body['stray_tile'] = list(stray_tile)
        print('a part of it on the tile u %d v %d' % stray_tile)
    for d in lods:
        rows = d['hat_rows'] if d['skinned'] else static_hat_rows(d)
        n = len(d['pos'])
        L = dict(lod=d['lod'], name=d['name'], skinned=d['skinned'], local=[round(float(x), 7) for x in d['local'].ravel()],
                 v=[round(float(x), 6) for x in d['pos'].ravel()], n=[round(float(x), 5) for x in d['nrm'].ravel()],
                 t=[round(float(x), 5) for x in d['tan'][:, :4].ravel()], uv=[round(float(x), 7) for x in d['uv'][:, :2].ravel()],
                 tris=[int(x) for x in d['allt'].ravel()], hat=[int(i) for i in np.nonzero(rows)[0]])
        if d['skinned']:
            w, bi = d['weights'], d['indices'].astype(int)
            if w.shape != (n, 4) or bi.shape != (n, 4):
                sys.exit('%s: expected four bone weights a vertex' % d['name'])
            L.update(bones=d['bones'], bindposes=[[round(float(x), 7) for x in b.ravel()] for b in d['bind']],
                     w=[round(float(x), 5) for x in w.ravel()], bi=[int(x) for x in bi.ravel()])
        if second:
            L[OTHER] = [int(x) for x in d['hands'].ravel()] if d['hands'] is not None else []
        body['lods'].append(L)
        print('LOD%d (%s): %d vertices, %d triangles, of them %d the hat%s%s' % (
            d['lod'], 'skinned' if d['skinned'] else 'static', n, len(d['allt']), int(rows.sum()),
            ', %d bones' % len(d['bones']) if d['skinned'] else '', '; the %s\'s %d' % (OTHER, len(L[OTHER]) // 3) if second else ''))
    jobs, body['material'] = material_maps(material, tile)
    ojobs = []
    if second and not own_hands:
        hjobs, _ = material_maps(material, hands_tile)
        TILES = max(1, base_map_width(hands_material) // 2048)
        ojobs, body[OTHER + '_material'] = material_maps(hands_material, (0, 0))
        for j in ojobs:
            j['name'] = OTHER + '-' + j['name']
    elif own_hands:
        TILES = max(1, base_map_width(hands_material) // 2048)
        hjobs, body['hands_material'] = material_maps(hands_material, (0, 0))
    else:
        hjobs, _ = material_maps(material, hands_tile)
    for j in hjobs:
        j['name'] = 'hands-' + j['name']
        j['cropW'] = int(round(j['cropW'] * part)); j['cropH'] = int(round(j['cropH'] * part))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, PREFIX + 'stock_body.json'), 'w') as f:
        json.dump(body, f, separators=(',', ':'))
    with open(os.path.join(out_dir, PREFIX + 'stock_textures.json'), 'w') as f:
        json.dump(dict(textures=jobs + hjobs + ojobs), f, indent=1)
    print('wrote %s and %s' % (os.path.join(out_dir, PREFIX + 'stock_body.json'), os.path.join(out_dir, PREFIX + 'stock_textures.json')))
    sys.exit(0)

out = dict(prefab=PREFAB, source=os.path.basename(g.path), tile=list(tile), tiles=TILES,
           head_to_prefab=[round(float(x), 6) for x in head_to_prefab.ravel()], lods=[])
print('the Head bone in the prefab (bind pose): at %s, scale %.4f' % (np.round(head_to_prefab[:3, 3], 4), np.linalg.norm(head_to_prefab[:3, 0])))
for d in lods:
    hat = d['hat']
    if not d['skinned']:
        uvl = d['uv'] * TILES - np.array(tile)
        px = np.clip((uvl * islands.shape[0]).astype(int), 0, islands.shape[0] - 1)
        inside = islands[px[:, 1], px[:, 0]] & (uvl >= 0).all(1) & (uvl <= 1).all(1)
        cen = np.clip((uvl[hat].mean(1) * islands.shape[0]).astype(int), 0, islands.shape[0] - 1)
        ok = inside[hat].all(1) & islands[cen[:, 1], cen[:, 0]]
        print('LOD%d (static): %d of %d triangles above %.2f m are textured from the hat\'s islands' % (d['lod'], ok.sum(), len(hat), STATIC_ABOVE))
        hat = hat[ok]
    used = np.unique(hat)
    remap = -np.ones(len(d['pos']), int); remap[used] = np.arange(len(used))
    M = d['M']
    R3 = M[:3, :3]
    p = d['pos'][used] @ R3.T + M[:3, 3]
    # normals: the inverse transpose (the static LOD is scaled), then normalised; tangents: the linear part, normalised
    n = d['nrm'][used] @ np.linalg.inv(R3)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    tg = d['tan'][used, :3] @ R3.T
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-12
    w = np.sign(d['tan'][used, 3]); w[w == 0] = 1
    if np.linalg.det(R3) < 0:
        w = -w
    uv = d['uv'][used] * TILES - np.array(tile)
    lo, hi = p.min(0), p.max(0)
    print('LOD%d (%s): %d triangles, %d vertices, in %s space %s .. %s; uv %s .. %s' % (
        d['lod'], 'skinned' if d['skinned'] else 'static', len(hat), len(used), d['space'], np.round(lo, 3), np.round(hi, 3),
        np.round(uv.min(0), 3), np.round(uv.max(0), 3)))
    out['lods'].append(dict(lod=d['lod'], skinned=d['skinned'], space=d['space'],
                            v=[round(float(x), 6) for x in p.ravel()], n=[round(float(x), 5) for x in n.ravel()],
                            t=[round(float(x), 5) for x in np.column_stack([tg, w]).ravel()],
                            uv=[round(float(x), 6) for x in uv.ravel()], tris=[int(x) for x in remap[hat].ravel()]))

jobs, out['material'] = material_maps(material, tile)

os.makedirs(out_dir, exist_ok=True)
with open(os.path.join(out_dir, PREFIX + 'stock_hat.json'), 'w') as f:
    json.dump(out, f, separators=(',', ':'))
with open(os.path.join(out_dir, PREFIX + 'stock_textures.json'), 'w') as f:
    json.dump(dict(textures=jobs), f, indent=1)
print('wrote %s and %s' % (os.path.join(out_dir, PREFIX + 'stock_hat.json'), os.path.join(out_dir, PREFIX + 'stock_textures.json')))
