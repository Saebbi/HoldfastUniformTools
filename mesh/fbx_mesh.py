# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal binary-FBX (7.x) reader, standard library only: lists a file's geometries and dumps one mesh's
per-corner positions and UVs (the first UV set) for mesh/uv_raster.py.
  python -I mesh/fbx_mesh.py <file.fbx>                         list geometries and axis settings
  python -I mesh/fbx_mesh.py <file.fbx> Uniform_1_LOD0 out.json  dump that model's mesh
The SDK's ExampleCharacter_New.FBX is Z-up, in centimetres, facing -Y, arms in a T-pose.
"""
import json, struct, sys, zlib

def read_fbx(path):
    data = open(path, 'rb').read()
    assert data[:21] == b'Kaydara FBX Binary  \x00', 'not a binary FBX'
    version = struct.unpack_from('<I', data, 23)[0]
    wide = version >= 7500
    def read_props(off, n):
        props = []
        for _ in range(n):
            t = chr(data[off]); off += 1
            if t == 'Y': props.append(struct.unpack_from('<h', data, off)[0]); off += 2
            elif t == 'C': props.append(bool(data[off])); off += 1
            elif t == 'I': props.append(struct.unpack_from('<i', data, off)[0]); off += 4
            elif t == 'F': props.append(struct.unpack_from('<f', data, off)[0]); off += 4
            elif t == 'D': props.append(struct.unpack_from('<d', data, off)[0]); off += 8
            elif t == 'L': props.append(struct.unpack_from('<q', data, off)[0]); off += 8
            elif t in 'fdlib':
                n_el, enc, clen = struct.unpack_from('<III', data, off); off += 12
                raw = data[off:off + clen]; off += clen
                if enc == 1: raw = zlib.decompress(raw)
                fmt = {'f': 'f', 'd': 'd', 'l': 'q', 'i': 'i', 'b': 'B'}[t]
                props.append(list(struct.unpack('<%d%s' % (n_el, fmt), raw)))
            elif t in 'SR':
                ln = struct.unpack_from('<I', data, off)[0]; off += 4
                v = data[off:off + ln]; off += ln
                props.append(v.decode('utf-8', 'replace') if t == 'S' else v)
            else: raise ValueError('unknown property type %r at %d' % (t, off))
        return props
    def read_node(off):
        if wide:
            end, nprops, plen = struct.unpack_from('<QQQ', data, off); off += 24
        else:
            end, nprops, plen = struct.unpack_from('<III', data, off); off += 12
        if end == 0: return None, off
        nlen = data[off]; off += 1
        name = data[off:off + nlen].decode('ascii'); off += nlen
        props = read_props(off, nprops); off += plen
        children = []
        null_len = 25 if wide else 13
        while off < end - null_len or (off < end and end - off > null_len):
            child, off2 = read_node(off)
            if child is None: off = off2; break
            children.append(child); off = off2
        return {'name': name, 'props': props, 'children': children}, end
    nodes, off = [], 27
    while off < len(data):
        node, off = read_node(off)
        if node is None: break
        nodes.append(node)
    return nodes

def child(node, name):
    for c in node['children']:
        if c['name'] == name: return c
    return None

def main():
    path = sys.argv[1]
    want = sys.argv[2] if len(sys.argv) > 2 else None
    out = sys.argv[3] if len(sys.argv) > 3 else None
    top = read_fbx(path)
    objects = next(n for n in top if n['name'] == 'Objects')
    conns = next(n for n in top if n['name'] == 'Connections')
    settings = next((n for n in top if n['name'] == 'GlobalSettings'), None)
    if settings:
        p70 = child(settings, 'Properties70')
        for p in p70['children']:
            if p['props'][0] in ('UpAxis', 'UpAxisSign', 'FrontAxis', 'FrontAxisSign', 'CoordAxis', 'CoordAxisSign', 'UnitScaleFactor'):
                print('GlobalSettings', p['props'][0], p['props'][-1])
    models = {n['props'][0]: n['props'][1].split('\x00')[0] for n in objects['children'] if n['name'] == 'Model'}
    geom_to_model = {}
    for c in conns['children']:
        if c['props'][0] == 'OO' and c['props'][2] in models: geom_to_model[c['props'][1]] = models[c['props'][2]]
    geoms = [n for n in objects['children'] if n['name'] == 'Geometry']
    for g in geoms:
        v = child(g, 'Vertices')
        print('geometry %-40s model %-28s verts %d' % (g['props'][1].split('\x00')[0], geom_to_model.get(g['props'][0], '?'), len(v['props'][0]) // 3 if v else 0))
    if not want: return
    g = next(g for g in geoms if want in geom_to_model.get(g['props'][0], '') or want in g['props'][1])
    verts = child(g, 'Vertices')['props'][0]
    pvi = child(g, 'PolygonVertexIndex')['props'][0]
    uvl = child(g, 'LayerElementUV')
    uv = child(uvl, 'UV')['props'][0]
    mapping = child(uvl, 'MappingInformationType')['props'][0]
    ref = child(uvl, 'ReferenceInformationType')['props'][0]
    uvi = child(uvl, 'UVIndex')['props'][0] if child(uvl, 'UVIndex') else None
    print('mapping', mapping, 'reference', ref, 'uv count', len(uv) // 2, 'corners', len(pvi))
    corners, polys, poly = [], [], []
    for k, vi in enumerate(pvi):
        end = vi < 0
        if end: vi = ~vi
        if mapping == 'ByPolygonVertex':
            ui = uvi[k] if ref == 'IndexToDirect' else k
        else:  # ByVertex / ByControlPoint
            ui = uvi[vi] if ref == 'IndexToDirect' else vi
        corners.append([verts[vi * 3], verts[vi * 3 + 1], verts[vi * 3 + 2], uv[ui * 2], uv[ui * 2 + 1]])
        poly.append(len(corners) - 1)
        if end: polys.append(poly); poly = []
    print('polygons', len(polys))
    if out:
        json.dump({'corners': corners, 'polys': polys}, open(out, 'w'))
        print('wrote', out)

main()
