// SPDX-License-Identifier: GPL-3.0-or-later
// Decodes the textures that ../stock_hat.py or ../umod_uniform.py found (stock_textures.json): the game's maps are crunched
// DXT, which only Unity reads. Run by Get-StockUniform.ps1:
//   Unity.exe -batchmode -projectPath <SDK project> -executeMethod StockTextures.Extract -quit -logFile <log>
//     -stockJobs <stock_textures.json> -stockOut <folder>
using System.IO;
using UnityEngine;

public static class StockTextures
{
    [System.Serializable] public class TexJob { public string name; public string file; public long offset; public int size; public int width; public int height; public int format; public int mips; public int cropX; public int cropY; public int cropW; public int cropH; }
    [System.Serializable] public class Jobs { public TexJob[] textures; }

    // Decodes each texture's tile (cropX/cropY from the bottom left, in texels of the full map) at full resolution, as it
    // is stored: no colour-space conversion (the texture and the render texture are both linear), point sampling, the
    // top mip. Writes stock-<name>.png (RGBA; a normal map comes out as the game stores it, DXT5nm: x in alpha, y in
    // green) and stock-<name>.rgba.gz (the same pixels raw, for Python) to -stockOut.
    public static void Extract()
    {
        var jobs = JsonUtility.FromJson<Jobs>(File.ReadAllText(Need("-stockJobs")));
        string folder = Need("-stockOut");
        Directory.CreateDirectory(folder);
        foreach (var j in jobs.textures)
        {
            var bytes = new byte[j.size];
            using (var f = new FileStream(j.file, FileMode.Open, FileAccess.Read))
            {
                f.Seek(j.offset, SeekOrigin.Begin);
                int got = 0;
                while (got < j.size)
                {
                    int n = f.Read(bytes, got, j.size - got);
                    if (n <= 0) throw new System.Exception("[stock textures] " + j.name + ": " + j.file + " ends early");
                    got += n;
                }
            }
            var tex = new Texture2D(j.width, j.height, (TextureFormat)j.format, j.mips, true);
            tex.LoadRawTextureData(bytes);
            tex.Apply(false, false);
            tex.filterMode = FilterMode.Point;
            var rt = RenderTexture.GetTemporary(j.cropW, j.cropH, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
            rt.filterMode = FilterMode.Point;
            Graphics.Blit(tex, rt, new Vector2((float)j.cropW / j.width, (float)j.cropH / j.height), new Vector2((float)j.cropX / j.width, (float)j.cropY / j.height));
            var prev = RenderTexture.active;
            RenderTexture.active = rt;
            var outT = new Texture2D(j.cropW, j.cropH, TextureFormat.RGBA32, false, true);
            outT.ReadPixels(new Rect(0, 0, j.cropW, j.cropH), 0, 0);
            outT.Apply();
            RenderTexture.active = prev;
            RenderTexture.ReleaseTemporary(rt);
            string path = Path.Combine(folder, "stock-" + j.name + ".png");
            File.WriteAllBytes(path, outT.EncodeToPNG());
            // and the same pixels raw (RGBA, rows from the top, gzipped)
            var px = outT.GetRawTextureData();
            using (var f = new FileStream(Path.Combine(folder, "stock-" + j.name + ".rgba.gz"), FileMode.Create))
            using (var z = new System.IO.Compression.GZipStream(f, System.IO.Compression.CompressionLevel.Optimal))
                for (int y = j.cropH - 1; y >= 0; y--) z.Write(px, y * j.cropW * 4, j.cropW * 4);
            Debug.Log(string.Format("[stock textures] {0}: {1}x{2} format {3}, tile {4},{5} {6}x{7} -> {8}", j.name, j.width, j.height, (TextureFormat)j.format, j.cropX, j.cropY, j.cropW, j.cropH, path));
            Object.DestroyImmediate(tex);
            Object.DestroyImmediate(outT);
        }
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
