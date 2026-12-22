// SPDX-License-Identifier: GPL-3.0-or-later
// Makes the mod smaller at the end of every Build Mod, by running ../repack_umod.py on the finished .umod (it says how, and
// checks the result before it replaces anything). Add-RepackAfterBuild.ps1 puts this in the SDK project, with a text file
// beside it that says where Python and the script are.
//
// uMod calls this itself once the .umod is written, in the editor and in batch mode, and before the SDK copies the build to
// its Beta upload folder. Whatever goes wrong here, the build stays as uMod made it, which works as well; it is only bigger.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using UMod.BuildEngine;
using UMod.BuildEngine.Build;
using UnityEditor;
using UnityEngine;
using Debug = UnityEngine.Debug;

[UModBuildEnginePostProcessor]
public class RepackAfterBuild : BuildEnginePostProcessor
{
    const string Tag = "[repack] ";
    const string Settings = "Assets/HoldfastTools/Editor/RepackAfterBuild.txt";      // line 1: Python, line 2: the script

    public override void OnBuildEnginePostProcess(ModBuildResult result)
    {
        if (result == null || !result.Successful || result.BuiltModFile == null) return;
        var file = result.BuiltModFile.FullName;
        try
        {
            Repack(file);
        }
        catch (Exception e)
        {
            Failed(e.Message);
        }
        finally
        {
            if (!Application.isBatchMode) EditorUtility.ClearProgressBar();
        }
    }

    static void Repack(string file)
    {
        if (!File.Exists(file)) throw new FileNotFoundException("the build is not at " + file);
        var settings = File.ReadAllLines(Settings);
        if (settings.Length < 2 || !File.Exists(settings[0]) || !File.Exists(settings[1]))
            throw new FileNotFoundException("Python or repack_umod.py has moved; run Add-RepackAfterBuild.ps1 again");

        var start = new ProcessStartInfo(settings[0], "-I \"" + settings[1] + "\" \"" + file + "\"")
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true
        };
        var output = new StringBuilder();
        DataReceivedEventHandler keep = (s, e) => { if (e.Data != null) lock (output) output.AppendLine(e.Data); };
        var clock = Stopwatch.StartNew();
        using (var p = new Process { StartInfo = start })
        {
            p.OutputDataReceived += keep;
            p.ErrorDataReceived += keep;
            p.Start();
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            while (!p.WaitForExit(250))
            {
                if (Application.isBatchMode) continue;
                var t = (float)clock.Elapsed.TotalSeconds;
                if (!EditorUtility.DisplayCancelableProgressBar("Making the mod smaller",
                        "The build is done. Packing it again takes about two minutes (" + (int)t + " s). Cancel keeps it as it is.", 1 - 1 / (1 + t / 60)))
                    continue;
                p.Kill();
                p.WaitForExit();
                var left = file + ".tmp";                   // the half-written one: all in the upload folder is uploaded
                if (File.Exists(left)) File.Delete(left);
                Debug.LogWarning(Tag + "cancelled: the build is as uMod made it, not made smaller");
                return;
            }
            p.WaitForExit();                                // and for the last of the output
            string said;
            lock (output) said = output.ToString().Trim();
            if (p.ExitCode != 0) throw new Exception(said);
            Debug.Log(Tag + said.Replace("\r", "").Replace("\n", "\n" + Tag));
        }
    }

    static void Failed(string why)
    {
        Debug.LogError(Tag + "the build is fine, but was not made smaller: " + why);
        if (!Application.isBatchMode)
            EditorUtility.DisplayDialog("Making the mod smaller", "The build is fine, but it was not made smaller:\n\n" + why, "OK");
    }
}
