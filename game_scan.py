# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only look into the game's own prefabs, for measurements (sizes, placements, settings) to match.

The game's .assets / level files carry no type trees, so this borrows them from a .umod of your own (built
with the same Unity 2022.3 line) for the built-in classes (GameObject, Transform, MeshFilter, Mesh, renderers,
BoxCollider, Cloth ...). For MonoBehaviours it reads only the common head (GameObject, enabled, script) and names the
script from globalgamemanagers.assets. Nothing is executed and nothing is written.

usage:
  python -I game_scan.py <a .umod of yours> <game file> <regex> [options]
    <game file>  e.g. "<game>/Holdfast NaW_Data/sharedassets12.assets" or ".../level6"
    default      dump the hierarchy of every root whose tree has a GameObject named like <regex>
    --script     match GameObjects by the script of one of their MonoBehaviours instead (e.g. HoldfastGame\.WeaponModel$)
    --gos        with --script: list the matching GameObjects' paths instead of dumping hierarchies
    --list       list the matching roots only
    --uniformdata  decode every HoldfastGame.ModelUniformDataItem whose "<faction> <class>" matches <regex> (e.g. "^1 19$"
                 for British musicians): carryable, default weapons, regiment, ... (field order from Uniforms.Runtime.dll)
    --maxroots N, --scripts <globalgamemanagers.assets> (defaults to the one next to <game file>)

Some things found this way: the game's British flag (sharedassets7 "British Flag Model"),
BearingFlag weapon and carryable models (sharedassets5), the drum carryable (sharedassets12 "Marching Drum (British)")
holding only the sticks, the drummers' uniforms with the drum in their mesh, and the uniform data (level6).
"""
import mmap
import os
import re
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import umod_reader as ur  # noqa: E402

args = sys.argv[1:]
if len(args) < 3:
    sys.exit(__doc__)
umod_path, game_path, name_rx = args[0], args[1], re.compile(args[2], re.I)
maxroots = int(args[args.index('--maxroots') + 1]) if '--maxroots' in args else 30
scripts_path = args[args.index('--scripts') + 1] if '--scripts' in args else os.path.join(os.path.dirname(game_path), 'globalgamemanagers.assets')

# ---------------------------------------------------------------- type trees from a .umod
pkg = ur.read_umod(umod_path)
r, blocks, nodes, rev = ur.read_bundle(pkg['bundle'])
sf_node = [n for n in nodes if not n[3].endswith(('.resS', '.resource'))][0]
our = ur.read_serialized(ur.extract_node(r, blocks, sf_node))
TT = {}
for t in our['types']:
    if t['cid'] != 114 and t['nodes'] and t['cid'] not in TT:
        TT[t['cid']] = (t['nodes'], ur.children_of(t['nodes']))


class MR(ur.R):
    """umod_reader.R over an mmap (cstr needs find instead of index)."""
    def cstr(self):
        end = self.d.find(b'\0', self.p)
        s = self.d[self.p:end].decode('utf-8', 'replace'); self.p = end + 1; return s


def open_serialized(path):
    f = open(path, 'rb')
    m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    version = struct.unpack_from('>I', m, 8)[0]
    doff = struct.unpack_from('>Q', m, 0x20)[0] if version >= 22 else struct.unpack_from('>I', m, 12)[0]
    sf = ur.read_serialized(bytes(m[:doff]) + b'\0' * 16)   # metadata only
    return m, sf


dec = ur._Decoder([])


def decode(m, sf, o):
    if o['cid'] not in TT:
        return None
    rr = MR(m, sf['endian']); rr.p = o['start']
    nodes, ch = TT[o['cid']]
    try:
        return dec.read(nodes, ch, 0, rr)
    except Exception as e:
        return {'<error>': repr(e)}


def mono_base(m, sf, o):
    rr = MR(m, sf['endian']); rr.p = o['start']
    go = (rr.i32(), rr.i64())
    en = rr.u8(); rr.align(4)
    scr = (rr.i32(), rr.i64())
    ln = rr.i32(); name = rr.raw(ln).decode('utf-8', 'replace'); rr.align(4)
    return dict(go=go, enabled=en, script=scr, name=name, data_at=rr.p)


script_names = {}
if os.path.exists(scripts_path):
    sm, ssf = open_serialized(scripts_path)
    for o in ssf['objs']:
        if o['cid'] == 115:
            rr = MR(sm, ssf['endian']); rr.p = o['start']
            ln = rr.i32(); rr.raw(ln); rr.align(4)
            rr.i32(); rr.raw(16)
            ln = rr.i32(); cls = rr.raw(ln).decode(); rr.align(4)
            ln = rr.i32(); ns = rr.raw(ln).decode(); rr.align(4)
            script_names[o['pid']] = (ns + '.' if ns else '') + cls

m, sf = open_serialized(game_path)
print('file: %s  (format %d, Unity %s, %d objects)' % (game_path, sf['version'], sf['unity'], len(sf['objs'])))
byid = {o['pid']: o for o in sf['objs']}


def script_of(mb):
    fid, pid = mb['script']
    ext = 'self' if fid == 0 else (sf['externals'][fid - 1] if fid - 1 < len(sf['externals']) else '?%d' % fid)
    if 'globalgamemanagers.assets' in ext and pid in script_names:
        return script_names[pid]
    return '%s#%d' % (ext, pid)


def v3(d):
    return '(%.4g, %.4g, %.4g)' % (d['x'], d['y'], d['z'])


def q4(d):
    return '(%.4g, %.4g, %.4g, %.4g)' % (d['x'], d['y'], d['z'], d['w'])


def mesh_text(pptr):
    mo = byid.get(pptr['m_PathID']) if pptr['m_FileID'] == 0 else None
    mv = decode(m, sf, mo) if mo else None
    if not mv or '<error>' in mv:
        return 'mesh=%s' % (pptr,)
    a = mv['m_LocalAABB']
    return 'mesh=%r aabb centre=%s extent=%s' % (mv['m_Name'], v3(a['m_Center']), v3(a['m_Extent']))


def describe(o):
    cid = o['cid']
    if cid == 114:
        mb = mono_base(m, sf, o)
        return 'MonoBehaviour %s enabled=%s' % (script_of(mb), mb['enabled'])
    v = decode(m, sf, o)
    if v is None:
        return 'class %d' % cid
    if '<error>' in v:
        return 'class %d (decode error %s)' % (cid, v['<error>'])
    if cid == 33:
        return 'MeshFilter ' + mesh_text(v['m_Mesh'])
    if cid == 137:
        a = v.get('m_AABB') or {}
        return 'SkinnedMeshRenderer bones=%d aabb centre=%s extent=%s %s' % (
            len(v.get('m_Bones') or []), v3(a['m_Center']) if a else '?', v3(a['m_Extent']) if a else '?', mesh_text(v['m_Mesh']))
    if cid == 23:
        return 'MeshRenderer enabled=%s' % v.get('m_Enabled')
    if cid == 65:
        return 'BoxCollider enabled=%s centre=%s size=%s' % (v.get('m_Enabled'), v3(v['m_Center']), v3(v['m_Size']))
    if cid == 183:
        return 'Cloth enabled=%s coefficients=%d' % (v.get('m_Enabled'), len(v.get('m_Coefficients') or []))
    if cid in (4, 224):
        return None
    return ur.CLASS.get(cid, 'class %d' % cid)


gos, tr_of_go = {}, {}
for o in sf['objs']:
    if o['cid'] == 1:
        v = decode(m, sf, o)
        if v and '<error>' not in v:
            gos[o['pid']] = v
for pid, g in gos.items():
    for c in g['m_Component']:
        cp = c['component']
        co = byid.get(cp['m_PathID']) if cp['m_FileID'] == 0 else None
        if co and co['cid'] in (4, 224):
            tr_of_go[pid] = co['pid']


def tr(pid):
    return decode(m, sf, byid[pid])


def root_of(tpid):
    for _ in range(64):
        f = tr(tpid)['m_Father']
        if not f['m_PathID'] or f['m_FileID'] != 0:
            break
        tpid = f['m_PathID']
    return tpid


def walk(tpid, depth, maxdepth=8):
    t = tr(tpid)
    g = gos.get(t['m_GameObject']['m_PathID'], {})
    print('%s- %s [active=%s layer=%s] pos=%s rot=%s scale=%s' % ('  ' * depth, g.get('m_Name'), g.get('m_IsActive'), g.get('m_Layer'),
                                                                 v3(t['m_LocalPosition']), q4(t['m_LocalRotation']), v3(t['m_LocalScale'])))
    for c in g.get('m_Component', []):
        co = byid.get(c['component']['m_PathID']) if c['component']['m_FileID'] == 0 else None
        d = describe(co) if co else None
        if d:
            print('%s    * %s' % ('  ' * depth, d))
    if depth >= maxdepth:
        if t['m_Children']:
            print('%s    ... %d children' % ('  ' * depth, len(t['m_Children'])))
        return
    for chp in t['m_Children']:
        if chp['m_FileID'] == 0 and chp['m_PathID'] in byid:
            walk(chp['m_PathID'], depth + 1, maxdepth)


if '--uniformdata' in args:
    def rstr(rr):
        n = rr.i32(); s = rr.raw(n).decode('utf-8', 'replace'); rr.align(4); return s

    def rbool(rr):
        v = rr.u8(); rr.align(4); return v
    for o in sf['objs']:
        if o['cid'] != 114:
            continue
        mb = mono_base(m, sf, o)
        if script_of(mb) != 'HoldfastGame.ModelUniformDataItem':
            continue
        rr = MR(m, sf['endian']); rr.p = mb['data_at']
        d = dict(id=rr.i32(), faction=rr.i32(), cls=rr.i32())
        d['unlock'] = rr.u16(); rr.align(4)
        d['carryable'] = rr.i32()
        d['altUniformIds'] = [rr.i32() for _ in range(rr.i32())]
        d['weapons'] = (rr.i32(), rr.i32(), rr.i32())
        d['expectedSpecialAnimWeaponClass'] = rr.i32()
        d['heads'] = len([rr.i32() for _ in range(rr.i32())])
        d['regiment'] = rstr(rr); d['alternativeFlag'] = rstr(rr); d['specialAnimPose'] = rstr(rr)
        d['specialAnimPoseValue'] = rr.i32(); d['specialAnimPoseVariation'] = rr.i32()
        d['specialCarryablePose'] = rr.i32(); d['specialWeaponPose'] = rr.i32()
        for k in ('allowBackpacks', 'useCarryPose', 'useGlobalHeadSystem', 'useSpecialAnimPose', 'useSpecialCarryable', 'useSpecialWeapon', 'useWeaponAiming'):
            d[k] = rbool(rr)
        d['combatStance'] = rr.i32()
        d['useWeaponCrouching'] = rbool(rr); d['useWeaponPose'] = rbool(rr)
        d['slotIndex'] = rr.i32(); d['voice'] = rr.i32(); d['modMaker'] = rstr(rr)
        if name_rx.search('%d %d' % (d['faction'], d['cls'])):
            print(gos.get(mb['go'][1], {}).get('m_Name'), d)
    sys.exit(0)

roots = []
if '--script' in args:
    for o in sf['objs']:
        if o['cid'] != 114:
            continue
        mb = mono_base(m, sf, o)
        if not name_rx.search(script_of(mb)):
            continue
        gpid = mb['go'][1]
        if '--gos' in args:
            path, tp = [], tr_of_go.get(gpid)
            while tp:
                t = tr(tp); path.append(gos.get(t['m_GameObject']['m_PathID'], {}).get('m_Name') or '?')
                f = t['m_Father']; tp = f['m_PathID'] if f['m_FileID'] == 0 and f['m_PathID'] else None
            print('  %s  <- %s' % (script_of(mb), ' / '.join(reversed(path))))
        elif mb['go'][0] == 0 and gpid in tr_of_go:
            rt = root_of(tr_of_go[gpid])
            if rt not in roots:
                roots.append(rt)
    if '--gos' in args:
        sys.exit(0)
else:
    for pid, g in gos.items():
        if name_rx.search(g['m_Name'] or '') and pid in tr_of_go:
            rt = root_of(tr_of_go[pid])
            if rt not in roots:
                roots.append(rt)
print('matching roots: %d' % len(roots))
if '--list' in args:
    for rt in roots:
        t = tr(rt)
        print('  root: %s  (children %d)' % (gos.get(t['m_GameObject']['m_PathID'], {}).get('m_Name'), len(t['m_Children'])))
    sys.exit(0)
for rt in roots[:maxroots]:
    print('=' * 100)
    walk(rt, 0)
