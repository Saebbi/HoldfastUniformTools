// SPDX-License-Identifier: GPL-3.0-or-later
// Puts every British uniform of a mod in the game's American Revolution British faction too (the SDK's own faction list stops
// before it). Add-RevolutionFaction.ps1 copies it to Assets/HoldfastTools/Editor in the SDK project (outside the mod's folder,
// so it is never built into the .umod) and runs it in batch mode:
//   Unity.exe -batchmode -projectPath <SDK project> -executeMethod RevolutionFaction.Build -quit -logFile <log>
//     -modFolder Assets/<mod>
//
// Build mirrors the British faction's spawn entries as they are: for each CustomUniformDefinition of faction 1 whose class the
// American Revolution British faction has,
//   Uniform-ARBritish-<Class> N.prefab       a copy of each Uniform-British-<Class> N it lists, for faction 11
//   FirstPerson-ARBritish-<Class> N.prefab   where the entry has first-person arms of its own: a copy of them, for faction 11,
//       numbered as the uniform (so entries that share theirs in the British faction have one each)
//   CustomUniformDefinition M.prefab         a copy of the entry on them: the same name, picture, instrument and the rest, the
//       faction 11 and the voice AR_British. An entry is known again by its uniform's name
// The meshes, materials, maps and pictures are the British ones', so this adds next to nothing to the .umod. Re-running
// refreshes everything in place (the GUIDs stay) and takes out what no British entry answers to any more. What it makes is
// marked in its .meta file (userData); anything without the mark, such as an ARBritish uniform of your own, is never
// touched: where one is in the way it stops.
//
// What the game does with them:
//   - it writes the entry's number and name on the loaded uniform AND on the loaded first-person arms, and finds both by the
//     faction written on those prefabs: neither can be shared between the factions, nor a uniform between two entries;
//   - a modded uniform takes its weapons from the faction's own first uniform of its class. The American Revolution British
//     faction lacks the classes in NotThere, so those would have no weapons: they are left out;
//   - an entry whose voice is None gets the voice with its faction's number. That is right for the old factions, but 11 is the
//     Frontlines' Australian one: these entries name AR_British (25), as the game's own uniforms of the faction do;
//   - a flag is found by the regiment's name alone, whatever the faction: the British entries' flag entries serve these too,
//     and must not be doubled.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

public static class RevolutionFaction
{
    const string Tag = "[revolution faction]", Mark = "HoldfastTools.RevolutionFaction";
    const int British = 1, ARBritish = 11;                              // the game's FactionCountry (the SDK's stops before 11)
    const int ARBritishVoice = 25;                                      // its VoiceLanguages.AR_British
    const string BritishUniform = "Uniform-British-", RevolutionUniform = "Uniform-ARBritish-", RevolutionArms = "FirstPerson-ARBritish-";
    // the classes the American Revolution British faction has none of
    static readonly Dictionary<int, string> NotThere = new Dictionary<int, string> { { 2, "NavalMarine" }, { 3, "NavalCaptain" },
        { 4, "NavalSailor" }, { 5, "NavalSailor2" }, { 7, "CoastGuard" }, { 13, "Customs" } };

    static string modFolder;

    class Entry { public string Path, Regiment; public string[] Uniforms; public int Class, Faction; }

    public static void Build()
    {
        modFolder = Need("-modFolder");
        var entries = Entries();
        var british = entries.Where(e => e.Faction == British).ToArray();
        var revolution = entries.Where(e => e.Faction == ARBritish && Made(e.Path)).ToList();
        if (british.Length == 0) throw new System.Exception(Tag + " no British spawn entries in " + modFolder);
        var shared = british.SelectMany(e => e.Uniforms.Select(u => new { Uniform = u, e.Path })).GroupBy(x => x.Uniform).FirstOrDefault(g => g.Count() > 1);
        if (shared != null) throw new System.Exception(Tag + " " + shared.Key + " is worn by " + string.Join(" and ", shared.Select(x => x.Path).ToArray()) + "; each entry needs a uniform of its own");

        var kept = new HashSet<string>();                               // every asset this made that is wanted
        int made = 0, n = 0;
        foreach (var e in british)
        {
            string cls;
            if (NotThere.TryGetValue(e.Class, out cls))
            {
                Debug.Log(Tag + " \"" + e.Regiment + "\" (" + e.Uniforms[0] + ") left out: the faction has no " + cls);
                continue;
            }
            var other = e.Uniforms.FirstOrDefault(u => !u.StartsWith(BritishUniform));
            if (other != null) throw new System.Exception(Tag + " " + e.Path + " wears " + other + ", not a British uniform");
            var suffixes = e.Uniforms.Select(u => u.Substring(BritishUniform.Length)).ToArray();
            foreach (var s in suffixes) kept.Add(Copy(BritishUniform + s, RevolutionUniform + s, "ClientUniformItemModOverload"));

            var old = revolution.FirstOrDefault(r => r.Uniforms.Contains(RevolutionUniform + suffixes[0]));
            string path = old != null ? old.Path : Free();
            var root = PrefabUtility.LoadPrefabContents(e.Path);
            try
            {
                root.name = Path.GetFileNameWithoutExtension(path);
                var so = Script(root, "CustomClassUniformDefinition");
                so.FindProperty("factionCountry").intValue = ARBritish;
                so.FindProperty("voiceLanguage").intValue = ARBritishVoice;
                var uniforms = so.FindProperty("uniforms");
                for (int i = 0; i < suffixes.Length; i++) uniforms.GetArrayElementAtIndex(i).stringValue = RevolutionUniform + suffixes[i];
                var arms = so.FindProperty("firstPersons");
                if (arms.arraySize > suffixes.Length) throw new System.Exception(Tag + " " + e.Path + " lists more first-person arms than uniforms");
                for (int i = 0; i < arms.arraySize; i++)
                {
                    var arm = arms.GetArrayElementAtIndex(i);
                    if (string.IsNullOrEmpty(arm.stringValue)) continue;
                    kept.Add(Copy(arm.stringValue, RevolutionArms + suffixes[i], "ClientFirstPersonItemModOverload"));
                    arm.stringValue = RevolutionArms + suffixes[i];
                }
                so.ApplyModifiedPropertiesWithoutUndo();
                PrefabUtility.SaveAsPrefabAsset(root, path);
            }
            finally { PrefabUtility.UnloadPrefabContents(root); }
            SetMark(path);
            kept.Add(path);
            n++;
            if (old == null) made++;
            Debug.Log(Tag + " " + path + (old == null ? " made" : " refreshed") + ": \"" + e.Regiment + "\" (class " + e.Class + ") on " +
                string.Join(", ", suffixes.Select(s => RevolutionUniform + s).ToArray()) + ", after " + e.Path);
        }

        // what no British entry answers to any more
        foreach (var path in Directory.GetFiles(modFolder, "*.prefab").Select(p => p.Replace('\\', '/')).Where(p => !kept.Contains(p) && Made(p)).ToArray())
        {
            if (!AssetDatabase.DeleteAsset(path)) throw new System.Exception(Tag + " could not take out " + path);
            Debug.Log(Tag + " taken out of the mod: " + path);
        }
        AssetDatabase.SaveAssets();
        Debug.Log(Tag + " done: " + n + " of the " + british.Length + " British entries in the American Revolution British faction too (" + made + " new)");
    }

    static bool Made(string path) { var i = AssetImporter.GetAtPath(path); return i != null && i.userData == Mark; }

    static void SetMark(string path)
    {
        var i = AssetImporter.GetAtPath(path);
        if (i.userData == Mark) return;
        i.userData = Mark;
        i.SaveAndReimport();
    }

    static List<Entry> Entries()
    {
        var list = new List<Entry>();
        foreach (var path in Directory.GetFiles(modFolder, "CustomUniformDefinition *.prefab").Select(p => p.Replace('\\', '/')).OrderBy(p => p.Length).ThenBy(p => p))
        {
            var root = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (root == null) throw new System.Exception(Tag + " could not load " + path);
            var so = Script(root, "CustomClassUniformDefinition");
            var uniforms = so.FindProperty("uniforms");
            if (uniforms.arraySize == 0) throw new System.Exception(Tag + " " + path + " lists no uniforms");
            list.Add(new Entry { Path = path, Uniforms = Enumerable.Range(0, uniforms.arraySize).Select(i => uniforms.GetArrayElementAtIndex(i).stringValue).ToArray(),
                Regiment = so.FindProperty("regimentName").stringValue, Class = so.FindProperty("playerClass").intValue, Faction = so.FindProperty("factionCountry").intValue });
        }
        return list;
    }

    // a uniform's or first-person arms' prefab under another name, for the American Revolution British faction. Returns its path
    static string Copy(string source, string name, string script)
    {
        string from = modFolder + "/" + source + ".prefab", path = modFolder + "/" + name + ".prefab";
        if (!File.Exists(from)) throw new System.Exception(Tag + " no " + from);
        if (File.Exists(path) && !Made(path)) throw new System.Exception(Tag + " " + path + " is there already and wasn't made by this; rename it or take it out first");
        var root = PrefabUtility.LoadPrefabContents(from);
        try
        {
            root.name = name;
            var so = Script(root, script);
            if (so.FindProperty("factionCountry").intValue != British) throw new System.Exception(Tag + " " + from + " is not the British faction's");
            so.FindProperty("factionCountry").intValue = ARBritish;
            so.ApplyModifiedPropertiesWithoutUndo();
            PrefabUtility.SaveAsPrefabAsset(root, path);
        }
        finally { PrefabUtility.UnloadPrefabContents(root); }
        SetMark(path);
        return path;
    }

    static string Free()
    {
        int n = 0;
        while (File.Exists(modFolder + "/CustomUniformDefinition " + n + ".prefab")) n++;
        return modFolder + "/CustomUniformDefinition " + n + ".prefab";
    }

    static SerializedObject Script(GameObject root, string type)
    {
        var c = root.GetComponents<MonoBehaviour>().FirstOrDefault(m => m != null && m.GetType().Name == type);
        if (c == null) throw new System.Exception(Tag + " " + root.name + " has no " + type);
        return new SerializedObject(c);
    }

    // a path or name given on the command line
    static string Need(string name)
    {
        var args = System.Environment.GetCommandLineArgs();
        int i = System.Array.IndexOf(args, name);
        if (i < 0 || i + 1 >= args.Length) throw new System.Exception("give " + name);
        return args[i + 1];
    }
}
