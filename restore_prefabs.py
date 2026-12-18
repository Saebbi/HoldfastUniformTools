# SPDX-License-Identifier: GPL-3.0-or-later
"""Put the mod's prefabs back as they were before a Build Mod that was stopped halfway.

While it builds, uMod rewrites every prefab in the mod folder into its own form (the SDK's components become a
LinkBehaviourV2 with the values in a list, beside some helper components) and puts them back at the end. Stop the build
in between and they stay that way: editor scripts find none of their components, and the next build links them
a second time. This writes the SDK components back from those values, with the same file IDs, and
takes uMod's components off. Prefabs that are not converted are left alone. Unity must be closed.

usage: python -I restore_prefabs.py <mod folder> [--write]      (without --write it only says what it would do)
"""
import glob
import os
import re
import sys

UMOD = '3f09449115d51f34f92446e64c2ec898'                  # UMod-Shared.dll
LINK = '1288623270'                                        # its LinkBehaviourV2


def script_guid(mod, name):
    hits = glob.glob(os.path.join(mod, '..', '**', name + '.cs.meta'), recursive=True)
    if len(hits) != 1:
        sys.exit('%d scripts called %s.cs beside %s' % (len(hits), name, mod))
    return re.search(r'(?m)^guid: (\w{32})', open(hits[0], encoding='utf-8').read()).group(1)


def field(name, rid, refs):
    cls, data = refs[rid]
    if cls == 'LinkArrayV2':
        items = re.findall(r'- rid: (-?\d+)', data)
        if not items:
            return '  %s: []\n' % name
        kinds = {refs[i][0] for i in items}
        if kinds == {'TypeHandler_PrimitiveEnumV2'}:        # Unity writes an array of enums as one hex string; the only
            # ones here, the first-person models and colours (FPModel, FPColor), are enums of one byte
            return '  %s: %s\n' % (name, bytes(int(value(refs[i])) for i in items).hex())
        if not kinds <= {'TypeHandler_PrimitiveStringV2', 'TypeHandler_UnityObjectV2'}:
            sys.exit('%s: an array of %s' % (name, kinds))
        return '  %s:\n' % name + ''.join('  - %s\n' % value(refs[i]) for i in items)
    return '  %s: %s\n' % (name, value(refs[rid]))


def value(ref):
    cls, data = ref
    key = {'TypeHandler_PrimitiveEnumV2': 'enumValue', 'TypeHandler_PrimitiveStringV2': 'value', 'TypeHandler_PrimitiveBoolV2': 'value',
           'TypeHandler_PrimitiveDecimalV2': 'value', 'TypeHandler_UnityObjectV2': 'value'}.get(cls) or sys.exit('a value of type ' + cls)
    # up to the next key at the same depth: Unity wraps long lines
    v = re.search(r'(?ms)^        %s:(.*?)(?=^        \w+:|\Z)' % key, data).group(1)
    v = ' '.join(x.strip() for x in v.strip().split('\n'))
    return '%.7g' % float(v) if cls == 'TypeHandler_PrimitiveDecimalV2' else v


def restore(text, mod):
    docs, out, gone = re.split(r'(?m)^(?=--- )', text), [], []
    for d in docs:
        m = re.search(r'(?m)^  m_Script: \{fileID: (-?\d+), guid: (\w+)', d)
        if not m or m.group(2) != UMOD:
            out.append(d)
            continue
        if m.group(1) != LINK:
            gone.append(re.match(r'--- !u!114 &(-?\d+)', d).group(1))
            continue
        name = re.search(r'(?m)^    scriptName: (\S+)$', d).group(1).split('.')[-1]
        refs = {r.group(1): (r.group(2), r.group(3)) for r in re.finditer(
            r'(?ms)^    - rid: (-?\d+)\n      type: \{class: (\w+),.*?\}\n      data:\n(.*?)(?=^    - rid: |\Z)', d)}
        done, body = set(), ''
        for member, rid in re.findall(r'- memberName: (\w+)\n      memberLink:\n        rid: (-?\d+)', d):
            if member not in done:                          # a base class's fields are listed twice
                done.add(member)
                body += field(member, rid, refs)
        head = d[:d.index('  typeReference:')]
        out.append(re.sub(r'(?m)^  m_Script: .*$', '  m_Script: {fileID: 11500000, guid: %s, type: 3}' % script_guid(mod, name), head) + body)
    text = ''.join(out)
    for i in gone:
        text, n = re.subn(r'  - component: \{fileID: %s\}\n' % re.escape(i), '', text)
        if n != 1:
            sys.exit('component %s is listed %d times' % (i, n))
    if UMOD in text:
        sys.exit('something of uMod is left')
    return text, len(gone)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    mod, write, n = sys.argv[1], '--write' in sys.argv, 0
    new = {}
    for p in sorted(glob.glob(os.path.join(mod, '**', '*.prefab'), recursive=True)):
        text = open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
        if UMOD in text:
            new[p], gone = restore(text, mod)
            print('%s %s (%d of uMod\'s components off)' % ('restored' if write else 'would restore', os.path.basename(p), gone))
    if write:                                               # only once every one of them came out right
        for p, text in new.items():
            open(p, 'w', encoding='utf-8', newline='').write(text)
    print('%d prefabs%s' % (len(new), '' if write else ' (nothing written; --write does it)'))


if __name__ == '__main__':
    main()
