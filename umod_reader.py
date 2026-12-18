# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only decoder for Holdfast .umod packages (uMod 2.x).

A .umod is: 12-byte "UMOD" header + a zip with
  modinfo.dat        - mod name / version / description / author / uMod + Unity versions
  sharedassets.meta  - list of exported asset paths (the prefabs under Assets/<ModName>/)
  sharedassets.bin   - a UnityFS asset bundle (with type trees) holding everything

Nothing from the package is executed; this only parses bytes.
Used by inspect_umod.py.
"""
import io
import lzma
import struct
import zipfile


# ------------------------------------------------------------------ byte reader
class R:
    def __init__(self, d, e='>'):
        self.d = d; self.p = 0; self.e = e

    def _u(self, f, n):
        v = struct.unpack_from(self.e + f, self.d, self.p)[0]; self.p += n; return v

    def u8(self): v = self.d[self.p]; self.p += 1; return v
    def bool(self): return self.u8() != 0
    def i16(self): return self._u('h', 2)
    def u16(self): return self._u('H', 2)
    def i32(self): return self._u('i', 4)
    def u32(self): return self._u('I', 4)
    def i64(self): return self._u('q', 8)
    def u64(self): return self._u('Q', 8)
    def raw(self, n): v = self.d[self.p:self.p + n]; self.p += n; return v

    def cstr(self):
        end = self.d.index(b'\0', self.p)
        s = self.d[self.p:end].decode('utf-8', 'replace'); self.p = end + 1; return s

    def align(self, n=4): self.p = (self.p + n - 1) // n * n


# ------------------------------------------------------------------ umod container
def _read_7bit_str(d, p):
    n = 0; shift = 0
    while True:
        b = d[p]; p += 1
        n |= (b & 0x7f) << shift
        if not b & 0x80: break
        shift += 7
    return d[p:p + n].decode('utf-8', 'replace'), p + n


def read_umod(path):
    """Return dict(modinfo=..., assets=[...], bundle=bytes)."""
    with zipfile.ZipFile(path) as z:  # zipfile tolerates the 12-byte prefix
        info = z.read('modinfo.dat')
        meta = z.read('sharedassets.meta')
        bundle = z.read('sharedassets.bin')
    # modinfo: 'UMOD' + 8-byte mod id + 3 x int32, then 7 length-prefixed strings
    p = 24
    vals = []
    for _ in range(7):
        s, p = _read_7bit_str(info, p); vals.append(s)
    modinfo = dict(mod_id=info[4:12].hex(), umod_version=vals[0], unity_version=vals[1], export_format=vals[2],
                   name=vals[3], version=vals[4], description=vals[5], author=vals[6])
    root, p = _read_7bit_str(meta, 0)
    count = struct.unpack_from('<i', meta, p)[0]; p += 4
    assets = []
    for _ in range(count):
        s, p = _read_7bit_str(meta, p); assets.append(s)
    return dict(modinfo=modinfo, root=root, assets=assets, bundle=bundle)


# ------------------------------------------------------------------ UnityFS bundle
def lz4_block(src):
    dst = bytearray(); i = 0; n = len(src)
    while i < n:
        tok = src[i]; i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255: break
        dst += src[i:i + lit]; i += lit
        if i >= n: break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]; i += 1; ml += b
                if b != 255: break
        ml += 4
        st = len(dst) - off
        if off >= ml:
            dst += dst[st:st + ml]
        else:
            for k in range(ml): dst.append(dst[st + k])
    return bytes(dst)


def _decompress(raw, usize, comp):
    if comp == 0: return raw
    if comp in (2, 3): return lz4_block(raw)
    if comp == 1:
        props = raw[:5]; dsz = struct.unpack('<I', props[1:5])[0]
        lc = props[0] % 9; rem = props[0] // 9
        dec = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': dsz, 'lc': lc, 'lp': rem % 5, 'pb': rem // 5}])
        return dec.decompress(raw[5:], usize)
    raise ValueError('unsupported bundle compression %d' % comp)


def read_bundle(data):
    r = R(data)
    r.cstr(); fmt = r.u32(); r.cstr(); rev = r.cstr()
    r.i64(); csize = r.u32(); usize = r.u32(); flags = r.u32()
    if fmt >= 7: r.align(16)
    bi_raw = data[len(data) - csize:] if flags & 0x80 else r.raw(csize)
    bi = R(_decompress(bi_raw, usize, flags & 0x3f))
    bi.raw(16)
    blocks = [(bi.u32(), bi.u32(), bi.u16()) for _ in range(bi.i32())]
    nodes = [(bi.i64(), bi.i64(), bi.u32(), bi.cstr()) for _ in range(bi.i32())]
    if flags & 0x200: r.align(16)
    return r, blocks, nodes, rev


def extract_node(r, blocks, node):
    off, size = node[0], node[1]
    out = bytearray(); base = None; upos = 0; p = r.p
    for us, cs, bf in blocks:
        if upos + us > off and upos < off + size:
            if base is None: base = upos
            out += _decompress(r.d[p:p + cs], us, bf & 0x3f)
        p += cs; upos += us
        if upos >= off + size: break
    return bytes(out[off - base: off - base + size])


# ------------------------------------------------------------------ serialized file + type trees
_COMMON = ["AABB", "AnimationClip", "AnimationCurve", "AnimationState", "Array", "Base", "BitField", "bitset", "bool", "char", "ColorRGBA", "Component", "data", "deque", "double", "dynamic_array", "FastPropertyName", "first", "float", "Font", "GameObject", "Generic Mono", "GradientNEW", "GUID", "GUIStyle", "int", "list", "long long", "map", "Matrix4x4f", "MdFour", "MonoBehaviour", "MonoScript", "m_ByteSize", "m_Curve", "m_EditorClassIdentifier", "m_EditorHideFlags", "m_Enabled", "m_ExtensionPtr", "m_GameObject", "m_Index", "m_IsArray", "m_IsStatic", "m_MetaFlag", "m_Name", "m_ObjectHideFlags", "m_PrefabInternal", "m_PrefabParentObject", "m_Script", "m_StaticEditorFlags", "m_Type", "m_Version", "Object", "pair", "PPtr<Component>", "PPtr<GameObject>", "PPtr<Material>", "PPtr<MonoBehaviour>", "PPtr<MonoScript>", "PPtr<Object>", "PPtr<Prefab>", "PPtr<Sprite>", "PPtr<TextAsset>", "PPtr<Texture>", "PPtr<Texture2D>", "PPtr<Transform>", "Prefab", "Quaternionf", "Rectf", "RectInt", "RectOffset", "second", "set", "short", "size", "SInt16", "SInt32", "SInt64", "SInt8", "staticvector", "string", "TextAsset", "TextMesh", "Texture", "Texture2D", "Transform", "TypelessData", "UInt16", "UInt32", "UInt64", "UInt8", "unsigned int", "unsigned long long", "unsigned short", "vector", "Vector2f", "Vector3f", "Vector4f", "m_ScriptingClassIdentifier", "Gradient", "Type*", "int2_storage", "int3_storage", "BoundsInt", "m_CorrespondingSourceObject", "m_PrefabInstance", "m_PrefabAsset", "FileSize", "Hash128", "RenderingLayerMask"]
COMMON = {}
_o = 0
for _s in _COMMON:
    COMMON[_o] = _s; _o += len(_s) + 1


def _read_typetree(r, version):
    nn = r.i32(); sbs = r.i32()
    raw = []
    for _ in range(nn):
        r.u16(); lvl = r.u8(); tf = r.u8(); to = r.u32(); no = r.u32(); bs = r.i32(); r.i32(); meta = r.i32()
        if version >= 19: r.u64()
        raw.append((lvl, to, no, bs, meta, tf))
    sb = r.raw(sbs)

    def gs(o):
        if o & 0x80000000: return COMMON.get(o & 0x7fffffff, '<c%d>' % (o & 0x7fffffff))
        e = sb.index(b'\0', o); return sb[o:e].decode('utf-8', 'replace')
    return [dict(level=l, type=gs(t), name=gs(n), size=s, meta=m, flags=f) for l, t, n, s, m, f in raw]


def _read_stype(r, version, tt, is_ref):
    cid = r.i32()
    if version >= 16: r.bool()
    sidx = r.i16() if version >= 17 else -1
    if version >= 13:
        if (is_ref and sidx >= 0) or (version < 16 and cid < 0) or (version >= 16 and cid == 114):
            r.raw(16)
        r.raw(16)
    nodes = None; info = None
    if tt:
        nodes = _read_typetree(r, version)
        if version >= 21:
            if is_ref: info = (r.cstr(), r.cstr(), r.cstr())
            else: [r.i32() for _ in range(r.i32())]
    return dict(cid=cid, sidx=sidx, nodes=nodes, info=info)


def read_serialized(data):
    r = R(data)
    r.u32(); r.u32(); version = r.u32(); doff = r.u32(); endian = 1
    if version >= 9: endian = r.u8(); r.raw(3)
    if version >= 22: r.u32(); r.i64(); doff = r.i64(); r.i64()
    r.e = '>' if endian else '<'
    uver = r.cstr() if version >= 7 else ''
    plat = r.i32() if version >= 8 else 0
    tt = r.bool() if version >= 13 else True
    types = [_read_stype(r, version, tt, False) for _ in range(r.i32())]
    big = r.i32() if 7 <= version < 14 else 0
    objs = []
    for _ in range(r.i32()):
        if big: pid = r.i64()
        elif version < 14: pid = r.i32()
        else: r.align(4); pid = r.i64()
        st = (r.i64() if version >= 22 else r.u32()) + doff
        sz = r.u32(); tid = r.i32()
        cid = r.u16() if version < 16 else types[tid]['cid']
        if version < 11: r.u16()
        if 11 <= version < 17: r.i16()
        if version in (15, 16): r.u8()
        objs.append(dict(pid=pid, start=st, size=sz, tid=tid, cid=cid))
    if version >= 11:
        for _ in range(r.i32()):
            r.i32()
            if version < 14: r.i32()
            else: r.align(4); r.i64()
    externals = []
    for _ in range(r.i32()):
        if version >= 6: r.cstr()
        if version >= 5: r.raw(16); r.i32()
        externals.append(r.cstr())
    reftypes = [_read_stype(r, version, tt, True) for _ in range(r.i32())] if version >= 20 else []
    return dict(version=version, unity=uver, platform=plat, tt=tt, types=types, objs=objs,
                externals=externals, endian=r.e, reftypes=reftypes)


PRIM = {'SInt8': ('b', 1), 'UInt8': ('B', 1), 'char': ('B', 1), 'bool': ('?', 1), 'SInt16': ('h', 2), 'short': ('h', 2),
        'UInt16': ('H', 2), 'unsigned short': ('H', 2), 'SInt32': ('i', 4), 'int': ('i', 4), 'UInt32': ('I', 4),
        'unsigned int': ('I', 4), 'Type*': ('I', 4), 'SInt64': ('q', 8), 'long long': ('q', 8), 'UInt64': ('Q', 8),
        'unsigned long long': ('Q', 8), 'FileSize': ('Q', 8), 'float': ('f', 4), 'double': ('d', 8)}


def children_of(nodes):
    ch = [[] for _ in nodes]; st = []
    for i, n in enumerate(nodes):
        while st and nodes[st[-1]]['level'] >= n['level']: st.pop()
        if st: ch[st[-1]].append(i)
        st.append(i)
    return ch


class _Decoder:
    def __init__(self, reftypes):
        self.refs = {}
        for t in reftypes:
            if t['info'] and t['nodes']:
                k, ns, asm = t['info']
                e = dict(nodes=t['nodes'], ch=children_of(t['nodes']))
                self.refs[(k, ns, asm)] = e
                self.refs[(k, ns, asm.replace('.dll', ''))] = e
        self.reg_depth = 0

    def read(self, nodes, ch, i, r):
        n = nodes[i]; t = n['type']; align = bool(n['meta'] & 0x4000)
        if t == 'ManagedReferencesRegistry':
            if self.reg_depth > 0:
                return None  # nested registries are not serialized; the host object holds one flat registry
            self.reg_depth += 1
            try:
                v = {nodes[c]['name']: self.read(nodes, ch, c, r) for c in ch[i]}
            finally:
                self.reg_depth -= 1
        elif t in PRIM:
            f, s = PRIM[t]; v = struct.unpack_from(r.e + f, r.d, r.p)[0]; r.p += s
        elif t == 'string':
            ln = r.i32(); v = r.raw(ln).decode('utf-8', 'replace')
            if ch[i] and nodes[ch[i][0]]['meta'] & 0x4000: align = True
        elif t == 'TypelessData':
            ln = r.i32(); r.p += ln; v = '<%d bytes>' % ln
        elif ch[i] and nodes[ch[i][0]]['type'] == 'Array':
            arr = ch[i][0]
            if nodes[arr]['meta'] & 0x4000: align = True
            size = r.i32(); elem = ch[arr][1]; et = nodes[elem]['type']
            if et in PRIM and not ch[elem]:
                f, s = PRIM[et]
                if size > 64:
                    r.p += size * s; v = '<%d x %s>' % (size, et)
                else:
                    v = list(struct.unpack_from(r.e + str(size) + f, r.d, r.p)); r.p += size * s
                if nodes[elem]['meta'] & 0x4000: r.align(4)
            else:
                v = [self.read(nodes, ch, elem, r) for _ in range(size)]
        elif t == 'ReferencedObject':
            v = {}
            for c in ch[i]:
                cn = nodes[c]
                if cn['type'] == 'ReferencedObjectData':
                    ty = v.get('type') or {}
                    if not ty.get('class'):
                        v['data'] = None
                    else:
                        key = (ty['class'], ty.get('ns', ''), ty.get('asm', ''))
                        rt = self.refs.get(key) or self.refs.get((key[0], key[1], key[2].replace('.dll', '')))
                        if rt is None: raise ValueError('unknown managed reference type %r' % (ty,))
                        v['data'] = self.read(rt['nodes'], rt['ch'], 0, r)
                else:
                    v[cn['name']] = self.read(nodes, ch, c, r)
        else:
            v = {nodes[c]['name']: self.read(nodes, ch, c, r) for c in ch[i]}
        if align: r.align(4)
        return v


CLASS = {1: 'GameObject', 4: 'Transform', 21: 'Material', 23: 'MeshRenderer', 28: 'Texture2D', 33: 'MeshFilter',
         43: 'Mesh', 48: 'Shader', 65: 'BoxCollider', 114: 'MonoBehaviour', 115: 'MonoScript', 137: 'SkinnedMeshRenderer',
         142: 'AssetBundle', 183: 'Cloth', 213: 'Sprite'}


_VFMT = {0: ('f', 4), 1: ('e', 2), 2: ('B', 1), 3: ('b', 1), 4: ('H', 2), 5: ('h', 2), 6: ('B', 1), 7: ('b', 1),
         8: ('H', 2), 9: ('h', 2), 10: ('I', 4), 11: ('i', 4)}


class _OffsetDecoder(_Decoder):
    """Like _Decoder, but TypelessData comes back as {'off', 'len'} so raw vertex data can be read."""
    def read(self, nodes, ch, i, r):
        if nodes[i]['type'] == 'TypelessData':
            ln = r.i32(); off = r.p; r.p += ln
            if nodes[i]['meta'] & 0x4000:
                r.align(4)
            return dict(off=off, len=ln)
        return super().read(nodes, ch, i, r)


def mesh_positions(bundle_bytes, path_id):
    """Vertex positions of the Mesh with this path ID in a bundle (list of (x, y, z))."""
    r, blocks, nodes, rev = read_bundle(bundle_bytes)
    sf_node = [n for n in nodes if not n[3].endswith(('.resS', '.resource'))][0]
    data = extract_node(r, blocks, sf_node)
    sf = read_serialized(data)
    o = next(x for x in sf['objs'] if x['pid'] == path_id)
    t = sf['types'][o['tid']]
    rr = R(data, sf['endian']); rr.p = o['start']
    mesh = _OffsetDecoder(sf['reftypes']).read(t['nodes'], children_of(t['nodes']), 0, rr)
    vd = mesh['m_VertexData']; n = vd['m_VertexCount']; chans = vd['m_Channels']
    if vd['m_DataSize']['len']:
        buf = data[vd['m_DataSize']['off']:vd['m_DataSize']['off'] + vd['m_DataSize']['len']]
    else:
        sd = mesh['m_StreamData']
        res = [nd for nd in nodes if nd[3].endswith('.resS')]
        buf = extract_node(r, blocks, res[0])[sd['offset']:sd['offset'] + sd['size']]
    strides = {}
    for c in chans:
        if c['dimension']:
            strides[c['stream']] = max(strides.get(c['stream'], 0), c['offset'] + _VFMT[c['format']][1] * (c['dimension'] & 15))
    start, off = {}, 0
    for s in sorted(strides):   # streams follow each other, each 16-byte aligned
        start[s] = off
        off = (off + strides[s] * n + 15) & ~15
    c = chans[0]
    f = _VFMT[c['format']][0]
    return [struct.unpack_from('<' + f * 3, buf, start[c['stream']] + i * strides[c['stream']] + c['offset']) for i in range(n)]


def decode_bundle(bundle_bytes):
    """Return (objects, info). objects: {pathID: {'cls','cid','val'}}"""
    r, blocks, nodes, rev = read_bundle(bundle_bytes)
    sf_node = [n for n in nodes if not n[3].endswith(('.resS', '.resource'))][0]
    data = extract_node(r, blocks, sf_node)
    sf = read_serialized(data)
    if not sf['tt']:
        raise ValueError('bundle has no type trees; cannot decode')
    dec = _Decoder(sf['reftypes'])
    chs = {}
    rr = R(data, sf['endian'])
    objects = {}
    for o in sf['objs']:
        t = sf['types'][o['tid']]
        if o['tid'] not in chs: chs[o['tid']] = children_of(t['nodes'])
        rr.p = o['start']
        try:
            v = dec.read(t['nodes'], chs[o['tid']], 0, rr)
        except Exception as e:  # keep going; report the failure in the value
            v = {'<error>': repr(e)}
        objects[o['pid']] = dict(cls=CLASS.get(o['cid'], str(o['cid'])), cid=o['cid'], val=v)
    info = dict(unity=sf['unity'], platform=sf['platform'], externals=sf['externals'],
                nodes=[(n[3], n[1]) for n in nodes], bundle_unity=rev)
    return objects, info
