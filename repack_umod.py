# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a built .umod smaller without changing anything in it.

Unity packs a mod's textures and meshes with LZMA, but only lets it look half a megabyte back for data it has seen before.
Uniforms that share most of their textures (the same coat with other cuffs) are then stored in full every time. This packs
the same data again with like textures side by side and 64 MB to look back in, in Unity's own format, so the game opens it
as before. No texture or mesh is compressed anew or altered: only their order in the file changes, and the places that say
where each one starts.

Run it after every Build Mod, before testing or uploading. The new file is read back from the disk and compared with the
original, asset by asset, before it takes the original's place; on any difference the original stays. The original is kept
in the backup folder (the last one of each mod), outside the SDK's upload folder, as all in there goes to the Workshop.

usage: python -I repack_umod.py [file.umod] [--out new.umod] [--backup folder]

  file.umod   default: the newest one in the SDK's upload folder
  --out       write the smaller one here and leave the original alone
  --backup    default: "Holdfast mod backups" in your user folder
"""
import argparse
import lzma
import os
import shutil
import struct
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holdfast_paths  # noqa: E402
import umod_reader as ur  # noqa: E402

DICT = 64 << 20                 # how far back to look; the reader needs as much memory while it unpacks
FILTER = dict(id=lzma.FILTER_LZMA1, dict_size=DICT, lc=3, lp=0, pb=2, mode=lzma.MODE_NORMAL, mf=lzma.MF_HC4,
              nice_len=128, depth=24)
PROPS = struct.pack('<BI', (2 * 5 + 0) * 9 + 3, DICT)      # the same settings as Unity's LZMA blocks begin with
BLOCK = 256 << 20               # the most data in one block; blocks are packed side by side, one per thread
SMALL = 16 << 20                # kinds of texture with less than this share a block
ALIGN = 16
WORTH = 0.01                    # leave a file alone that would get less than this share smaller
THREADS = max(1, min(6, (os.cpu_count() or 2) // 2))


class Refuse(Exception):
    """The file isn't one this can repack safely."""


# ------------------------------------------------------------------ reading
def is_bundle(data):
    return data[:8] == b'UnityFS\0'


class Bundle:
    """A UnityFS bundle, unpacked: its nodes (name, flags, data) and the header fields to write it again."""

    def __init__(self, raw):
        h = ur.R(raw)
        h.cstr(); self.format = h.u32(); h.cstr(); h.cstr()
        self.head = raw[:h.p]                               # signature, format and Unity versions
        if h.i64() != len(raw):
            raise Refuse('the bundle\'s length does not match its header')
        h.u32(); h.u32(); self.flags = h.u32()
        r, self.blocks, nodes, _ = ur.read_bundle(raw)
        jobs, p = [], r.p
        for usize, csize, flags in self.blocks:
            jobs.append((p, csize, usize, flags)); p += csize
        self.dicts = [struct.unpack_from('<I', raw, a + 1)[0] if f & 0x3f == 1 else 0 for a, _, _, f in jobs]

        def unpack(job):
            a, c, u, f = job
            out = ur._decompress(raw[a:a + c], u, f & 0x3f)
            if len(out) != u:
                raise Refuse('a block of the bundle is cut short')
            return out
        with ThreadPoolExecutor(THREADS) as ex:
            data = memoryview(b''.join(ex.map(unpack, jobs)))
        self.nodes = [(name, flags, data[off:off + size]) for off, size, flags, name in nodes]


class _Streams(ur._OffsetDecoder):
    """Reads an object and notes where each of its links to streamed data (a .resS) is written."""

    def __init__(self, reftypes):
        super().__init__(reftypes)
        self.found = []

    def read(self, nodes, ch, i, r):
        at = r.p
        v = super().read(nodes, ch, i, r)
        if nodes[i]['type'] == 'StreamingInfo' and v['size']:
            wide = next(nodes[c]['type'] for c in ch[i] if nodes[c]['name'] == 'offset') in ('UInt64', 'FileSize')
            self.found.append((at, 'Q' if wide else 'I', v['offset'], v['size'], v['path'].rsplit('/', 1)[-1]))
        return v


def streams(data):
    """The links to streamed data in a serialized file: [(place, format, offset, size, .resS, object's name)]"""
    data = bytes(data)
    sf = ur.read_serialized(data)
    if not sf['tt']:
        raise Refuse('the bundle has no type trees')
    out, trees = [], {}
    r = ur.R(data, sf['endian'])
    for o in sf['objs']:
        nodes = sf['types'][o['tid']]['nodes']
        if o['tid'] not in trees:
            trees[o['tid']] = ur.children_of(nodes) if any(n['type'] == 'StreamingInfo' for n in nodes) else None
        if trees[o['tid']] is None:
            continue
        dec = _Streams(sf['reftypes'])
        r.p = o['start']
        v = dec.read(nodes, trees[o['tid']], 0, r)
        out += [(at, sf['endian'] + f, off, size, res, v.get('m_Name', '')) for at, f, off, size, res in dec.found]
    return out


def is_data(name):
    return name.endswith(('.resS', '.resource'))


# ------------------------------------------------------------------ packing
def reorder(name, data, links):
    """The .resS again, like data side by side: ([part, ...], {old offset: new offset})"""
    regions = {}
    for _, _, off, size, res, asset in links:
        if res == name:
            if regions.setdefault(off, (size, asset))[0] != size:
                raise Refuse('two assets share streamed data in different lengths')
    end = 0
    for off in sorted(regions):                             # all of it must belong to some asset, but for padding
        if off < end:
            raise Refuse('streamed data overlaps')
        if any(data[end:off]):
            raise Refuse('streamed data that no asset uses')
        end = off + regions[off][0]
    if end > len(data) or any(data[end:]):
        raise Refuse('streamed data does not match the assets')

    kinds = {}                                              # by the last word of the name: _Diffuse, _Normal, ...
    for off, (size, asset) in regions.items():
        kinds.setdefault(asset.rsplit('_', 1)[-1], []).append((size, asset, off))
    small = [k for k in kinds if sum(s for s, _, _ in kinds[k]) < SMALL]
    groups = [sorted(kinds[k]) for k in sorted(kinds) if k not in small]
    if small:
        groups.append([x for k in sorted(small) for x in sorted(kinds[k])])
    parts, moved, pos = [], {}, 0
    for group in groups:
        part = bytearray()
        for size, _, off in group:
            if part and len(part) + size > BLOCK:
                parts.append(bytes(part)); part = bytearray()
            moved[off] = pos
            part += data[off:off + size]
            part += bytes(-size % ALIGN)
            pos += size + -size % ALIGN
        parts.append(bytes(part))
    return parts, moved


def pack(raw):
    """The bundle packed again; the same bytes when it was packed like this already."""
    b = Bundle(raw)
    if b.format < 7 or b.flags & 0x80:
        raise Refuse('a bundle format this does not know (%d, flags %#x)' % (b.format, b.flags))
    if b.dicts and min(b.dicts) >= DICT:
        return raw
    files = {name: data for name, _, data in b.nodes if not is_data(name)}
    links = {name: streams(data) for name, data in files.items()}
    every = [x for v in links.values() for x in v]
    new = {}
    where = {}
    for name, _, data in b.nodes:
        if name.endswith('.resS'):
            new[name], where[name] = reorder(name, data, every)
    for name, data in files.items():
        out = bytearray(data)
        for at, fmt, off, _, res, asset in links[name]:
            if res not in where:
                raise Refuse('%s has its data in %s, which is not in the bundle' % (asset, res))
            struct.pack_into(fmt, out, at, where[res][off])
        new[name] = [bytes(out)]

    parts, table, pos = [], [], 0
    for name, flags, data in b.nodes:
        mine = new.get(name) or [bytes(data)]
        mine = [p[i:i + BLOCK] for p in mine for i in range(0, len(p), BLOCK)]
        size = sum(map(len, mine))
        table.append(struct.pack('>qqI', pos, size, flags) + name.encode() + b'\0')
        parts += mine
        pos += size

    def squeeze(part):
        return PROPS + lzma.compress(part, format=lzma.FORMAT_RAW, filters=[FILTER])
    with ThreadPoolExecutor(THREADS) as ex:                 # the biggest first, so none is left to the end alone
        jobs = {i: ex.submit(squeeze, parts[i]) for i in sorted(range(len(parts)), key=lambda i: -len(parts[i]))}
        packed = [jobs[i].result() for i in range(len(parts))]

    info = bytes(16) + struct.pack('>i', len(parts))
    info += b''.join(struct.pack('>IIH', len(p), len(c), 0x41) for p, c in zip(parts, packed))      # LZMA, streamed
    info += struct.pack('>i', len(table)) + b''.join(table)
    start = (len(b.head) + 20 + 15) // 16 * 16
    pad = bytes(-(start + len(info)) % 16) if b.flags & 0x200 else b''
    body = b''.join([info, pad] + packed)
    head = b.head + struct.pack('>qIII', start + len(body), len(info), len(info), b.flags & ~0x3f)  # info not packed
    return head.ljust(start, b'\0') + body


# ------------------------------------------------------------------ checking
def compare(old_raw, new_raw):
    """Every file and asset in the new bundle against the old one; stops at the first difference. Returns their number."""
    old, new = Bundle(old_raw), Bundle(new_raw)
    if old.head != new.head or [n[:2] for n in old.nodes] != [n[:2] for n in new.nodes]:
        raise Refuse('CHECK FAILED: the bundles do not hold the same files')
    a, b = ({name: data for name, _, data in x.nodes} for x in (old, new))
    count = 0
    for name in a:
        if name.endswith('.resS'):
            continue                                        # compared asset by asset, below
        if is_data(name):
            if a[name] != b[name]:
                raise Refuse('CHECK FAILED: %s differs' % name)
            continue
        la, lb = streams(a[name]), streams(b[name])
        ma, mb = bytearray(a[name]), bytearray(b[name])
        if len(la) != len(lb):
            raise Refuse('CHECK FAILED: %s has other links' % name)
        for x, y in zip(la, lb):
            if (x[0], x[1], x[3:]) != (y[0], y[1], y[3:]) or a[x[4]][x[2]:x[2] + x[3]] != b[y[4]][y[2]:y[2] + y[3]]:
                raise Refuse('CHECK FAILED: %s differs' % x[5])
            for m in (ma, mb):                              # the offsets are all that may differ in the rest
                struct.pack_into(x[1], m, x[0], 0)
        if ma != mb:
            raise Refuse('CHECK FAILED: %s differs' % name)
        count += len(la)
    return count


# ------------------------------------------------------------------ the .umod around it
def read_entries(path):
    with open(path, 'rb') as f:
        if f.read(4) != b'UMOD':
            raise Refuse('not a .umod file')
    with zipfile.ZipFile(path) as z:
        return [(i.filename, i.date_time, z.read(i)) for i in z.infolist()]


def write_umod(path, entries):
    """The zip as uMod writes it: marked as deflated, but at level 0, so in plain blocks. The zip reader in the game fails
    on really deflated ones (an OverflowException in InflaterHuffmanTree.BuildTree; the game then hangs while loading)."""
    with open(path, 'w+b') as f:
        f.write(b'UMOD' + bytes(8))
        with zipfile.ZipFile(f, 'w', zipfile.ZIP_DEFLATED, compresslevel=0) as z:
            for name, date, data in entries:
                z.writestr(zipfile.ZipInfo(name, date), data, zipfile.ZIP_DEFLATED, 0)
            last = z.infolist()[-1]
        f.seek(4)                                           # uMod notes how far it had written when the last entry began
        f.write(struct.pack('<Q', last.header_offset + 30 + len(last.filename.encode())))


def main():
    ap = argparse.ArgumentParser(description='Make a built .umod smaller without changing anything in it.')
    ap.add_argument('umod', nargs='?')
    ap.add_argument('--out')
    ap.add_argument('--backup', default=os.path.join(os.path.expanduser('~'), 'Holdfast mod backups'))
    args = ap.parse_args()
    src = os.path.abspath(args.umod or holdfast_paths.own_umod())
    if not os.path.isfile(src):
        ap.error('no such file: %s' % src)
    dst = os.path.abspath(args.out) if args.out else src
    if args.out and os.path.normcase(dst) == os.path.normcase(src):
        ap.error('--out is the original itself; leave it out to replace that one')
    backup = os.path.join(os.path.abspath(args.backup), os.path.basename(src))
    if not args.out and os.path.normcase(backup).startswith(os.path.normcase(os.path.join(os.path.dirname(src), ''))):
        ap.error('the backup folder is in the mod\'s own folder, which is uploaded whole; choose another')
    t0 = time.time()
    before = os.stat(src)
    print('%s: %.1f MB' % (src, before.st_size / 1e6), flush=True)
    tmp = dst + '.tmp'
    try:
        entries = read_entries(src)
        out, bundles, saved = [], 0, 0
        for name, date, data in entries:
            if is_bundle(data):
                new = pack(data)
                bundles += 1
                saved += max(0, len(data) - len(new))
                out.append((name, date, new if len(new) < len(data) else data))
            else:
                out.append((name, date, data))
        if not bundles:
            raise Refuse('no asset bundle in it')
        if saved < before.st_size * WORTH:                  # so a second run never puts the small one over the backup
            print('Nothing to gain: it was repacked already, or little in it repeats. Left as it is.')
            return 0
        print('packed in %.0f s; now reading it back and comparing' % (time.time() - t0), flush=True)
        write_umod(tmp, out)
        del out
        with zipfile.ZipFile(tmp) as z:
            if any(i.compress_type != zipfile.ZIP_DEFLATED or i.compress_size <= i.file_size for i in z.infolist()):
                raise Refuse('CHECK FAILED: the .umod is not packed the way the game reads it')
        again = read_entries(tmp)
        if [e[:2] for e in again] != [e[:2] for e in entries]:
            raise Refuse('CHECK FAILED: the .umod does not hold the same files')
        count = 0
        for (name, _, a), (_, _, b) in zip(entries, again):
            if is_bundle(a):
                count += compare(a, b)
            elif a != b:
                raise Refuse('CHECK FAILED: %s differs' % name)
        size = os.path.getsize(tmp)
        now = os.stat(src)
        if (now.st_size, now.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise Refuse('the original changed meanwhile (a new build?); run this again')
        if not args.out:
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            shutil.copy2(src, backup + '.tmp')
            os.replace(backup + '.tmp', backup)
        os.replace(tmp, dst)
    except (Refuse, zipfile.BadZipFile, OSError) as e:
        print('Nothing changed: %s' % e, file=sys.stderr)
        return 1
    finally:
        for left in (tmp, backup + '.tmp'):
            if os.path.exists(left):
                os.remove(left)
    print('the same: all %d textures and meshes with data of their own, and everything else' % count)
    print('%.1f MB -> %.1f MB (%.0f%% smaller), %.0f s' % (before.st_size / 1e6, size / 1e6,
                                                          100 - 100 * size / before.st_size, time.time() - t0))
    print('written: %s' % dst)
    if not args.out:
        print('the original: %s' % backup)
    return 0


if __name__ == '__main__':
    sys.exit(main())
