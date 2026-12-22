# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect a Holdfast uniform .umod (yours or another) without running anything from it.

Usage:
    python -I inspect_umod.py <path-to.umod> [--json out.json]

Prints mod info, exported prefabs, every Custom Uniform / Flag Definition, sanity checks
(prefab references, LOD slot counts, flag link, sprites) and a texture/material summary.
"""
import argparse
import json
import os
import sys
from collections import Counter, defaultdict

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import umod_reader as ur  # noqa: E402

# Enum values from the game's HoldfastEnums.Runtime.dll (same as the SDK's Misc Scripts).
PLAYER_CLASS = {0: 'None', 1: 'ArmyLineInfantry', 2: 'NavalMarine', 3: 'NavalCaptain', 4: 'NavalSailor', 5: 'NavalSailor2',
                6: 'ArmyInfantryOfficer', 7: 'CoastGuard', 8: 'Carpenter', 9: 'Surgeon', 10: 'Rifleman', 11: 'LightInfantry',
                12: 'FlagBearer', 13: 'Customs', 16: 'Guard', 18: 'Grenadier', 19: 'Musician', 20: 'Sergeant', 21: 'Cannoneer',
                22: 'Deprecated_Rocketeer', 23: 'Sapper', 24: 'Hussar', 25: 'Dragoon'}
FACTION = {0: 'None', 1: 'British', 2: 'French', 3: 'Prussian', 4: 'Russian', 5: 'Italian', 6: 'Allied', 7: 'Central',
           8: 'Austrian', 9: 'Privateer', 10: 'Spanish', 11: 'ARBritish', 12: 'ARAmerican'}
VOICE = {0: 'None', 1: 'British', 2: 'French', 3: 'Prussian', 4: 'Russian', 5: 'Italian', 6: 'Frontlines_British',
         7: 'Frontlines_French', 8: 'Frontlines_German', 9: 'Frontlines_Ottoman', 10: 'Frontlines_American',
         11: 'Frontlines_Australian', 12: 'Frontlines_Australian_2', 19: 'Austrian', 22: 'Privateer', 23: 'Spanish',
         24: 'Scottish', 25: 'AR_British', 26: 'AR_American'}
FP_MODEL = {0: 'Custom', 1: 'NAWSleeve', 2: 'NAWSailor', 3: 'FLSleeve', 4: 'FLRolledUp', 5: 'NAWGloves', 6: 'NAWSleeveNative'}
FP_COLOR = {0: 'Green', 1: 'Black', 2: 'Red', 3: 'White', 4: 'Brown', 5: 'Yellow', 6: 'Grey', 7: 'Blue', 8: 'LightBlue',
            9: 'Pink', 10: 'DarkGrey', 11: 'Unused_LightGrey', 12: 'LightRed'}
CARRYABLE = {0: 'None', 1: 'BlueBox', 2: 'CannonBall', 3: 'Lantern', 6: 'Spyglass', 7: 'FlagBritish', 8: 'FlagFrench', 9: 'MarchingDrumFrench', 10: 'MarchingDrumBritish',
             11: 'FifeBritish', 12: 'Violin', 13: 'Bagpipes', 14: 'FifeFrench', 15: 'FlagPrussian', 16: 'FifePrussian',
             17: 'MarchingDrumPrussian', 27: 'MarchingDrumRussian', 28: 'FifeRussian', 29: 'FlagRussian', 30: 'FlagAllied',
             31: 'FlagCentral', 44: 'FifeItalian', 45: 'MarchingDrumItalian', 46: 'FlagItalian', 51: 'BearingFlag',
             52: 'FifeAustrian', 53: 'MarchingDrumAustrian', 54: 'FlagAustrian', 57: 'FlagPrivateer', 58: 'Accordion',
             59: 'FlagSpanish', 60: 'FlagARBritish', 61: 'FlagARAmerican', 62: 'Banjo', 63: 'Bugle'}
ENUM_BY_MEMBER = {'playerClass': PLAYER_CLASS, 'factionCountry': FACTION, 'voiceLanguage': VOICE,
                  'firstPersonModel': FP_MODEL, 'firstPersonModels': FP_MODEL,
                  'firstPersonCuffColor': FP_COLOR, 'firstPersonCuffColors': FP_COLOR,
                  'firstPersonSleeveColor': FP_COLOR, 'firstPersonSleeveColors': FP_COLOR,
                  'allowedSpecialCarryableObject': CARRYABLE}
TEX_FORMAT = {1: 'Alpha8', 3: 'RGB24', 4: 'RGBA32', 5: 'ARGB32', 7: 'RGB565', 10: 'DXT1', 12: 'DXT5', 13: 'RGBA4444',
              24: 'BC6H', 25: 'BC7', 26: 'BC4', 27: 'BC5', 28: 'DXT1Crunched', 29: 'DXT5Crunched', 63: 'R8'}
LOD_SLOTS = {'ClientUniformItemModOverload': 6, 'ClientHeadItemModOverload': 6, 'ClientFirstPersonItemModOverload': 1}


def resolve_components(objects):
    """uMod stores game components as LinkBehaviourV2 + a managed-reference registry. Flatten them."""
    def objname(pptr):
        if not pptr or not pptr.get('m_PathID'):
            return None
        o = objects.get(pptr['m_PathID'])
        if not o:
            return '<missing>'
        v = o['val']
        return v.get('m_Name') if v.get('m_Name') else o['cls']

    def value(rid, reg, member):
        e = reg.get(rid)
        if e is None:
            return None
        cls = e['type']['class']; d = e['data']
        if cls in ('TypeHandler_PrimitiveStringV2', 'TypeHandler_PrimitiveDecimalV2'):
            return d['value']
        if cls == 'TypeHandler_PrimitiveBoolV2':
            return bool(d['value'])
        if cls == 'TypeHandler_PrimitiveEnumV2':
            table = ENUM_BY_MEMBER.get(member)
            return table.get(d['enumValue'], d['enumValue']) if table else d['enumValue']
        if cls == 'TypeHandler_UnityObjectV2':
            return objname(d['value'])
        if cls == 'LinkArrayV2':
            return [value(x['rid'], reg, member) for x in d['elementLinks']]
        return '<%s>' % cls

    out = defaultdict(list)
    for o in objects.values():
        v = o['val']
        if o['cls'] != 'MonoBehaviour' or 'typeReference' not in v:
            continue
        reg = {x['rid']: x for x in (v.get('references') or {}).get('RefIds', [])}
        fields = {m['memberName']: value(m['memberLink']['rid'], reg, m['memberName'])
                  for m in v['instance']['instanceMembers']}
        go = objects.get(v['m_GameObject']['m_PathID'])
        fields['_gameObject'] = go and go['val'].get('m_Name')
        out[v['typeReference']['scriptName'].split('.')[-1]].append(fields)
    return out


def lod0_mesh_aabb(objects, root_name):
    """Local bounds of the LOD0 mesh of the uniform prefab named root_name (None if not found)."""
    def get(pptr):
        return objects.get((pptr or {}).get('m_PathID'))
    for o in objects.values():
        if o['cls'] != 'GameObject' or o['val'].get('m_Name') != root_name:
            continue
        for c in o['val'].get('m_Component', []):
            t = get(c['component'])
            if not t or t['cls'] != 'Transform' or (t['val'].get('m_Father') or {}).get('m_PathID'):
                continue
            for ch in t['val'].get('m_Children', []):
                ct = get(ch)
                go = ct and get(ct['val']['m_GameObject'])
                if not go or not str(go['val'].get('m_Name', '')).endswith('LOD0'):
                    continue
                for cc in go['val'].get('m_Component', []):
                    smr = get(cc['component'])
                    if smr and smr['cls'] == 'SkinnedMeshRenderer':
                        mesh = get(smr['val'].get('m_Mesh'))
                        return mesh and mesh['val'].get('m_LocalAABB')
    return None


def sort_key(name):
    tail = (name or '').rsplit(' ', 1)[-1]
    return (0, int(tail)) if tail.isdigit() else (1, name or '')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('umod')
    ap.add_argument('--json', help='also write definitions/components to this JSON file')
    args = ap.parse_args()

    pkg = ur.read_umod(args.umod)
    mi = pkg['modinfo']
    print('== Mod ==')
    print('  name: %s  version: %s  author: %s' % (mi['name'], mi['version'], mi['author']))
    print('  description: %s' % mi['description'])
    print('  built with uMod %s / Unity %s   (asset root: %s)' % (mi['umod_version'], mi['unity_version'], pkg['root']))

    exported = {os.path.splitext(os.path.basename(a))[0] for a in pkg['assets']}
    kinds = Counter(a.split('/')[-1].split('-')[0].split(' ')[0] for a in pkg['assets'])
    print('\n== Exported prefabs (%d) ==' % len(pkg['assets']))
    for k, n in kinds.most_common():
        print('  %4d  %s' % (n, k))

    objects, info = ur.decode_bundle(pkg['bundle'])
    errors = sum(1 for o in objects.values() if isinstance(o['val'], dict) and '<error>' in o['val'])
    print('\n  bundle: %d objects decoded (%d errors), Unity %s' % (len(objects), errors, info['unity']))

    comps = resolve_components(objects)
    defs = sorted(comps.get('CustomClassUniformDefinition', []), key=lambda d: sort_key(d['_gameObject']))
    flags = comps.get('CustomFlagDefinition', [])

    print('\n== Custom Uniform Definitions (%d) ==' % len(defs))
    print('  %-28s %-11s %-20s %-8s %-30s %-28s %-15s %s' % ('prefab', 'faction', 'class', 'regiment', 'uniform variants',
                                                             'first person', 'carryable', 'spawn sprite'))
    for d in defs:
        fps = []
        for i, u in enumerate(d.get('uniforms') or []):
            custom = (d.get('firstPersons') or [''] * (i + 1))[i] if i < len(d.get('firstPersons') or []) else ''
            if custom:
                fps.append('custom prefab')
            else:
                models = d.get('firstPersonModels') or []
                cuffs = d.get('firstPersonCuffColors') or []
                sleeves = d.get('firstPersonSleeveColors') or []
                fps.append('%s %s/%s' % (models[i] if i < len(models) else '?', cuffs[i] if i < len(cuffs) else '?',
                                         sleeves[i] if i < len(sleeves) else '?'))
        variants = ', '.join(u.split('-', 2)[-1] for u in (d.get('uniforms') or [])) or ('head pack: ' + ', '.join(d.get('headNames') or []) if d.get('isGlobalHeadPack') else '')
        print('  %-28s %-11s %-20s %-8s %-30s %-28s %-15s %s' % (
            d['_gameObject'], d.get('factionCountry'), d.get('playerClass'), d.get('regimentName'), variants,
            '; '.join(sorted(set(fps))), d.get('allowedSpecialCarryableObject'), d.get('spawnMenuSprite')))
    print('\n  other settings (counts): useGlobalHeadSystem=%s allowBackpacks=%s voice=%s hpBarSprite set=%s heads used=%s' % (
        dict(Counter(d.get('useGlobalHeadSystem') for d in defs)), dict(Counter(d.get('allowBackpacks') for d in defs)),
        dict(Counter(d.get('voiceLanguage') for d in defs)), dict(Counter(bool(d.get('hpBarSprite')) for d in defs)),
        sum(1 for d in defs if d.get('heads'))))

    print('\n== Custom Flag Definitions (%d) ==' % len(flags))
    for f in flags:
        print('  %s: regiment=%r flagLength=%.2f flagPath=%r icon=%r' % (
            f['_gameObject'], f.get('regimentName'), f.get('flagLength') or 0, f.get('flagPath'), f.get('spawnMenuIconSprite')))

    # ------------------------------------------------------------------ checks
    problems = []
    regiments = Counter(d.get('regimentName') for d in defs)
    for d in defs:
        name = d['_gameObject']
        if not d.get('regimentName'):
            problems.append('%s: regimentName is empty' % name)
        # a head pack adds its heads to the list every uniform with the game's heads offers, and has no uniform of its own
        pack = d.get('isGlobalHeadPack') and not d.get('uniforms')
        if pack and not [h for h in d.get('heads') or [] if h]:
            problems.append('%s: a head pack without heads' % name)
        if not pack and not d.get('spawnMenuSprite'):
            problems.append('%s: no Uniform Sprite (spawnMenuSprite)' % name)
        if not pack and not d.get('uniforms'):
            problems.append('%s: no uniform variants' % name)
        for u in d.get('uniforms') or []:
            if u not in exported:
                problems.append('%s: uniform prefab %r is not exported' % (name, u))
        for fp in d.get('firstPersons') or []:
            if fp and fp not in exported:
                problems.append('%s: first-person prefab %r is not exported' % (name, fp))
        carry = d.get('allowedSpecialCarryableObject')
        if d.get('playerClass') in ('Musician', 'FlagBearer') and carry in (None, 'None'):
            problems.append('%s: %s without a special carryable object' % (name, d.get('playerClass')))
        # the game swaps in the regiment's flag only for BearingFlag; any other flag shows the faction's stock one on Q
        if d.get('playerClass') == 'FlagBearer' and carry not in (None, 'None', 'BearingFlag'):
            problems.append('%s: FlagBearer carries %s; only BearingFlag (51) shows the regiment flag when carried' % (name, carry))
        # the game's drum carryable is only the sticks: the drum has to be in the drummer's own mesh. On the SDK figure
        # (half-width 0.84 in T-pose, -y forward) a drum takes the mesh 0.45 forward; the bare figure stops at 0.16.
        if d.get('playerClass') == 'Musician' and str(carry).startswith('MarchingDrum'):
            for u in d.get('uniforms') or []:
                aabb = lod0_mesh_aabb(objects, u)
                if aabb and abs(aabb['m_Extent']['x'] - 0.84) < 0.05 and aabb['m_Center']['y'] - aabb['m_Extent']['y'] > -0.3:
                    problems.append("%s: drummer uniform %r has no drum in its mesh (the drum carryable is only the sticks; model the drum into the uniform)" % (name, u))
    for f in flags:
        if f.get('flagPath') not in exported:
            problems.append('%s: flag prefab %r is not exported' % (f['_gameObject'], f.get('flagPath')))
        if f.get('regimentName') not in regiments:
            problems.append('%s: regiment %r matches no uniform definition (flag lookup is by regiment name)' % (
                f['_gameObject'], f.get('regimentName')))
    # the game names the loaded flag prefab after its definition's regiment and pools it under that name, so two definitions
    # on one prefab rename the same object and neither regiment's flag bearer can spawn
    for path, n in Counter(f.get('flagPath') for f in flags).items():
        if n > 1:
            problems.append('flag prefab %r is shared by %s; each flag definition needs a prefab of its own' % (
                path, ', '.join(f['_gameObject'] for f in flags if f.get('flagPath') == path)))
    # likewise it writes a uniform's number and name on the loaded uniform prefab (ClientModLoaderManager._HandleUniformMod)
    for u, n in Counter(u for d in defs for u in d.get('uniforms') or []).items():
        if n > 1:
            problems.append('uniform prefab %r is shared by %s; each definition needs a prefab of its own' % (
                u, ', '.join(d['_gameObject'] for d in defs if u in (d.get('uniforms') or []))))
    # and a head's, so each definition that brings heads needs its own; with the game's heads off there must be one to wear
    for h, n in Counter(h for d in defs for h in d.get('heads') or [] if h).items():
        if h not in exported:
            problems.append('head prefab %r is not exported' % h)
        if n > 1:
            problems.append('head prefab %r is shared by %s; each definition needs a prefab of its own' % (
                h, ', '.join(d['_gameObject'] for d in defs if h in (d.get('heads') or []))))
    for d in defs:
        own = [h for h in d.get('heads') or [] if h]
        if d.get('useGlobalHeadSystem') is False and not own:
            problems.append("%s: the game's heads are off (useGlobalHeadSystem) and it lists none of its own" % d['_gameObject'])
        if own and len([s for s in d.get('headSprites') or [] if s]) != len(own):
            problems.append('%s: %d heads but %d head sprites' % (d['_gameObject'], len(own), len([s for s in d.get('headSprites') or [] if s])))
    # first-person arms too are found by the faction written on their prefab, so one can't serve two factions
    arms_in = defaultdict(set)
    for d in defs:
        for fp in d.get('firstPersons') or []:
            if fp:
                arms_in[fp].add(d.get('factionCountry'))
    for item in comps.get('ClientFirstPersonItemModOverload', []) + comps.get('ClientUniformItemModOverload', []) + comps.get('ClientHeadItemModOverload', []):
        arms = item['_gameObject']
        for f in arms_in.get(arms, set()) | {d.get('factionCountry') for d in defs if arms in (d.get('uniforms') or []) + (d.get('heads') or [])}:
            if f != item.get('factionCountry'):
                problems.append('%r is the %s faction\'s, but a %s entry names it' % (arms, item.get('factionCountry'), f))
    for d in defs:
        if d.get('factionCountry') in ('ARBritish', 'ARAmerican'):
            # the game takes a modded uniform's weapons from the faction's own uniform 1 of the class, and these have none
            if d.get('playerClass') in ('NavalMarine', 'NavalCaptain', 'NavalSailor', 'NavalSailor2', 'CoastGuard', 'Customs'):
                problems.append('%s: the %s faction has no %s; the uniform would have no weapons' % (d['_gameObject'], d.get('factionCountry'), d.get('playerClass')))
            # voice None becomes the voice with the faction's number, 11 or 12: the Frontlines' Australians
            if d.get('voiceLanguage') in (None, 'None'):
                problems.append('%s: voice None in the %s faction gives a Frontlines Australian voice; set AR_British (25) or AR_American (26)' % (
                    d['_gameObject'], d.get('factionCountry')))
    # a flag's cloth must hang from its hoist: the pinned points (maxDistance 0) all on one straight edge of the cloth.
    # The SDK's Maltese cloth pins points on two diagonals instead, and in game the colour hung off the pike.
    for cl in (o for o in objects.values() if o['cls'] == 'Cloth'):
        go = objects.get(cl['val']['m_GameObject']['m_PathID'])
        smr = next((objects.get(c['component']['m_PathID']) for c in go['val'].get('m_Component', [])
                    if (objects.get(c['component']['m_PathID']) or {}).get('cls') == 'SkinnedMeshRenderer'), None) if go else None
        if not smr:
            continue
        pinned = [i for i, c in enumerate(cl['val'].get('m_Coefficients') or []) if c.get('maxDistance') == 0]
        pos = ur.mesh_positions(pkg['bundle'], smr['val']['m_Mesh']['m_PathID'])
        if not pinned or len(pos) != len(cl['val']['m_Coefficients']):
            problems.append('%s: cloth has %d pinned points for %d coefficients and %d vertices' % (
                go['val'].get('m_Name'), len(pinned), len(cl['val'].get('m_Coefficients') or []), len(pos)))
            continue
        on_edge = False
        for axis in range(3):
            lo, hi = min(p[axis] for p in pos), max(p[axis] for p in pos)
            if hi - lo < 1e-3:
                continue   # the cloth's thin axis
            for edge in (lo, hi):
                if all(abs(pos[i][axis] - edge) < 1e-3 * (hi - lo) + 1e-5 for i in pinned):
                    on_edge = True
        if not on_edge:
            problems.append('%s: the cloth pins %d points that are not along one edge of it (the hoist); the flag will hang off its pike'
                            % (go['val'].get('m_Name'), len(pinned)))
    for comp, slots in LOD_SLOTS.items():
        for item in comps.get(comp, []):
            lods = item.get('lodLevelRenderers') or []
            if len(lods) != slots or any(not x for x in lods):
                problems.append('%s (%s): LOD slots %r, expected %d filled' % (item['_gameObject'], comp, lods, slots))

    print('\n== Checks ==')
    print('  regiment names used: %s' % dict(regiments))
    if problems:
        for p in problems:
            print('  ! ' + p)
    else:
        print('  all definitions reference exported prefabs; LOD slots, sprites and flag link look complete')

    # ------------------------------------------------------------------ art summary
    tex = [o['val'] for o in objects.values() if o['cls'] == 'Texture2D']
    total = 0
    for t in tex:
        sd = t.get('m_StreamData') or {}
        total += sd.get('size') or t.get('m_CompleteImageSize') or 0
    print('\n== Textures (%d, %.1f MB) ==' % (len(tex), total / 1048576))
    for (w, h, fmt), n in Counter((t['m_Width'], t['m_Height'], TEX_FORMAT.get(t['m_TextureFormat'], t['m_TextureFormat']))
                                  for t in tex).most_common():
        print('  %4d x  %dx%d %s' % (n, w, h, fmt))

    def shader_name(pptr):
        o = objects.get(pptr.get('m_PathID'))
        if not o:
            return '<external/none>'
        pf = o['val'].get('m_ParsedForm')
        return pf.get('m_Name') if isinstance(pf, dict) else o['val'].get('m_Name')

    mats = [o['val'] for o in objects.values() if o['cls'] == 'Material']
    print('\n== Materials (%d) ==' % len(mats))
    print('  shaders: %s' % dict(Counter(shader_name(m['m_Shader']) for m in mats)))
    slots = Counter(te['first'] for m in mats for te in m['m_SavedProperties']['m_TexEnvs'] if te['second']['m_Texture']['m_PathID'])
    print('  texture slots in use: %s' % dict(slots))
    wf = Counter(next((f['second'] for f in m['m_SavedProperties']['m_Floats'] if f['first'] == '_WorkflowMode'), None) for m in mats)
    print('  _WorkflowMode (0=Specular, 1=Metallic): %s' % dict(wf))

    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fh:
            json.dump(dict(modinfo=mi, assets=pkg['assets'], components=comps), fh, indent=1, default=str)
        print('\nwrote %s' % args.json)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
