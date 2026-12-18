// SPDX-License-Identifier: GPL-3.0-or-later
// First-person arms cut from a uniform's own LOD0, so that a player sees his own sleeves in first person (their lace,
// their cuffs) instead of the game's plain coloured ones.
//
// The game draws a player's arms in first person from a prefab of their own, FirstPerson-<faction>-<class> N, named in
// the spawn definition when its first-person model is Custom; the prefab's ClientFirstPersonItemModOverload names one
// renderer. The game's built-in arms (sharedassets9 "FirstPerson-None-None-1", NAWSleeve) are both arms from the
// shoulders down with the hands, skinned to 38 bones (the clavicles, the arms, the hands and the fingers), and the game
// binds them to its first-person rig by the names in the renderer's skinnedBonesString. These are cut the same way: the
// hands' submesh whole, and the uniform's triangles whose corners average at least 25% of their weight on arm bones
// (the sleeves from the shoulder seam down, the cuffs and their lace), on those 38 bones. Weight a kept corner has on
// any other bone (the chest's, at the shoulder seam) goes to the clavicle on its side.
//
// A library for editor scripts of yours: copy it to Assets/HoldfastTools/Editor in the SDK project (outside the mod's
// folder) and call Build, then SetDefinitions:
//   FirstPersonArms.Build(mod + "/Uniform-British-Guard 0.prefab", mod + "/FirstPerson-British-Guard 0.prefab",
//       mod + "/meshes/My_Guard_FirstPerson.asset", handMaterial, uniformMaterial, "[my mod]");
//   FirstPersonArms.SetDefinitions(mod, new[] { "Uniform-British-Guard 0" }, "FirstPerson-British-Guard 0", "[my mod]");
// Arms carry the faction of the uniform they are cut from, and can't serve two factions.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Unity.Collections;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

public static class FirstPersonArms
{
    public const string RendererName = "FirstPerson_1_LOD0";   // the renderer's name in the SDK's example and in the game's own
    const string OverloadScript = "Assets/Holdfast Nations At War - SDK/ModOverloads/ClientFirstPersonItemModOverload.cs";
    const float ArmWeight = 0.25f;   // a uniform triangle is part of the arms if its corners average this much weight on arm bones
    public static readonly string[] Bones = new[] { "L", "R" }.SelectMany(s => new[] { "Clavicle", "Shoulder", "Forearm", "Hand",
        "Finger0", "Finger01", "Finger02", "Finger1", "Finger11", "Finger12", "Finger2", "Finger21", "Finger22",
        "Finger3", "Finger31", "Finger32", "Finger4", "Finger41", "Finger42" }.Select(b => s + b)).ToArray();
    static bool IsArmBone(string name) { return Bones.Contains(name) && !name.EndsWith("Clavicle"); }
    // the renderer's box, in the uniform meshes' space: as wide as the arms in the bind pose, as tall as the whole figure,
    // and reaching 0.86 m in front as the game's own first-person sleeves' box does (in game the arms are held out in front
    // of the camera), so they are never culled
    static readonly Bounds Box = new Bounds(new Vector3(0, -0.08f, -0.04f), new Vector3(1.76f, 1.56f, 1.88f));

    // Writes the prefab at prefabPath and its mesh at meshPath from the uniform prefab at uniformPath: a copy of that
    // prefab cut down to its LOD0 renderer, whose mesh keeps the hands' submesh (handMat's) whole and the uniform's
    // (uniformMat's) arm triangles. Returns a report.
    public static string Build(string uniformPath, string prefabPath, string meshPath, Material handMat, Material uniformMat, string tag)
    {
        var script = AssetDatabase.LoadAssetAtPath<MonoScript>(OverloadScript);
        var fpType = script != null ? script.GetClass() : null;
        if (fpType == null) throw new System.Exception(tag + " no ClientFirstPersonItemModOverload at " + OverloadScript);
        var uniform = AssetDatabase.LoadAssetAtPath<GameObject>(uniformPath);
        if (uniform == null) throw new System.Exception(tag + " no " + uniformPath);
        // a copy of the uniform prefab, cut down to its LOD0 renderer (which keeps its settings and renderer overload); the
        // uniform overload on the root makes way for a first-person one
        var root = (GameObject)Object.Instantiate(uniform);
        try
        {
            var lod0 = root.GetComponentsInChildren<SkinnedMeshRenderer>(true).First(r => r.name.EndsWith("LOD0"));
            var names = BoneNames(lod0.gameObject).Select(n => n.Trim()).ToArray();
            string report;
            var mesh = SaveMesh(Cut(lod0.sharedMesh, names, lod0.sharedMaterials, handMat, uniformMat,
                Path.GetFileNameWithoutExtension(meshPath), tag, out report), meshPath);
            foreach (var c in root.transform.Cast<Transform>().ToArray())
                if (c != lod0.transform) Object.DestroyImmediate(c.gameObject);
            root.name = Path.GetFileNameWithoutExtension(prefabPath);
            lod0.gameObject.name = RendererName;
            lod0.sharedMesh = mesh;
            lod0.sharedMaterials = new[] { handMat, uniformMat };
            lod0.bones = new Transform[Bones.Length];   // bound by name in game, as the uniforms' are
            lod0.rootBone = null;
            lod0.localBounds = Box;
            var ro = new SerializedObject(lod0.GetComponents<MonoBehaviour>().First(m => m != null && m.GetType().Name == "ClientModelRendererModOverload"));
            ro.FindProperty("isSkinnedMeshRenderer").boolValue = true;
            ro.FindProperty("skinnedBonesString").stringValue = string.Join(",", Bones);
            ro.FindProperty("isSetup").boolValue = true;
            ro.ApplyModifiedPropertiesWithoutUndo();
            var uniformItem = root.GetComponents<MonoBehaviour>().First(m => m != null && m.GetType().Name == "ClientUniformItemModOverload");
            var ui = new SerializedObject(uniformItem);
            int playerClass = ui.FindProperty("playerClass").intValue, faction = ui.FindProperty("factionCountry").intValue;
            Object.DestroyImmediate(uniformItem);
            var fo = new SerializedObject(root.AddComponent(fpType));
            fo.FindProperty("playerClass").intValue = playerClass;
            fo.FindProperty("factionCountry").intValue = faction;
            var slots = fo.FindProperty("lodLevelRenderers");
            slots.arraySize = 1;
            slots.GetArrayElementAtIndex(0).stringValue = RendererName;
            fo.ApplyModifiedPropertiesWithoutUndo();
            PrefabUtility.SaveAsPrefabAsset(root, prefabPath);
            return string.Format("wrote {0}: {1}; {2} bones; bounds {3}", prefabPath, report, Bones.Length, mesh.bounds);
        }
        finally { Object.DestroyImmediate(root); }
    }

    // the hands (all of them) and the uniform's triangles on the arms, on the first-person bones only
    static Mesh Cut(Mesh src, string[] names, Material[] mats, Material handMat, Material uniformMat, string meshName, string tag, out string report)
    {
        if (names.Length != src.bindposes.Length) throw new System.Exception(tag + " first person: LOD0 names " + names.Length + " bones for " + src.bindposes.Length + " bind poses");
        int handSub = System.Array.IndexOf(mats, handMat), uniformSub = System.Array.IndexOf(mats, uniformMat);
        if (handSub < 0 || uniformSub < 0 || handSub >= src.subMeshCount || uniformSub >= src.subMeshCount)
            throw new System.Exception(tag + " first person: LOD0 has no hands' or no uniform's submesh");
        var missing = Bones.Where(b => !names.Contains(b)).ToArray();
        if (missing.Length > 0) throw new System.Exception(tag + " first person: LOD0 has no " + string.Join(",", missing));
        var newBone = names.Select(b => System.Array.IndexOf(Bones, b)).ToArray();   // LOD0 bone -> first-person bone, or -1
        int lClav = System.Array.IndexOf(Bones, "LClavicle"), rClav = System.Array.IndexOf(Bones, "RClavicle");
        var V = src.vertices;
        var bpv = src.GetBonesPerVertex();
        var bw = src.GetAllBoneWeights();
        var first = new int[V.Length];
        for (int i = 0, k = 0; i < V.Length; k += bpv[i], i++) first[i] = k;
        var armW = new float[V.Length];
        for (int i = 0; i < V.Length; i++)
            for (int j = 0; j < bpv[i]; j++) { var w = bw[first[i] + j]; if (IsArmBone(names[w.boneIndex])) armW[i] += w.weight; }
        var hands = src.GetTriangles(handSub);
        var cloth = src.GetTriangles(uniformSub);
        var keptCloth = new List<int>();
        for (int t = 0; t < cloth.Length; t += 3)
            if ((armW[cloth[t]] + armW[cloth[t + 1]] + armW[cloth[t + 2]]) / 3f >= ArmWeight)
                keptCloth.AddRange(new[] { cloth[t], cloth[t + 1], cloth[t + 2] });
        // the kept vertices, in the order they are first used
        var map = new Dictionary<int, int>();
        var order = new List<int>();
        System.Func<int, int> at = i => { int j; if (!map.TryGetValue(i, out j)) { j = order.Count; map[i] = j; order.Add(i); } return j; };
        var handTris = hands.Select(at).ToList();
        var clothTris = keptCloth.Select(at).ToList();
        int n = order.Count;
        var m = new Mesh { name = meshName, indexFormat = n > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        m.SetVertices(order.Select(i => V[i]).ToList());
        var nr = new List<Vector3>(); src.GetNormals(nr);
        if (nr.Count == V.Length) m.SetNormals(order.Select(i => nr[i]).ToList());
        var tg = new List<Vector4>(); src.GetTangents(tg);
        if (tg.Count == V.Length) m.SetTangents(order.Select(i => tg[i]).ToList());
        for (int ch = 0; ch < 8; ch++)
        {
            var uv = new List<Vector2>(); src.GetUVs(ch, uv);
            if (uv.Count == V.Length) m.SetUVs(ch, order.Select(i => uv[i]).ToList());
        }
        var col = new List<Color>(); src.GetColors(col);
        if (col.Count == V.Length) m.SetColors(order.Select(i => col[i]).ToList());
        var srcBind = src.bindposes;
        m.bindposes = Bones.Select(b => srcBind[System.Array.IndexOf(names, b)]).ToArray();
        var nbpv = new NativeArray<byte>(n, Allocator.Temp);
        var weights = new List<BoneWeight1>();
        int moved = 0;
        float movedMax = 0;
        for (int j = 0; j < n; j++)
        {
            int i = order[j];
            var acc = new Dictionary<int, float>();
            float other = 0;
            for (int q = 0; q < bpv[i]; q++)
            {
                var w = bw[first[i] + q];
                if (w.weight <= 0) continue;
                int b = newBone[w.boneIndex];
                if (b < 0) { b = V[i].x >= 0 ? rClav : lClav; other += w.weight; }   // +x is the figure's right
                float v; acc.TryGetValue(b, out v); acc[b] = v + w.weight;
            }
            if (other > 0) { moved++; movedMax = Mathf.Max(movedMax, other); }
            if (acc.Count == 0) acc[V[i].x >= 0 ? rClav : lClav] = 1;
            var top = acc.OrderByDescending(kv => kv.Value).Take(4).ToArray();
            float sum = top.Sum(kv => kv.Value);
            nbpv[j] = (byte)top.Length;
            foreach (var kv in top) weights.Add(new BoneWeight1 { boneIndex = kv.Key, weight = kv.Value / sum });
        }
        var nbw = new NativeArray<BoneWeight1>(weights.ToArray(), Allocator.Temp);
        m.SetBoneWeights(nbpv, nbw);
        nbpv.Dispose(); nbw.Dispose();
        for (int s = 0; s < src.blendShapeCount; s++)
            for (int f = 0; f < src.GetBlendShapeFrameCount(s); f++)
            {
                var dv = new Vector3[V.Length]; var dn = new Vector3[V.Length]; var dt = new Vector3[V.Length];
                src.GetBlendShapeFrameVertices(s, f, dv, dn, dt);
                m.AddBlendShapeFrame(src.GetBlendShapeName(s), src.GetBlendShapeFrameWeight(s, f),
                    order.Select(i => dv[i]).ToArray(), order.Select(i => dn[i]).ToArray(), order.Select(i => dt[i]).ToArray());
            }
        m.subMeshCount = 2;
        m.SetTriangles(handTris, 0, false);   // the hands first and the uniform second, as on the uniform's renderers
        m.SetTriangles(clothTris, 1, false);
        m.RecalculateBounds();
        var clothV = new HashSet<int>(keptCloth).Select(i => V[i]).ToArray();
        float inner = clothV.Length > 0 ? clothV.Min(p => Mathf.Abs(p.x)) : float.NaN;
        report = string.Format("{0} hand triangles; {1} of {2} uniform triangles (those averaging >= {3} weight on arm bones), " +
            "the sleeves reaching in to |x| {4:F3}; {5} vertices, {6} of them with up to {7:F2} of their weight moved from other " +
            "bones to a clavicle",
            hands.Length / 3, keptCloth.Count / 3, cloth.Length / 3, ArmWeight, inner, n, moved, movedMax);
        return m;
    }

    static string[] BoneNames(GameObject go)
    {
        var c = go.GetComponents<MonoBehaviour>().FirstOrDefault(m => m != null && m.GetType().Name == "ClientModelRendererModOverload");
        if (c == null) throw new System.Exception(go.name + " has no ClientModelRendererModOverload");
        return new SerializedObject(c).FindProperty("skinnedBonesString").stringValue.Split(',');
    }

    // a mesh that exists is refreshed in place, so that what uses it keeps it
    static Mesh SaveMesh(Mesh mesh, string path)
    {
        var existing = AssetDatabase.LoadAssetAtPath<Mesh>(path);
        if (existing == null) { AssetDatabase.CreateAsset(mesh, path); return mesh; }
        EditorUtility.CopySerialized(mesh, existing);
        existing.name = Path.GetFileNameWithoutExtension(path);
        EditorUtility.SetDirty(existing);
        Object.DestroyImmediate(mesh);
        return existing;
    }

    // Sets every spawn definition in modFolder that lists one of `uniforms` to first person Custom, with the arms' prefab
    // prefabName for each such uniform (the cuff and sleeve colours stay, unused). Returns the definitions it set.
    public static List<string> SetDefinitions(string modFolder, string[] uniforms, string prefabName, string tag)
    {
        var set = new List<string>();
        foreach (var defPath in Directory.GetFiles(modFolder, "CustomUniformDefinition *.prefab").Select(p => p.Replace('\\', '/')))
        {
            var def = PrefabUtility.LoadPrefabContents(defPath);
            try
            {
                var comp = def.GetComponents<MonoBehaviour>().FirstOrDefault(c => c != null && c.GetType().Name == "CustomClassUniformDefinition");
                if (comp == null) continue;
                var so = new SerializedObject(comp);
                var list = so.FindProperty("uniforms");
                var hits = Enumerable.Range(0, list.arraySize).Where(i => uniforms.Contains(list.GetArrayElementAtIndex(i).stringValue)).ToArray();
                if (hits.Length == 0) continue;
                foreach (var l in new[] { "firstPersons", "firstPersonModels", "firstPersonCuffColors", "firstPersonSleeveColors" })
                    if (so.FindProperty(l).arraySize != list.arraySize) throw new System.Exception(tag + " " + defPath + ": " + l + " doesn't match its uniforms");
                so.FindProperty("firstPersonModel").intValue = 0;   // FPModel.Custom
                foreach (int i in hits)
                {
                    so.FindProperty("firstPersons").GetArrayElementAtIndex(i).stringValue = prefabName;
                    so.FindProperty("firstPersonModels").GetArrayElementAtIndex(i).intValue = 0;
                }
                so.ApplyModifiedPropertiesWithoutUndo();
                PrefabUtility.SaveAsPrefabAsset(def, defPath);
                set.Add(defPath);
                Debug.Log(tag + " " + defPath + ": first person Custom, " + prefabName);
            }
            finally { PrefabUtility.UnloadPrefabContents(def); }
        }
        return set;
    }
}
