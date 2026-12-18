# SPDX-License-Identifier: GPL-3.0-or-later
"""One uniform out of a .umod, whole: your own built mod's, to measure what the game will get, or another's.

Use another modder's uniform only with their permission.

Read-only: parses the package (umod_reader.py; nothing in it is run) and writes to the out folder
  stock_body.json      every LOD's mesh as stock_hat.py --uniform writes the game's: vertices, normals, tangents, texture
                       coordinates, four bone weights and indices a vertex, bone names (the renderer's skinnedBonesString)
                       and bind poses; tris: a list of triangles a submesh, mats: their materials (indices into
                       `materials`)
  stock_textures.json  where each material's maps are in bundle.resS (written beside it): the jobs for
                       unity/StockTextures.cs, which decodes them (unity/Get-StockUniform.ps1 -Umod runs both)
  sprite-*.png         the definition's spawn-menu pictures

usage: python -I umod_uniform.py <file.umod> <prefab name> <out folder> [--prefix <text>]
  --prefix  put before the names of the two .json files, e.g. mymod_
"""
import json
import os
import re
import struct
import sys

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import umod_reader as ur  # noqa: E402
from png_io import write_png  # noqa: E402

args, PREFIX = sys.argv[1:], ''
if '--prefix' in args[:-1]:
    i = args.index('--prefix')
    PREFIX = args[i + 1]
    del args[i:i + 2]
if len(args) != 3:
    sys.exit(__doc__)
SRC, PREFAB, OUT = args
pkg = ur.read_umod(SRC)
r, blocks, nodes, _ = ur.read_bundle(pkg['bundle'])
data = ur.extract_node(r, blocks, [n for n in nodes if not n[3].endswith(('.resS', '.resource'))][0])
res = ur.extract_node(r, blocks, [n for n in nodes if n[3].endswith('.resS')][0])
sf = ur.read_serialized(data)
byid = {o['pid']: o for o in sf['objs']}
TREES = {}


class OffDec(ur._Decoder):
    """umod_reader's decoder, but raw data and arrays of numbers come back as where they are (off, len)."""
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
                size = r.i32(); off = r.p; r.p += size * ur.PRIM[et][1]
                if nodes[elem]['meta'] & 0x4000 or nodes[arr]['meta'] & 0x4000 or n['meta'] & 0x4000:
                    r.align(4)
                return dict(off=off, len=size)
        return super().read(nodes, ch, i, r)


def decode(pid, offsets=False):
    o = byid[pid]
    if o['tid'] not in TREES:
        TREES[o['tid']] = (sf['types'][o['tid']]['nodes'], ur.children_of(sf['types'][o['tid']]['nodes']))
    nd, ch = TREES[o['tid']]
    rr = ur.R(data, sf['endian']); rr.p = o['start']
    return (OffDec if offsets else ur._Decoder)(sf['reftypes']).read(nd, ch, 0, rr)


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


def mesh_arrays(pid):
    mv = decode(pid, True)
    if mv['m_MeshCompression']:
        sys.exit('%s is a compressed mesh' % mv['m_Name'])
    vd = mv['m_VertexData']; n = vd['m_VertexCount']
    if vd['m_DataSize']['len']:
        buf = data[vd['m_DataSize']['off']:vd['m_DataSize']['off'] + vd['m_DataSize']['len']]
    else:
        sd = mv['m_StreamData']; buf = res[sd['offset']:sd['offset'] + sd['size']]
    strides = {}
    for c in vd['m_Channels']:
        if c['dimension'] & 15:
            strides[c['stream']] = max(strides.get(c['stream'], 0), c['offset'] + ur._VFMT[c['format']][1] * (c['dimension'] & 15))
    start, off = {}, 0
    for s in sorted(strides):
        start[s] = off; off = (off + strides[s] * n + 15) & ~15
    ch = {}
    for ci, c in enumerate(vd['m_Channels']):
        dim = c['dimension'] & 15
        if not dim:
            continue
        f, size = ur._VFMT[c['format']]
        a = np.frombuffer(buf, np.uint8, strides[c['stream']] * n, start[c['stream']]).reshape(n, -1)
        v = np.frombuffer(a[:, c['offset']:c['offset'] + size * dim].tobytes(), '<' + f).reshape(n, dim).astype(float)
        scale = {2: 255.0, 3: 127.0, 4: 65535.0, 5: 32767.0}.get(c['format'])
        ch[ci] = v / scale if scale and ci != 13 else v
    ib = mv['m_IndexBuffer']; wide = mv['m_IndexFormat'] == 1
    idx = np.frombuffer(data[ib['off']:ib['off'] + ib['len']], '<u4' if wide else '<u2').astype(int)
    tris = []
    for s in mv['m_SubMeshes']:
        first = s['firstByte'] // (4 if wide else 2)
        tris.append(idx[first:first + s['indexCount']].reshape(-1, 3) + s['baseVertex'])
    bind = [np.array([[b['e%d%d' % (a, c)] for c in range(4)] for a in range(4)]) for b in mv['m_BindPose']]
    return mv['m_Name'], ch, tris, bind


def bone_string(behaviours):
    """skinnedBonesString of a renderer's ClientModelRendererModOverload, out of the stand-in uMod exports it as."""
    for v in behaviours:
        if 'ClientModelRendererModOverload' not in str(v.get('typeReference', '')):
            continue
        rid = next(m['memberLink']['rid'] for m in v['instance']['instanceMembers'] if m['memberName'] == 'skinnedBonesString')
        return next(x['data']['value'] for x in v['references']['RefIds'] if x['rid'] == rid)
    return ''


os.makedirs(OUT, exist_ok=True)
root = next(p for p, o in byid.items() if o['cid'] == 1 and decode(p)['m_Name'] == PREFAB)
comps = lambda go: [(byid[c['component']['m_PathID']]['cid'], decode(c['component']['m_PathID'])) for c in go['m_Component']]
rt = next(v for c, v in comps(decode(root)) if c == 4)
materials, lods = [], []
for ch_ in rt['m_Children']:
    t = decode(ch_['m_PathID']); go = decode(t['m_GameObject']['m_PathID'])
    lod = int(re.search(r'LOD(\d)', go['m_Name']).group(1))
    cs = comps(go)
    rend = next(v for c, v in cs if c in (137, 23)); skinned = any(c == 137 for c, _ in cs)
    mp = rend['m_Mesh'] if skinned else next(v for c, v in cs if c == 33)['m_Mesh']
    bones = bone_string(v for c, v in cs if c == 114)
    name, a, tris, bind = mesh_arrays(mp['m_PathID'])
    mats = []
    for m in rend['m_Materials']:
        if m['m_PathID'] not in materials:
            materials.append(m['m_PathID'])
        mats.append(materials.index(m['m_PathID']))
    L = dict(lod=lod, name=go['m_Name'], skinned=skinned, local=local_matrix(t).ravel().tolist(), mats=mats,
             v=np.round(a[0], 6).ravel().tolist(), n=np.round(a[1][:, :3], 5).ravel().tolist(), t=np.round(a[2][:, :4], 5).ravel().tolist(),
             uv=np.round(a[4][:, :2], 7).ravel().tolist(), tris=[x.ravel().tolist() for x in tris])
    if skinned:
        L.update(bones=[b.strip() for b in bones.split(',')], bindposes=[b.ravel().tolist() for b in bind], w=np.round(a[12], 5).ravel().tolist(), bi=a[13].astype(int).ravel().tolist())
        if len(L['bones']) != len(bind):
            sys.exit('%s: %d bone names for %d bind poses' % (name, len(L['bones']), len(bind)))
    lods.append(L)
    print('LOD%d: %s, %d vertices, %s triangles, %s, %d bones, %d weights a vertex' % (lod, name, len(a[0]), [len(x) for x in tris],
          'skinned' if skinned else 'static', len(bind), a[12].shape[1] if 12 in a else 0))
lods.sort(key=lambda L: L['lod'])

jobs, mout = [], []
for k, pid in enumerate(materials):
    if not pid:  # the game's own material, not in the package (the hands', often)
        mout.append(dict(name=None))
        continue
    m = decode(pid); sv = m['m_SavedProperties']
    fl = {x['first']: x['second'] for x in sv['m_Floats']}
    tex = {}
    for key, nm in (('_BaseMap', 'diffuse'), ('_BumpMap', 'normal'), ('_SpecGlossMap', 'specular'), ('_OcclusionMap', 'occlusion')):
        p = next(x['second']['m_Texture']['m_PathID'] for x in sv['m_TexEnvs'] if x['first'] == key)
        if not p:
            continue
        tv = decode(p, True); sd = tv['m_StreamData']
        j = dict(name='%d-%s' % (k, nm), file=os.path.join(os.path.abspath(OUT), 'bundle.resS').replace('\\', '/'), offset=sd['offset'], size=sd['size'],
                 width=tv['m_Width'], height=tv['m_Height'], format=tv['m_TextureFormat'], mips=tv['m_MipCount'], cropX=0, cropY=0, cropW=tv['m_Width'], cropH=tv['m_Height'])
        if not sd['size']:
            sys.exit('%s is inside the bundle\'s objects, not streamed' % tv['m_Name'])
        jobs.append(j)
        print('%s %s: %s %d x %d, format %d, colour space %s' % (m['m_Name'], key, tv['m_Name'], j['width'], j['height'], j['format'], tv['m_ColorSpace']))
    mout.append(dict(name=m['m_Name'], alphaClip=fl.get('_AlphaClip'), cutoff=fl.get('_Cutoff'), cull=fl.get('_Cull'), smoothness=fl.get('_Smoothness'),
                     bumpScale=fl.get('_BumpScale'), occlusion=fl.get('_OcclusionStrength')))
    print(mout[-1])
for o in sf['objs']:
    if o['cid'] == 28:
        tv = decode(o['pid'], True); sd = tv['m_StreamData']
        if tv['m_TextureFormat'] == 4:
            w, h = tv['m_Width'], tv['m_Height']
            write_png(os.path.join(OUT, 'sprite-%s.png' % tv['m_Name']), np.frombuffer(res, np.uint8, 4 * w * h, sd['offset']).reshape(h, w, 4)[::-1])
open(os.path.join(OUT, 'bundle.resS'), 'wb').write(res)
json.dump(dict(prefab=PREFAB, source=os.path.basename(SRC), materials=mout, lods=lods), open(os.path.join(OUT, PREFIX + 'stock_body.json'), 'w'), separators=(',', ':'))
json.dump(dict(textures=jobs), open(os.path.join(OUT, PREFIX + 'stock_textures.json'), 'w'), indent=1)
