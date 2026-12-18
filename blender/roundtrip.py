# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless Blender check: import the SDK's character FBX and export it again unchanged, so Unity can compare the result
with the original (unity/ModelRoundTrip.cs). If the bind poses survive, Blender can
build new uniform models for Holdfast's skeleton.
  blender --background --factory-startup --python blender/roundtrip.py -- <in.fbx> <out.fbx>
"""
import sys
import bpy

argv = sys.argv[sys.argv.index('--') + 1:]
src, out = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
# Keep the bones exactly as authored: no automatic re-orientation, Blender's default bone axes (Y along the bone).
bpy.ops.import_scene.fbx(filepath=src, use_anim=False, automatic_bone_orientation=False,
                         primary_bone_axis='Y', secondary_bone_axis='X', ignore_leaf_bones=False,
                         force_connect_children=False, use_custom_props=False)
arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
print('[roundtrip] blender %s' % bpy.app.version_string)
print('[roundtrip] armatures: %s' % ', '.join('%s (%d bones, scale %s)' % (a.name, len(a.data.bones), tuple(round(s, 4) for s in a.scale)) for a in arms))
for m in meshes:
    print('[roundtrip] mesh %-22s verts %6d groups %3d parent %s' % (m.name, len(m.data.vertices), len(m.vertex_groups), m.parent.name if m.parent else '-'))
print('[roundtrip] scene unit scale %s' % bpy.context.scene.unit_settings.scale_length)

# Export with the same conventions back: Z up / -Y forward like the SDK file, no leaf bones, same bone axes, no animation.
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={'ARMATURE', 'MESH'},
                         axis_forward='-Y', axis_up='Z', apply_unit_scale=True, apply_scale_options='FBX_SCALE_NONE',
                         global_scale=1.0, add_leaf_bones=False, primary_bone_axis='Y', secondary_bone_axis='X',
                         bake_anim=False, use_armature_deform_only=False, armature_nodetype='NULL',
                         mesh_smooth_type='FACE', use_mesh_modifiers=False, path_mode='STRIP')
print('[roundtrip] wrote %s' % out)
