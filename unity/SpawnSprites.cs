// SPDX-License-Identifier: GPL-3.0-or-later
// Renders a spawn-menu picture for every CustomUniformDefinition in the mod and links it to the definition.
// Render-SpawnSprites.ps1 copies it to Assets/HoldfastTools/Editor in the SDK project (outside the mod's folder, so it is
// never built into the .umod) and runs it in batch mode:
//   Unity.exe -batchmode -projectPath <SDK project> -executeMethod SpawnSprites.RenderAll -quit -logFile <log>
//     -modFolder Assets/<mod> [-spritePrefix <text>] [-spriteNames <file>]
//
// How: the SDK's screenshot scene poses the old Humanoid British model with Idle.anim. That clip only drives a
// Humanoid avatar, while the new uniform model (ExampleCharacter_New.FBX) is a Generic rig, so the old model is posed
// off-screen and every bone's local rotation is copied by name onto the new uniform model and the SDK head (all three
// share the Holdfast skeleton's 69 bone names). The camera, field of view, light, reflected sky and the model's turn are
// the screenshot scene's. Output: 569x610 transparent PNGs like the SDK's British_ArmyLineInfantry_SpawnMenuSprite.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

public static class SpawnSprites
{
    const string Examples = "Assets/Holdfast Common/Model Examples";
    const string PosedModel = Examples + "/Character Modded Example/British_ArmyLineInfantry.FBX";
    const string IdleClip = Examples + "/Character and Weapon Screenshot Scene/Idle.anim";
    const string UniformModel = Examples + "/Character Model Reference Example/ExampleCharacter_New.FBX";
    const string HeadModel = Examples + "/Character Model Reference Example/ExampleHead_New.FBX";
    const int Width = 569, Height = 610, Supersample = 2;

    public static void RenderAll()
    {
        string modFolder = Arg("-modFolder", null), prefix = Arg("-spritePrefix", "");
        if (modFolder == null) throw new System.Exception("[spawn sprites] give -modFolder Assets/<mod>");
        string spriteFolder = modFolder + "/sprites";
        var names = Names(Arg("-spriteNames", null));
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.52f, 0.52f, 0.55f);

        // the screenshot scene's light and camera
        var light = new GameObject("Light").AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = 1.1f;
        light.shadows = LightShadows.Soft;
        light.transform.rotation = new Quaternion(-0.15825519f, -0.79702324f, 0.23684573f, -0.5325537f);
        SkyReflection();
        var cam = new GameObject("Camera").AddComponent<Camera>();
        cam.transform.position = new Vector3(0.087f, 1.448f, 1.61f);
        cam.transform.rotation = new Quaternion(0, 1, 0, 0);
        cam.fieldOfView = 60;
        cam.nearClipPlane = 0.05f;
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0, 0, 0, 0);

        // pose: sample Idle.anim on the Humanoid model
        var posedAsset = AssetDatabase.LoadAssetAtPath<GameObject>(PosedModel);
        var posed = (GameObject)Object.Instantiate(posedAsset);
        posed.transform.position = new Vector3(0, -50, 0);       // off-screen
        foreach (var r in posed.GetComponentsInChildren<Renderer>(true)) r.enabled = false;
        var animator = posed.GetComponent<Animator>();
        if (animator == null) animator = posed.AddComponent<Animator>();     // (Unity's fake null: no ?? here)
        if (animator.avatar == null) animator.avatar = AssetDatabase.LoadAllAssetsAtPath(PosedModel).OfType<Avatar>().First();
        animator.applyRootMotion = false;
        var clip = AssetDatabase.LoadAssetAtPath<AnimationClip>(IdleClip);
        // the editor's own clip sampling (what the Animation window uses); it drives a Humanoid avatar in edit mode
        AnimationMode.StartAnimationMode();
        AnimationMode.BeginSampling();
        AnimationMode.SampleAnimationClip(posed, clip, 0f);
        AnimationMode.EndSampling();
        var pose = new Dictionary<string, Quaternion>();
        foreach (var t in posed.GetComponentsInChildren<Transform>(true)) pose[t.name] = t.localRotation;
        AnimationMode.StopAnimationMode();

        // the figure: new uniform model + SDK head, posed, turned like the screenshot scene's model
        var figure = new GameObject("Figure");
        figure.transform.rotation = new Quaternion(0, -0.15097617f, 0, 0.98853743f);
        var body = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(UniformModel), figure.transform);
        var head = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(HeadModel), figure.transform);
        int copied = 0;
        foreach (var root in new[] { body, head })
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
                if (t != root.transform && pose.TryGetValue(t.name, out var q) && !t.GetComponent<Renderer>()) { t.localRotation = q; copied++; }
        Debug.Log("[spawn sprites] pose copied onto " + copied + " bones");
        SkinnedMeshRenderer uniform = null;
        foreach (var r in body.GetComponentsInChildren<SkinnedMeshRenderer>(true))
        {
            r.enabled = r.name == "Uniform_1_LOD0";
            r.updateWhenOffscreen = true;
            if (r.enabled) uniform = r;
        }
        foreach (var r in head.GetComponentsInChildren<SkinnedMeshRenderer>(true)) { r.enabled = r.name.EndsWith("_LOD0"); r.updateWhenOffscreen = true; }
        var sdkBones = uniform.bones;
        var byName = body.GetComponentsInChildren<Transform>(true).GroupBy(t => t.name).ToDictionary(g => g.Key, g => g.First());

        // one picture per uniform, linked from every definition that lists it first; a copy for the American Revolution
        // British faction (RevolutionFaction.cs) wears the picture of the British uniform it looks the same as
        Directory.CreateDirectory(spriteFolder);
        var rendered = new Dictionary<string, string>();
        foreach (var defPath in Directory.GetFiles(modFolder, "CustomUniformDefinition *.prefab").Select(p => p.Replace('\\', '/')).OrderBy(p => p))
        {
            var def = PrefabUtility.LoadPrefabContents(defPath);
            var comp = def.GetComponents<MonoBehaviour>().First(c => c != null && c.GetType().Name == "CustomClassUniformDefinition");
            var so = new SerializedObject(comp);
            var uniformName = so.FindProperty("uniforms").GetArrayElementAtIndex(0).stringValue;
            string pictureName, british = uniformName.Replace("Uniform-ARBritish-", "Uniform-British-");
            if (!names.TryGetValue(uniformName, out pictureName))
            {
                var of = british != uniformName && SameLook(modFolder, uniformName, british) ? british : uniformName;
                if (!names.TryGetValue(of, out pictureName))
                    pictureName = (of.EndsWith(" 0") ? of.Substring(0, of.Length - 2) : of).Replace("Uniform-", "").Replace(" ", "_");
            }
            pictureName = prefix + pictureName;
            if (!rendered.TryGetValue(pictureName, out var spritePath))
            {
                var uniformPrefab = AssetDatabase.LoadAssetAtPath<GameObject>(modFolder + "/" + uniformName + ".prefab");
                // the LOD0 renderer's whole material list (hands + uniform), in its slot order
                var renderers = uniformPrefab.GetComponentsInChildren<Renderer>(true);
                var lod0 = renderers.FirstOrDefault(r => r.name == "Uniform_1_LOD0");
                if (lod0 == null) lod0 = renderers.First();
                // its own mesh too, which may be another than the SDK model's (same bones and bind poses)
                var lod0Skinned = lod0 as SkinnedMeshRenderer;
                if (lod0Skinned != null && lod0Skinned.sharedMesh != null)
                {
                    uniform.sharedMesh = lod0Skinned.sharedMesh;
                    // its bones by their names, as the game binds them: a mesh may list them in another order than
                    // the SDK model's
                    uniform.bones = BonesByName(lod0Skinned.gameObject, byName, sdkBones);
                }
                uniform.sharedMaterials = lod0.sharedMaterials;
                spritePath = spriteFolder + "/" + pictureName + "_SpawnMenuSprite.png";
                Render(cam, spritePath);
                ImportAsSprite(spritePath);
                rendered[pictureName] = spritePath;
                Debug.Log("[spawn sprites] " + uniformName + " (" + string.Join(", ", lod0.sharedMaterials.Select(m => m.name)) + ") -> " + spritePath);
            }
            so.FindProperty("spawnMenuSprite").objectReferenceValue = AssetDatabase.LoadAssetAtPath<Sprite>(spritePath);
            so.ApplyModifiedPropertiesWithoutUndo();
            PrefabUtility.SaveAsPrefabAsset(def, defPath);
            PrefabUtility.UnloadPrefabContents(def);
            Debug.Log("[spawn sprites] " + defPath + " -> " + spritePath);
        }
        AssetDatabase.SaveAssets();
    }

    // The screenshot scene lights metal by the sky it reflects: Unity's default sky, through a realtime reflection probe
    // at 0.7. Without it metal that is all but black in its diffuse and has its colour in the specular (a bearskin's
    // brass plate) comes out black. The sky is rendered once into a cubemap, which a probe round the figure and the
    // scene's own reflection take.
    static void SkyReflection()
    {
        RenderSettings.skybox = AssetDatabase.GetBuiltinExtraResource<Material>("Default-Skybox.mat");
        var cube = new Cubemap(256, TextureFormat.RGBA32, true);
        var camGo = new GameObject("Sky camera");
        var skyCam = camGo.AddComponent<Camera>();
        skyCam.clearFlags = CameraClearFlags.Skybox;
        skyCam.cullingMask = 0;
        skyCam.transform.position = new Vector3(0, 1.5f, 0);
        bool ok = skyCam.RenderToCubemap(cube);
        cube.Apply(true);
        Object.DestroyImmediate(camGo);
        var probe = new GameObject("Sky reflection").AddComponent<ReflectionProbe>();
        probe.mode = ReflectionProbeMode.Custom;
        probe.customBakedTexture = cube;
        probe.size = new Vector3(10, 10, 10);
        probe.intensity = 0.7f;
        probe.transform.position = new Vector3(0, 1.5f, 0);
        RenderSettings.defaultReflectionMode = DefaultReflectionMode.Custom;
        RenderSettings.customReflectionTexture = cube;
        RenderSettings.reflectionIntensity = 0.7f;
        Debug.Log("[spawn sprites] the sky to reflect " + (ok ? "rendered" : "NOT rendered"));
    }

    static void Render(Camera cam, string path)
    {
        var rt = new RenderTexture(Width * Supersample, Height * Supersample, 24, RenderTextureFormat.ARGB32) { antiAliasing = 4 };
        cam.targetTexture = rt;
        // twice, keeping the second: a session's first render comes out without the normal map's shading (a
        // second render matches every later one)
        cam.Render();
        cam.Render();
        RenderTexture.active = rt;
        var big = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false);
        big.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
        big.Apply();
        cam.targetTexture = null;
        RenderTexture.active = null;
        rt.Release();
        // box-downsample, premultiplied so edges against the transparent background stay clean
        var src = big.GetPixels();
        var dst = new Color[Width * Height];
        for (int y = 0; y < Height; y++)
            for (int x = 0; x < Width; x++)
            {
                float r = 0, g = 0, b = 0, a = 0;
                for (int sy = 0; sy < Supersample; sy++)
                    for (int sx = 0; sx < Supersample; sx++)
                    {
                        var c = src[(y * Supersample + sy) * rt.width + x * Supersample + sx];
                        r += c.r * c.a; g += c.g * c.a; b += c.b * c.a; a += c.a;
                    }
                dst[y * Width + x] = a > 0 ? new Color(r / a, g / a, b / a, a / (Supersample * Supersample)) : new Color(0, 0, 0, 0);
            }
        var tex = new Texture2D(Width, Height, TextureFormat.RGBA32, false);
        tex.SetPixels(dst);
        tex.Apply();
        File.WriteAllBytes(path, tex.EncodeToPNG());
        Object.DestroyImmediate(big);
        Object.DestroyImmediate(tex);
        AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate);
    }

    // a uniform renderer's bones on the posed figure, by the names in its skinnedBonesString (the SDK model's own order
    // when it has none)
    static Transform[] BonesByName(GameObject go, Dictionary<string, Transform> byName, Transform[] fallback)
    {
        var c = go.GetComponents<MonoBehaviour>().FirstOrDefault(m => m != null && m.GetType().Name == "ClientModelRendererModOverload");
        var s = c != null ? new SerializedObject(c).FindProperty("skinnedBonesString").stringValue : null;
        if (string.IsNullOrEmpty(s)) return fallback;
        var names = s.Split(',').Select(n => n.Trim()).ToArray();
        var missing = names.Where(n => !byName.ContainsKey(n)).ToArray();
        if (missing.Length > 0) throw new System.Exception("[spawn sprites] " + go.name + ": bones not on the SDK model: " + string.Join(",", missing));
        return names.Select(n => byName[n]).ToArray();
    }

    // lines of "uniform = picture"
    static Dictionary<string, string> Names(string file)
    {
        var names = new Dictionary<string, string>();
        if (file != null)
            foreach (var line in File.ReadAllLines(file).Select(l => l.Split('=')).Where(l => l.Length == 2)) names[line[0].Trim()] = line[1].Trim();
        return names;
    }

    // whether two uniforms of the mod have the same LOD0 mesh and materials
    static bool SameLook(string modFolder, string one, string other)
    {
        var look = new[] { one, other }.Select(n => AssetDatabase.LoadAssetAtPath<GameObject>(modFolder + "/" + n + ".prefab")).ToArray();
        if (look.Any(g => g == null)) return false;
        var lod0 = look.Select(g => g.GetComponentsInChildren<SkinnedMeshRenderer>(true).FirstOrDefault(r => r.name.EndsWith("LOD0"))).ToArray();
        return lod0.All(r => r != null) && lod0[0].sharedMesh == lod0[1].sharedMesh && lod0[0].sharedMaterials.SequenceEqual(lod0[1].sharedMaterials);
    }

    static string Arg(string name, string fallback)
    {
        var args = System.Environment.GetCommandLineArgs();
        int i = System.Array.IndexOf(args, name);
        return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
    }

    static void ImportAsSprite(string path)
    {
        var imp = (TextureImporter)AssetImporter.GetAtPath(path);
        imp.textureType = TextureImporterType.Sprite;
        imp.spriteImportMode = SpriteImportMode.Single;
        imp.alphaIsTransparency = true;
        imp.mipmapEnabled = false;
        imp.SaveAndReimport();
    }
}
