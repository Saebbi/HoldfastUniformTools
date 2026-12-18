// SPDX-License-Identifier: GPL-3.0-or-later
// Checks that a model which went through Blender still fits the game's skeleton. Copy this file to
// Assets/HoldfastTools/Editor in the SDK project (outside the mod's folder) and run
//   Unity.exe -batchmode -projectPath <SDK project> -executeMethod ModelRoundTrip.Compare -quit -logFile <log>
//
// The game binds a uniform's mesh to its own skeleton by bone name, using the mesh's bind poses, so a model that went through
// Blender is usable only if its bind poses, its vertices (in mesh space) and the skeleton's rest pose still match the SDK
// original. Compares Uniform_1_LOD0 of the SDK's ExampleCharacter_New.FBX with the round trip that ../blender/roundtrip.py
// wrote to Assets/HoldfastTools/RoundTrip/ExampleCharacter_RT.fbx (imported with the original's settings).
using System.Linq;
using UnityEditor;
using UnityEngine;

public static class ModelRoundTrip
{
    const string Original = "Assets/Holdfast Common/Model Examples/Character Model Reference Example/ExampleCharacter_New.FBX";
    const string RoundTrip = "Assets/HoldfastTools/RoundTrip/ExampleCharacter_RT.fbx";

    public static void Compare()
    {
        var orig = (ModelImporter)AssetImporter.GetAtPath(Original);
        var rt = (ModelImporter)AssetImporter.GetAtPath(RoundTrip);
        if (rt == null) { Debug.LogError("[model] no round trip at " + RoundTrip); return; }
        rt.globalScale = orig.globalScale;
        rt.useFileScale = orig.useFileScale;
        rt.bakeAxisConversion = orig.bakeAxisConversion;
        rt.animationType = orig.animationType;
        rt.isReadable = true;
        rt.meshCompression = orig.meshCompression;
        rt.importAnimation = false;
        rt.materialImportMode = ModelImporterMaterialImportMode.None;
        rt.SaveAndReimport();
        Debug.Log(string.Format("[model] importer: globalScale {0} useFileScale {1} bakeAxisConversion {2} animationType {3}",
            orig.globalScale, orig.useFileScale, orig.bakeAxisConversion, orig.animationType));

        var a = AssetDatabase.LoadAssetAtPath<GameObject>(Original);
        var b = AssetDatabase.LoadAssetAtPath<GameObject>(RoundTrip);
        Report("original", a);
        Report("round trip", b);
        var ra = a.GetComponentsInChildren<SkinnedMeshRenderer>(true).First(r => r.name == "Uniform_1_LOD0");
        var rb = b.GetComponentsInChildren<SkinnedMeshRenderer>(true).FirstOrDefault(r => r.name == "Uniform_1_LOD0");
        if (rb == null) { Debug.LogError("[model] no Uniform_1_LOD0 in the round trip"); return; }
        Mesh ma = ra.sharedMesh, mb = rb.sharedMesh;
        Debug.Log(string.Format("[model] vertices {0} vs {1}; bones {2} vs {3}; bounds {4} vs {5}",
            ma.vertexCount, mb.vertexCount, ra.bones.Length, rb.bones.Length, ma.bounds, mb.bounds));

        // bind poses, matched by bone name
        float worstBind = 0; string worstBindBone = "";
        int missing = 0;
        for (int i = 0; i < ra.bones.Length; i++)
        {
            int j = System.Array.FindIndex(rb.bones, t => t.name == ra.bones[i].name);
            if (j < 0) { missing++; continue; }
            float d = MaxDiff(ma.bindposes[i], mb.bindposes[j]);
            if (d > worstBind) { worstBind = d; worstBindBone = ra.bones[i].name; }
        }
        Debug.Log(string.Format("[model] bind poses: worst difference {0:G4} ({1}); bones missing in the round trip: {2}", worstBind, worstBindBone, missing));

        // skeleton rest pose relative to the model root, matched by name
        float worstRest = 0; string worstRestBone = "";
        var tb = b.GetComponentsInChildren<Transform>(true).ToDictionary(t => t.name, t => t);
        foreach (var t in a.GetComponentsInChildren<Transform>(true))
        {
            if (t.GetComponent<Renderer>() || t == a.transform || !tb.TryGetValue(t.name, out var u)) continue;
            float d = MaxDiff(a.transform.worldToLocalMatrix * t.localToWorldMatrix, b.transform.worldToLocalMatrix * u.localToWorldMatrix);
            if (d > worstRest) { worstRest = d; worstRestBone = t.name; }
        }
        Debug.Log(string.Format("[model] skeleton rest pose: worst difference {0:G4} ({1})", worstRest, worstRestBone));

        // vertices in mesh space: nearest original vertex for a sample of round-trip vertices
        var va = ma.vertices; var vb = mb.vertices;
        float worstVert = 0;
        for (int k = 0; k < vb.Length; k += System.Math.Max(1, vb.Length / 400))
        {
            float best = float.MaxValue;
            foreach (var p in va) { float d = (p - vb[k]).sqrMagnitude; if (d < best) best = d; }
            worstVert = Mathf.Max(worstVert, Mathf.Sqrt(best));
        }
        Debug.Log(string.Format("[model] vertices: worst distance from a sampled round-trip vertex to the nearest original one {0:G4} (mesh units)", worstVert));
        Debug.Log(string.Format("[model] VERDICT {0}", worstBind < 1e-3f && worstVert < 1e-3f * Mathf.Max(1f, ma.bounds.size.magnitude) ? "bind poses and vertices match" : "MISMATCH"));
    }

    static void Report(string label, GameObject go)
    {
        var smr = go.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        Debug.Log(string.Format("[model] {0}: root '{1}' scale {2} rot {3}; renderers: {4}", label, go.name, go.transform.localScale,
            go.transform.localRotation.eulerAngles, string.Join(", ", smr.Select(r => r.name + "@" + r.transform.parent.name))));
    }

    static float MaxDiff(Matrix4x4 x, Matrix4x4 y)
    {
        float m = 0;
        for (int i = 0; i < 16; i++) m = Mathf.Max(m, Mathf.Abs(x[i] - y[i]));
        return m;
    }
}
