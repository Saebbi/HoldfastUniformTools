// SPDX-License-Identifier: GPL-3.0-or-later
// Rebuilds a flag's cloth the way the game builds its own flags.
//
// The SDK's Maltese flag cloth, which Add-Flag.ps1 copies, is an 18 x 18 grid whose Cloth constraints no longer fit its
// vertices: the 18 pinned points (maxDistance 0) lie on two diagonals, half of them out towards the fly, instead of
// along the hoist (the vertex order the coefficients were painted for has changed since). In game the colour hangs off
// the pike at odd angles. The game's British flag (British Flag Model, read from the game files) is a 25 x 25 grid at its
// full size with exactly the hoist column pinned, damping 0.4, world velocity scale 2.25 and world acceleration scale 0.5.
//
// This writes the mesh at -clothMesh: a 25 x 25 grid over the SDK cloth's area, scaled by -clothScale in the mesh itself
// (the cloth's transform stays at scale 1, as on the game's flags), mapped onto the same texture area as the SDK cloth, so
// the painted colour is unchanged. It puts the mesh on the cloth of the flag at -flagPrefab, replaces the Cloth component
// (so its particles follow the new mesh), pins the hoist column and takes the game's settings. Run by Add-Flag.ps1 after
// its own steps:
//   Unity.exe -batchmode -projectPath <SDK project> -executeMethod FlagCloth.Build -quit -logFile <log>
//     -flagPrefab Assets/<mod>/Flag_<regiment>_Regiment.prefab -clothMesh Assets/<mod>/meshes/<name>.asset -clothScale 1.5
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

public static class FlagCloth
{
    const string SdkClothGuid = "025770ada7b8ae44889b95d60cdb843e";   // ExampleFlag.FBX, mesh Flag_Maltese
    const int Columns = 25, Rows = 25;
    const float Damping = 0.4f, WorldVelocityScale = 2.25f, WorldAccelerationScale = 0.5f;

    public static void Build()
    {
        string flagPrefab = Need("-flagPrefab"), meshPath = Need("-clothMesh");
        string meshName = System.IO.Path.GetFileNameWithoutExtension(meshPath);
        float scale = Arg("-clothScale", 1.5f);
        var sdkPath = AssetDatabase.GUIDToAssetPath(SdkClothGuid);
        var sdk = AssetDatabase.LoadAllAssetsAtPath(sdkPath).OfType<Mesh>().First(m => m.name == "Flag_Maltese");
        var sv = sdk.vertices; var suv = sdk.uv; var sn = sdk.normals;

        // the SDK cloth is a flat grid: x from the fly (min) to the hoist (max), z from the bottom to the top, y constant;
        // its UVs are linear in x and z. Fit them so the new grid samples the texture exactly where the old one did.
        float x0 = sv.Min(p => p.x), x1 = sv.Max(p => p.x), z0 = sv.Min(p => p.z), z1 = sv.Max(p => p.z), y = sv.Average(p => p.y);
        float au, bu, av, bv;
        Fit(sv.Select(p => p.x).ToArray(), suv.Select(t => t.x).ToArray(), out au, out bu);
        Fit(sv.Select(p => p.z).ToArray(), suv.Select(t => t.y).ToArray(), out av, out bv);
        var normal = new Vector3(sn.Average(q => q.x), sn.Average(q => q.y), sn.Average(q => q.z)).normalized;
        Debug.Log(string.Format("[flag cloth] SDK cloth {0}: {1} vertices, x {2:F4}..{3:F4}, z {4:F4}..{5:F4}, u = {6:F4} + {7:F4} x, v = {8:F4} + {9:F4} z, normal {10:F3}",
            sdkPath, sv.Length, x0, x1, z0, z1, au, bu, av, bv, normal));

        // the new grid: row 0 at the top, column 0 at the hoist
        var verts = new Vector3[Columns * Rows];
        var uvs = new Vector2[verts.Length];
        var norms = new Vector3[verts.Length];
        for (int r = 0; r < Rows; r++)
            for (int c = 0; c < Columns; c++)
            {
                float x = Mathf.Lerp(x1, x0, (float)c / (Columns - 1));
                float z = Mathf.Lerp(z1, z0, (float)r / (Rows - 1));
                int i = r * Columns + c;
                verts[i] = new Vector3(x, y, z) * scale;
                uvs[i] = new Vector2(au + bu * x, av + bv * z);
                norms[i] = normal;
            }
        var tris = new System.Collections.Generic.List<int>();
        for (int r = 0; r < Rows - 1; r++)
            for (int c = 0; c < Columns - 1; c++)
            {
                int a = r * Columns + c, b = a + 1, d = a + Columns, e = d + 1;
                AddTri(tris, verts, a, b, e, normal);
                AddTri(tris, verts, a, e, d, normal);
            }
        var mesh = new Mesh { name = meshName, indexFormat = IndexFormat.UInt16 };
        mesh.vertices = verts; mesh.uv = uvs; mesh.normals = norms;
        mesh.SetTriangles(tris, 0);
        mesh.RecalculateTangents();
        mesh.RecalculateBounds();
        System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(meshPath));
        AssetDatabase.Refresh();
        var existing = AssetDatabase.LoadAssetAtPath<Mesh>(meshPath);
        if (existing == null) AssetDatabase.CreateAsset(mesh, meshPath);
        else { EditorUtility.CopySerialized(mesh, existing); existing.name = meshName; EditorUtility.SetDirty(existing); Object.DestroyImmediate(mesh); mesh = existing; }
        AssetDatabase.SaveAssets();

        // put it on the flag
        var root = PrefabUtility.LoadPrefabContents(flagPrefab);
        var old = root.GetComponentInChildren<Cloth>(true);
        var go = old.gameObject;
        var smr = go.GetComponent<SkinnedMeshRenderer>();
        var mf = go.GetComponent<MeshFilter>();
        go.transform.localScale = Vector3.one;
        smr.sharedMesh = mesh;
        smr.localBounds = mesh.bounds;
        if (mf != null) mf.sharedMesh = mesh;
        // a fresh Cloth takes its particles from the new mesh; keep the old one's settings, then the game's
        var keep = new
        {
            old.stretchingStiffness, old.bendingStiffness, old.useTethers, old.useGravity, old.externalAcceleration, old.randomAcceleration,
            old.friction, old.collisionMassScale, old.enableContinuousCollision, old.useVirtualParticles, old.clothSolverFrequency,
            old.sleepThreshold, old.selfCollisionDistance, old.selfCollisionStiffness, old.enabled
        };
        Object.DestroyImmediate(old);
        var cloth = go.AddComponent<Cloth>();
        cloth.stretchingStiffness = keep.stretchingStiffness; cloth.bendingStiffness = keep.bendingStiffness;
        cloth.useTethers = keep.useTethers; cloth.useGravity = keep.useGravity;
        cloth.externalAcceleration = keep.externalAcceleration; cloth.randomAcceleration = keep.randomAcceleration;
        cloth.friction = keep.friction; cloth.collisionMassScale = keep.collisionMassScale;
        cloth.enableContinuousCollision = keep.enableContinuousCollision; cloth.useVirtualParticles = keep.useVirtualParticles;
        cloth.clothSolverFrequency = keep.clothSolverFrequency; cloth.sleepThreshold = keep.sleepThreshold;
        cloth.selfCollisionDistance = keep.selfCollisionDistance; cloth.selfCollisionStiffness = keep.selfCollisionStiffness;
        cloth.enabled = keep.enabled;
        cloth.damping = Damping; cloth.worldVelocityScale = WorldVelocityScale; cloth.worldAccelerationScale = WorldAccelerationScale;

        // pin the hoist column (the vertices nearest the pike), free the rest
        var co = cloth.coefficients;
        if (co.Length != verts.Length) throw new System.Exception("[flag cloth] cloth has " + co.Length + " particles for " + verts.Length + " vertices");
        var cv = cloth.vertices.Length == co.Length ? cloth.vertices : verts;
        float hoist = cv.Max(p => p.x);
        int pinned = 0;
        for (int i = 0; i < co.Length; i++)
        {
            bool pin = Mathf.Abs(cv[i].x - hoist) < 1e-4f;
            co[i].maxDistance = pin ? 0f : float.MaxValue;
            co[i].collisionSphereDistance = 0f;
            if (pin) pinned++;
        }
        cloth.coefficients = co;
        if (pinned != Rows) throw new System.Exception("[flag cloth] pinned " + pinned + " particles, expected the " + Rows + " of the hoist column");
        PrefabUtility.SaveAsPrefabAsset(root, flagPrefab);
        PrefabUtility.UnloadPrefabContents(root);
        AssetDatabase.SaveAssets();
        Debug.Log(string.Format("[flag cloth] cloth {0}x{1} at x{2} ({3:F3} x {4:F3} m), {5} pinned along the hoist; damping {6}, world velocity {7}, world acceleration {8}",
            Columns, Rows, scale, (x1 - x0) * scale, (z1 - z0) * scale, pinned, Damping, WorldVelocityScale, WorldAccelerationScale));
    }

    // Unity's front faces wind clockwise, where Cross(b - a, c - a) points out of the face: keep the SDK cloth's side
    static void AddTri(System.Collections.Generic.List<int> t, Vector3[] v, int a, int b, int c, Vector3 n)
    {
        if (Vector3.Dot(Vector3.Cross(v[b] - v[a], v[c] - v[a]), n) >= 0) { t.Add(a); t.Add(b); t.Add(c); }
        else { t.Add(a); t.Add(c); t.Add(b); }
    }

    // least squares y = a + b x
    static void Fit(float[] x, float[] y, out float a, out float b)
    {
        double mx = x.Average(), my = y.Average(), sxx = 0, sxy = 0;
        for (int i = 0; i < x.Length; i++) { sxx += (x[i] - mx) * (x[i] - mx); sxy += (x[i] - mx) * (y[i] - my); }
        b = (float)(sxy / sxx); a = (float)(my - b * mx);
    }

    // a path or name given on the command line
    static string Need(string name)
    {
        var args = System.Environment.GetCommandLineArgs();
        int i = System.Array.IndexOf(args, name);
        if (i < 0 || i + 1 >= args.Length) throw new System.Exception("give " + name);
        return args[i + 1];
    }

    static float Arg(string name, float fallback)
    {
        var args = System.Environment.GetCommandLineArgs();
        int i = System.Array.IndexOf(args, name);
        float v;
        return i >= 0 && i + 1 < args.Length && float.TryParse(args[i + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out v) ? v : fallback;
    }
}
