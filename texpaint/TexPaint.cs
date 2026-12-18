// SPDX-License-Identifier: GPL-3.0-or-later
// Recipe-driven texture repaint helpers (compiled by texpaint.ps1 via Add-Type; C# 5, .NET Framework, System.Drawing).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

public class TexImage
{
    public int W;
    public int H;
    public byte[] P; // BGRA, row-major, top row first

    static bool IsTga(string path) { return path.EndsWith(".tga", StringComparison.OrdinalIgnoreCase); }

    public static TexImage Load(string path)
    {
        if (IsTga(path)) return LoadTga(path);
        using (Bitmap src = new Bitmap(path))
        {
            Rectangle rect = new Rectangle(0, 0, src.Width, src.Height);
            using (Bitmap b = src.Clone(rect, PixelFormat.Format32bppArgb))
            {
                TexImage img = new TexImage();
                img.W = b.Width; img.H = b.Height; img.P = new byte[b.Width * b.Height * 4];
                img.CopyFrom(b);
                return img;
            }
        }
    }

    public void CopyFrom(Bitmap b)
    {
        Rectangle rect = new Rectangle(0, 0, W, H);
        BitmapData d = b.LockBits(rect, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        for (int y = 0; y < H; y++)
            Marshal.Copy(new IntPtr(d.Scan0.ToInt64() + (long)y * d.Stride), P, y * W * 4, W * 4);
        b.UnlockBits(d);
    }

    public Bitmap ToBitmap()
    {
        Bitmap b = new Bitmap(W, H, PixelFormat.Format32bppArgb);
        Rectangle rect = new Rectangle(0, 0, W, H);
        BitmapData d = b.LockBits(rect, ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
        for (int y = 0; y < H; y++)
            Marshal.Copy(P, y * W * 4, new IntPtr(d.Scan0.ToInt64() + (long)y * d.Stride), W * 4);
        b.UnlockBits(d);
        return b;
    }

    public void Save(string path)
    {
        if (IsTga(path)) { SaveTga(path); return; }
        using (Bitmap b = ToBitmap()) b.Save(path, ImageFormat.Png);
    }

    // Uncompressed true-colour TGA (the SDK's specular maps). Alpha is kept as data, never premultiplied.
    public static TexImage LoadTga(string path)
    {
        byte[] f = File.ReadAllBytes(path);
        int idLen = f[0], cmapType = f[1], imgType = f[2];
        if (cmapType != 0 || imgType != 2) throw new Exception(path + ": only uncompressed true-colour TGA is supported (image type " + imgType + ")");
        int w = f[12] | (f[13] << 8), h = f[14] | (f[15] << 8), bpp = f[16], desc = f[17];
        if (bpp != 24 && bpp != 32) throw new Exception(path + ": " + bpp + " bits per pixel is not supported");
        bool topFirst = (desc & 0x20) != 0;
        int bytes = bpp / 8, off = 18 + idLen;
        TexImage img = new TexImage(); img.W = w; img.H = h; img.P = new byte[w * h * 4];
        for (int y = 0; y < h; y++)
        {
            int sy = topFirst ? y : h - 1 - y;
            for (int x = 0; x < w; x++)
            {
                int s = off + (sy * w + x) * bytes, d = (y * w + x) * 4;
                img.P[d] = f[s]; img.P[d + 1] = f[s + 1]; img.P[d + 2] = f[s + 2];
                img.P[d + 3] = bytes == 4 ? f[s + 3] : (byte)255;
            }
        }
        return img;
    }

    // 32-bit uncompressed, bottom row first, with a TGA 2.0 footer: the same layout as the SDK's BritishInfantry_Specular.tga.
    public void SaveTga(string path)
    {
        byte[] f = new byte[18 + W * H * 4 + 26];
        f[2] = 2;
        f[12] = (byte)(W & 255); f[13] = (byte)(W >> 8); f[14] = (byte)(H & 255); f[15] = (byte)(H >> 8);
        f[16] = 32; f[17] = 8;
        for (int y = 0; y < H; y++) Buffer.BlockCopy(P, (H - 1 - y) * W * 4, f, 18 + y * W * 4, W * 4);
        byte[] sig = Encoding.ASCII.GetBytes("TRUEVISION-XFILE.\0");
        Buffer.BlockCopy(sig, 0, f, f.Length - sig.Length, sig.Length);
        File.WriteAllBytes(path, f);
    }
}

public static class TexOps
{
    // ------------------------------------------------------------ colour helpers
    public static void RgbToHsv(double r, double g, double b, out double h, out double s, out double v)
    {
        double max = Math.Max(r, Math.Max(g, b)), min = Math.Min(r, Math.Min(g, b));
        v = max; double d = max - min; s = max <= 0 ? 0 : d / max;
        if (d <= 1e-9) { h = 0; return; }
        if (max == r) h = 60 * (((g - b) / d) % 6);
        else if (max == g) h = 60 * (((b - r) / d) + 2);
        else h = 60 * (((r - g) / d) + 4);
        if (h < 0) h += 360;
    }

    public static void HsvToRgb(double h, double s, double v, out double r, out double g, out double b)
    {
        h = ((h % 360) + 360) % 360;
        double c = v * s, x = c * (1 - Math.Abs((h / 60) % 2 - 1)), m = v - c;
        double r1 = 0, g1 = 0, b1 = 0;
        if (h < 60) { r1 = c; g1 = x; }
        else if (h < 120) { r1 = x; g1 = c; }
        else if (h < 180) { g1 = c; b1 = x; }
        else if (h < 240) { g1 = x; b1 = c; }
        else if (h < 300) { r1 = x; b1 = c; }
        else { r1 = c; b1 = x; }
        r = r1 + m; g = g1 + m; b = b1 + m;
    }

    static double HueDistance(double h, double lo, double hi)
    {
        bool inside = lo <= hi ? (h >= lo && h <= hi) : (h >= lo || h <= hi);
        if (inside) return 0;
        double d1 = Math.Abs(h - lo); d1 = Math.Min(d1, 360 - d1);
        double d2 = Math.Abs(h - hi); d2 = Math.Min(d2, 360 - d2);
        return Math.Min(d1, d2);
    }

    static double Smooth(double x)
    {
        if (x <= 0) return 0; if (x >= 1) return 1; return x * x * (3 - 2 * x);
    }

    static byte B(double x) { return (byte)Math.Max(0, Math.Min(255, Math.Round(x * 255))); }

    // Soft membership of a pixel in a hue/sat/val selection. With neutral=true, unsaturated pixels (dirt, shadow) match any hue.
    static double Weight(double h, double s, double v, double hLo, double hHi, double sMin, double vMin, double vMax)
    {
        return Weight(h, s, v, hLo, hHi, sMin, vMin, vMax, false);
    }

    static double Weight(double h, double s, double v, double hLo, double hHi, double sMin, double vMin, double vMax, bool neutral)
    {
        const double hueSoft = 12, satSoft = 0.08, valSoft = 0.05;
        double wh = 1 - Smooth(HueDistance(h, hLo, hHi) / hueSoft);
        if (neutral) wh = Math.Max(wh, 1 - Smooth((s - 0.08) / 0.1));
        double ws = Smooth((s - (sMin - satSoft)) / satSoft);
        double wv = Smooth((v - (vMin - valSoft)) / valSoft) * Smooth(((vMax + valSoft) - v) / valSoft);
        return wh * ws * wv;
    }

    static bool InRects(int x, int y, List<int[]> rects)
    {
        if (rects == null) return false;
        foreach (int[] r in rects)
            if (x >= r[0] && x < r[0] + r[2] && y >= r[1] && y < r[1] + r[3]) return true;
        return false;
    }

    static IEnumerable<int[]> Pixels(TexImage img, List<int[]> rects, List<int[]> exclude)
    {
        return Pixels(img, rects, exclude, null);
    }

    // only (optional): a per-pixel mask, e.g. one UV island, that the traversal is limited to
    static IEnumerable<int[]> Pixels(TexImage img, List<int[]> rects, List<int[]> exclude, bool[] only)
    {
        // de-duplicated traversal over the union of rects, minus exclusions
        bool[] seen = new bool[img.W * img.H];
        foreach (int[] r in rects)
        {
            int x0 = Math.Max(0, r[0]), y0 = Math.Max(0, r[1]);
            int x1 = Math.Min(img.W, r[0] + r[2]), y1 = Math.Min(img.H, r[1] + r[3]);
            for (int y = y0; y < y1; y++)
                for (int x = x0; x < x1; x++)
                {
                    int i = y * img.W + x;
                    if (seen[i]) continue; seen[i] = true;
                    if (only != null && !only[i]) continue;
                    if (InRects(x, y, exclude)) continue;
                    yield return new int[] { x, y, i * 4 };
                }
        }
    }

    // ------------------------------------------------------------ ops
    public static string Stats(TexImage img, int[] r)
    {
        int[] cnt = new int[18]; double[] sS = new double[18], sV = new double[18];
        int neutral = 0; double nV = 0; int total = 0;
        List<int[]> rs = new List<int[]>(); rs.Add(r);
        foreach (int[] p in Pixels(img, rs, null))
        {
            int o = p[2]; double h, s, v;
            RgbToHsv(img.P[o + 2] / 255.0, img.P[o + 1] / 255.0, img.P[o] / 255.0, out h, out s, out v);
            total++;
            if (s < 0.15) { neutral++; nV += v; continue; }
            int k = (int)(h / 20) % 18; cnt[k]++; sS[k] += s; sV[k] += v;
        }
        StringBuilder sb = new StringBuilder();
        sb.AppendFormat("rect [{0},{1},{2},{3}] px={4}  neutral(s<.15)={5} meanV={6:F2}\n", r[0], r[1], r[2], r[3], total, neutral, neutral > 0 ? nV / neutral : 0);
        for (int k = 0; k < 18; k++)
            if (cnt[k] > total * 0.003)
                sb.AppendFormat("   hue {0,3}-{1,3}: {2,6} px  meanS={3:F2} meanV={4:F2}\n", k * 20, k * 20 + 20, cnt[k], sS[k] / cnt[k], sV[k] / cnt[k]);
        return sb.ToString();
    }

    // Replace a colour family with a target colour, keeping the original shading (value relative to the selection's mean).
    public static string Recolor(TexImage img, List<int[]> rects, List<int[]> exclude, double hLo, double hHi, double sMin, double vMin, double vMax, Color target, double contrast, bool neutral)
    {
        return Recolor(img, rects, exclude, hLo, hHi, sMin, vMin, vMax, target, contrast, neutral, null);
    }

    public static string Recolor(TexImage img, List<int[]> rects, List<int[]> exclude, double hLo, double hHi, double sMin, double vMin, double vMax, Color target, double contrast, bool neutral, bool[] only)
    {
        double sum = 0, wsum = 0; int n = 0;
        List<int[]> sel = new List<int[]>();
        List<double> ws = new List<double>();
        foreach (int[] p in Pixels(img, rects, exclude, only))
        {
            int o = p[2]; double h, s, v;
            RgbToHsv(img.P[o + 2] / 255.0, img.P[o + 1] / 255.0, img.P[o] / 255.0, out h, out s, out v);
            double w = Weight(h, s, v, hLo, hHi, sMin, vMin, vMax, neutral);
            if (w <= 0) continue;
            sel.Add(p); ws.Add(w); sum += v * w; wsum += w; n++;
        }
        if (wsum <= 0) return "0 px";
        double refV = sum / wsum;
        double tr = target.R / 255.0, tg = target.G / 255.0, tb = target.B / 255.0;
        for (int k = 0; k < sel.Count; k++)
        {
            int o = sel[k][2]; double w = ws[k];
            double r0 = img.P[o + 2] / 255.0, g0 = img.P[o + 1] / 255.0, b0 = img.P[o] / 255.0, h, s, v;
            RgbToHsv(r0, g0, b0, out h, out s, out v);
            double scale = 1 + (v / refV - 1) * contrast;
            img.P[o + 2] = B(r0 + (tr * scale - r0) * w);
            img.P[o + 1] = B(g0 + (tg * scale - g0) * w);
            img.P[o] = B(b0 + (tb * scale - b0) * w);
        }
        return string.Format("{0} px (mean V {1:F2})", n, refV);
    }

    // Rotate the hue of a colour family (e.g. blue lace stripes -> red), optionally scaling saturation/value.
    public static string HueShift(TexImage img, List<int[]> rects, List<int[]> exclude, double hLo, double hHi, double sMin, double vMin, double vMax, double newHue, double sMul, double vMul)
    {
        return HueShift(img, rects, exclude, hLo, hHi, sMin, vMin, vMax, newHue, sMul, vMul, null);
    }

    public static string HueShift(TexImage img, List<int[]> rects, List<int[]> exclude, double hLo, double hHi, double sMin, double vMin, double vMax, double newHue, double sMul, double vMul, bool[] only)
    {
        int n = 0;
        foreach (int[] p in Pixels(img, rects, exclude, only))
        {
            int o = p[2]; double h, s, v;
            double r0 = img.P[o + 2] / 255.0, g0 = img.P[o + 1] / 255.0, b0 = img.P[o] / 255.0;
            RgbToHsv(r0, g0, b0, out h, out s, out v);
            double w = Weight(h, s, v, hLo, hHi, sMin, vMin, vMax);
            if (w <= 0) continue;
            double r1, g1, b1;
            HsvToRgb(newHue, Math.Min(1, s * sMul), Math.Min(1, v * vMul), out r1, out g1, out b1);
            img.P[o + 2] = B(r0 + (r1 - r0) * w);
            img.P[o + 1] = B(g0 + (g1 - g0) * w);
            img.P[o] = B(b0 + (b1 - b0) * w);
            n++;
        }
        return n + " px";
    }

    // Luminance-preserving tint of near-neutral pixels (e.g. white trousers -> grey).
    public static string Tint(TexImage img, List<int[]> rects, List<int[]> exclude, Color target, double strength, double sMax)
    {
        return Tint(img, rects, exclude, target, strength, sMax, null);
    }

    public static string Tint(TexImage img, List<int[]> rects, List<int[]> exclude, Color target, double strength, double sMax, bool[] only)
    {
        double sum = 0; int n = 0;
        foreach (int[] p in Pixels(img, rects, exclude, only))
        {
            int o = p[2];
            sum += (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0; n++;
        }
        if (n == 0) return "0 px";
        double refL = sum / n, tr = target.R / 255.0, tg = target.G / 255.0, tb = target.B / 255.0;
        foreach (int[] p in Pixels(img, rects, exclude, only))
        {
            int o = p[2]; double h, s, v;
            double r0 = img.P[o + 2] / 255.0, g0 = img.P[o + 1] / 255.0, b0 = img.P[o] / 255.0;
            RgbToHsv(r0, g0, b0, out h, out s, out v);
            double w = strength * (1 - Smooth((s - sMax) / 0.1));
            if (w <= 0) continue;
            double L = 0.299 * r0 + 0.587 * g0 + 0.114 * b0, k = L / refL;
            img.P[o + 2] = B(r0 + (tr * k - r0) * w);
            img.P[o + 1] = B(g0 + (tg * k - g0) * w);
            img.P[o] = B(b0 + (tb * k - b0) * w);
        }
        return string.Format("{0} px (mean L {1:F2})", n, refL);
    }

    // Make one UV island transparent: flood-fill the UV-map image from a seed (non-black = island), clip, dilate, set alpha 0.
    public static string AlphaIsland(TexImage img, TexImage uv, int seedX, int seedY, int[] clip, int dilate)
    {
        int n;
        bool[] mask = IslandMask(uv, seedX, seedY, clip, dilate, out n);
        if (mask == null) return "seed is not on an island";
        int m = 0;
        for (int i = 0; i < mask.Length; i++) if (mask[i]) { img.P[i * 4 + 3] = 0; m++; }
        return string.Format("island {0} px, transparent {1} px", n, m);
    }

    // Luminance-preserving recolour of one UV island (e.g. tarnished plate -> brass). contrast > 1 exaggerates the shading.
    public static string TintIsland(TexImage img, TexImage uv, int seedX, int seedY, int dilate, Color target, double strength, double contrast)
    {
        int n;
        bool[] mask = IslandMask(uv, seedX, seedY, null, dilate, out n);
        if (mask == null) return "seed is not on an island";
        double sum = 0; int cnt = 0;
        for (int i = 0; i < mask.Length; i++)
            if (mask[i]) { int o = i * 4; sum += (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0; cnt++; }
        double refL = sum / cnt, tr = target.R / 255.0, tg = target.G / 255.0, tb = target.B / 255.0;
        for (int i = 0; i < mask.Length; i++)
        {
            if (!mask[i]) continue;
            int o = i * 4;
            double r0 = img.P[o + 2] / 255.0, g0 = img.P[o + 1] / 255.0, b0 = img.P[o] / 255.0;
            double L = 0.299 * r0 + 0.587 * g0 + 0.114 * b0, k = 1 + (L / refL - 1) * contrast;
            img.P[o + 2] = B(r0 + (tr * k - r0) * strength);
            img.P[o + 1] = B(g0 + (tg * k - g0) * strength);
            img.P[o] = B(b0 + (tb * k - b0) * strength);
        }
        return string.Format("{0} px (mean L {1:F2})", cnt, refL);
    }

    // Darken the diffuse where the normal map is steep (edges of embossed relief), inside one UV island,
    // so raised designs read in the colour layer too. amount = max darkening, gain = slope sensitivity.
    public static string NormalDetail(TexImage img, TexImage normal, TexImage uv, int seedX, int seedY, int dilate, double amount, double gain)
    {
        int n;
        bool[] mask = IslandMask(uv, seedX, seedY, null, dilate, out n);
        if (mask == null) return "seed is not on an island";
        int cnt = 0;
        for (int i = 0; i < mask.Length; i++)
        {
            if (!mask[i]) continue;
            int o = i * 4;
            double nx = (normal.P[o + 2] - 128) / 128.0, ny = (normal.P[o + 1] - 128) / 128.0;
            double slope = Math.Sqrt(nx * nx + ny * ny), f = 1 - amount * Math.Min(1, slope * gain);
            img.P[o + 2] = B(img.P[o + 2] / 255.0 * f);
            img.P[o + 1] = B(img.P[o + 1] / 255.0 * f);
            img.P[o] = B(img.P[o] / 255.0 * f);
            cnt++;
        }
        return cnt + " px";
    }

    // Union of several UV islands (seeds given as x0,y0,x1,y1,...), each grown by dilate. invert: everything else.
    public static bool[] IslandsMask(TexImage uv, int[] seeds, int dilate, bool invert)
    {
        bool[] m = new bool[uv.W * uv.H];
        for (int k = 0; k + 1 < seeds.Length; k += 2)
        {
            int n;
            bool[] one = IslandMask(uv, seeds[k], seeds[k + 1], null, dilate, out n);
            if (one == null) throw new Exception("seed " + seeds[k] + "," + seeds[k + 1] + " is not on an island");
            for (int i = 0; i < m.Length; i++) if (one[i]) m[i] = true;
        }
        if (invert) for (int i = 0; i < m.Length; i++) m[i] = !m[i];
        return m;
    }

    // Flood-fill a UV island in the UV-map image from a seed: grey/white = island, black = gutter, green = border.
    public static bool[] IslandMask(TexImage uv, int seedX, int seedY, int[] clip, int dilate, out int filled)
    {
        int W = uv.W, H = uv.H;
        filled = 0;
        bool[] mask = new bool[W * H];
        Queue<int> q = new Queue<int>();
        // island interior = grey/white; black = gutter; green = island border (a barrier, so touching islands don't merge)
        Func<int, bool> island = delegate (int i)
        {
            int o = i * 4;
            int r = uv.P[o + 2], g = uv.P[o + 1], b = uv.P[o];
            bool green = g > r + 40 && g > b + 40;
            return !green && (0.299 * r + 0.587 * g + 0.114 * b) > 24;
        };
        int seed = seedY * W + seedX;
        if (!island(seed)) return null;
        mask[seed] = true; q.Enqueue(seed); int n = 0;
        while (q.Count > 0)
        {
            int i = q.Dequeue(); n++;
            int x = i % W, y = i / W;
            int[] nb = { i - 1, i + 1, i - W, i + W };
            bool[] ok = { x > 0, x < W - 1, y > 0, y < H - 1 };
            for (int k = 0; k < 4; k++)
            {
                if (!ok[k]) continue;
                int j = nb[k]; int jx = j % W, jy = j / W;
                if (mask[j]) continue;
                if (clip != null && (jx < clip[0] || jx >= clip[0] + clip[2] || jy < clip[1] || jy >= clip[1] + clip[3])) continue;
                if (!island(j)) continue;
                mask[j] = true; q.Enqueue(j);
            }
        }
        for (int d = 0; d < dilate; d++)
        {
            bool[] grow = (bool[])mask.Clone();
            for (int y = 1; y < H - 1; y++)
                for (int x = 1; x < W - 1; x++)
                {
                    int i = y * W + x;
                    if (mask[i]) continue;
                    if (clip != null && (x < clip[0] || x >= clip[0] + clip[2] || y < clip[1] || y >= clip[1] + clip[3])) continue;
                    if (mask[i - 1] || mask[i + 1] || mask[i - W] || mask[i + W]) grow[i] = true;
                }
            mask = grow;
        }
        filled = n;
        return mask;
    }

    // Bleed a UV island's edge colours outward by up to width pixels, over its own border line and the gutter, so
    // texture filtering and mipmaps don't pick up stale colours there after a recolour. Painted: the island's own
    // border line, and gutter pixels (dark in the UV map) closer to this island than to any other, so a narrow gutter
    // is shared fairly and other islands are never touched.
    // RGB only: the alpha channel is left as it is.
    public static string PadIsland(TexImage img, TexImage uv, int seedX, int seedY, int width)
    {
        int n;
        bool[] done = IslandMask(uv, seedX, seedY, null, 0, out n);
        if (done == null) return "seed is not on an island";
        int W = img.W, H = img.H, painted = 0;
        bool[] gutter = new bool[W * H], green = new bool[W * H];
        for (int i = 0; i < W * H; i++)
        {
            int o = i * 4, r = uv.P[o + 2], g = uv.P[o + 1], b = uv.P[o];
            green[i] = g > r + 40 && g > b + 40;
            gutter[i] = !green[i] && (0.299 * r + 0.587 * g + 0.114 * b) <= 24;
        }
        // this island's own border line: green pixels within 2 px of it (diagonal edges draw it 2 px thick)
        bool[] ownBorder = new bool[W * H];
        for (int y = 2; y < H - 2; y++)
            for (int x = 2; x < W - 2; x++)
            {
                int i = y * W + x;
                if (!green[i]) continue;
                for (int dy = -2; dy <= 2 && !ownBorder[i]; dy++)
                    for (int dx = -2; dx <= 2; dx++) if (done[i + dy * W + dx]) { ownBorder[i] = true; break; }
            }
        // distance (through gutter) from every other island: anything not gutter, not this island, not its border
        int[] dOther = new int[W * H];
        Queue<int> q = new Queue<int>();
        for (int y = 1; y < H - 1; y++)
            for (int x = 1; x < W - 1; x++)
            {
                int i = y * W + x;
                dOther[i] = int.MaxValue;
                if (gutter[i] || done[i] || ownBorder[i]) continue;
                dOther[i] = 0; q.Enqueue(i);
            }
        while (q.Count > 0)
        {
            int i = q.Dequeue(); int d = dOther[i] + 1;
            if (d > width + 1) continue;
            foreach (int j in new int[] { i - 1, i + 1, i - W, i + W })
                if (j > 0 && j < W * H && gutter[j] && dOther[j] > d) { dOther[j] = d; q.Enqueue(j); }
        }
        for (int step = 0; step < width; step++)
        {
            List<int> ring = new List<int>();
            for (int y = 1; y < H - 1; y++)
                for (int x = 1; x < W - 1; x++)
                {
                    int i = y * W + x;
                    if (done[i] || !(done[i - 1] || done[i + 1] || done[i - W] || done[i + W])) continue;
                    if (ownBorder[i] || (gutter[i] && dOther[i] > step + 1)) ring.Add(i);
                }
            byte[] col = new byte[ring.Count * 3];
            for (int k = 0; k < ring.Count; k++)
            {
                int i = ring[k]; double s0 = 0, s1 = 0, s2 = 0; int c = 0;
                foreach (int j in new int[] { i - 1, i + 1, i - W, i + W })
                    if (done[j]) { s0 += img.P[j * 4]; s1 += img.P[j * 4 + 1]; s2 += img.P[j * 4 + 2]; c++; }
                col[k * 3] = (byte)Math.Round(s0 / c); col[k * 3 + 1] = (byte)Math.Round(s1 / c); col[k * 3 + 2] = (byte)Math.Round(s2 / c);
            }
            for (int k = 0; k < ring.Count; k++)
            {
                int o = ring[k] * 4;
                img.P[o] = col[k * 3]; img.P[o + 1] = col[k * 3 + 1]; img.P[o + 2] = col[k * 3 + 2];
                done[ring[k]] = true;
            }
            painted += ring.Count;
        }
        return string.Format("island {0} px, padded {1} px", n, painted);
    }

    // Several UV islands (seeds x0,y0,x1,y1,...) with their share of the border lines and the gutter: every border or
    // gutter pixel nearer (in a straight line, as mipmaps blend) to them than to any other island, ties going to the
    // other island. Other islands and their share stay out however near, so an op limited to this never reaches their
    // padding.
    public static bool[] IslandsWithGutter(TexImage uv, int[] seeds)
    {
        int W = uv.W, H = uv.H;
        bool[] own = new bool[W * H];
        for (int k = 0; k + 1 < seeds.Length; k += 2)
        {
            int n;
            bool[] one = IslandMask(uv, seeds[k], seeds[k + 1], null, 0, out n);
            if (one == null) throw new Exception("seed " + seeds[k] + "," + seeds[k + 1] + " is not on an island");
            for (int i = 0; i < own.Length; i++) if (one[i]) own[i] = true;
        }
        // the other islands' insides: neither gutter (dark in the UV map) nor border line (green) nor these islands
        bool[] other = new bool[W * H], free = new bool[W * H];
        for (int i = 0; i < W * H; i++)
        {
            int o = i * 4, r = uv.P[o + 2], g = uv.P[o + 1], b = uv.P[o];
            bool green = g > r + 40 && g > b + 40;
            free[i] = green || (0.299 * r + 0.587 * g + 0.114 * b) <= 24;
            other[i] = !free[i] && !own[i];
        }
        double[] dOwn = SqDistance(own, W, H), dOther = SqDistance(other, W, H);
        bool[] m = new bool[W * H];
        for (int i = 0; i < W * H; i++) m[i] = own[i] || (free[i] && dOwn[i] < dOther[i]);
        return m;
    }

    // Squared straight-line distance from every pixel to the nearest pixel of src (exact; Felzenszwalb & Huttenlocher's
    // two passes of the 1-D lower envelope of parabolas). 1e20 where src is empty.
    static double[] SqDistance(bool[] src, int W, int H)
    {
        const double INF = 1e20;
        double[] d = new double[W * H];
        int n = Math.Max(W, H);
        double[] f = new double[n], o = new double[n], z = new double[n + 1];
        int[] v = new int[n];
        for (int x = 0; x < W; x++)
        {
            for (int y = 0; y < H; y++) f[y] = src[y * W + x] ? 0 : INF;
            Envelope(f, H, o, v, z);
            for (int y = 0; y < H; y++) d[y * W + x] = o[y];
        }
        for (int y = 0; y < H; y++)
        {
            for (int x = 0; x < W; x++) f[x] = d[y * W + x];
            Envelope(f, W, o, v, z);
            for (int x = 0; x < W; x++) d[y * W + x] = o[x];
        }
        return d;
    }

    static void Envelope(double[] f, int n, double[] d, int[] v, double[] z)
    {
        int k = 0; v[0] = 0; z[0] = double.NegativeInfinity; z[1] = double.PositiveInfinity;
        for (int q = 1; q < n; q++)
        {
            double s = ((f[q] + (double)q * q) - (f[v[k]] + (double)v[k] * v[k])) / (2.0 * q - 2.0 * v[k]);
            while (s <= z[k]) { k--; s = ((f[q] + (double)q * q) - (f[v[k]] + (double)v[k] * v[k])) / (2.0 * q - 2.0 * v[k]); }
            k++; v[k] = q; z[k] = s; z[k + 1] = double.PositiveInfinity;
        }
        k = 0;
        for (int q = 0; q < n; q++)
        {
            while (z[k + 1] < q) k++;
            d[q] = (double)(q - v[k]) * (q - v[k]) + f[v[k]];
        }
    }

    public static string AlphaRects(TexImage img, List<int[]> rects, List<int[]> exclude)
    {
        int n = 0;
        foreach (int[] p in Pixels(img, rects, exclude)) { img.P[p[2] + 3] = 0; n++; }
        return n + " px";
    }

    public static void CopyRect(TexImage img, int[] src, int dstX, int dstY)
    {
        byte[] tmp = new byte[src[2] * src[3] * 4];
        for (int y = 0; y < src[3]; y++)
            Buffer.BlockCopy(img.P, ((src[1] + y) * img.W + src[0]) * 4, tmp, y * src[2] * 4, src[2] * 4);
        for (int y = 0; y < src[3]; y++)
            Buffer.BlockCopy(tmp, y * src[2] * 4, img.P, ((dstY + y) * img.W + dstX) * 4, src[2] * 4);
    }

    // Fill a circle with a flat colour plus a little noise (to cover painted digits).
    public static void FillCircle(TexImage img, double cx, double cy, double radius, Color c, int noise, int seed)
    {
        FillCircle(img, cx, cy, radius, c, noise, seed, -1);
    }

    // alpha >= 0 also paints the alpha channel (for maps whose alpha is data, like the specular map's smoothness); -1 leaves it.
    public static void FillCircle(TexImage img, double cx, double cy, double radius, Color c, int noise, int seed, int alpha)
    {
        Random rnd = new Random(seed);
        for (int y = (int)(cy - radius - 1); y <= (int)(cy + radius + 1); y++)
            for (int x = (int)(cx - radius - 1); x <= (int)(cx + radius + 1); x++)
            {
                if (x < 0 || y < 0 || x >= img.W || y >= img.H) continue;
                double d = Math.Sqrt((x - cx) * (x - cx) + (y - cy) * (y - cy));
                double w = 1 - Smooth(d - radius + 0.5);
                if (w <= 0) continue;
                int o = (y * img.W + x) * 4, nz = noise > 0 ? rnd.Next(-noise, noise + 1) : 0;
                img.P[o + 2] = (byte)Math.Max(0, Math.Min(255, img.P[o + 2] + (c.R + nz - img.P[o + 2]) * w));
                img.P[o + 1] = (byte)Math.Max(0, Math.Min(255, img.P[o + 1] + (c.G + nz - img.P[o + 1]) * w));
                img.P[o] = (byte)Math.Max(0, Math.Min(255, img.P[o] + (c.B + nz - img.P[o]) * w));
                if (alpha >= 0) img.P[o + 3] = (byte)Math.Max(0, Math.Min(255, img.P[o + 3] + (alpha + nz - img.P[o + 3]) * w));
            }
    }

    // alpha >= 0: draw by coverage instead, blending the colour and the alpha channel separately, so a map whose
    // alpha is data (the specular map's smoothness) gets exactly that value under the letters. -1 draws as before.
    public static void Text(TexImage img, string text, string font, float emPx, bool bold, Color c, float cx, float cy, float angle, int alpha)
    {
        if (alpha < 0) { Text(img, text, font, emPx, bold, c, cx, cy, angle); return; }
        using (Bitmap b = new Bitmap(img.W, img.H, PixelFormat.Format32bppArgb))
        using (Graphics g = Graphics.FromImage(b))
        using (Font f = new Font(font, emPx, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel))
        {
            g.Clear(Color.Black);
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TranslateTransform(cx, cy);
            g.RotateTransform(angle);
            StringFormat sf = new StringFormat(); sf.Alignment = StringAlignment.Center; sf.LineAlignment = StringAlignment.Center;
            g.DrawString(text, f, Brushes.White, 0, 0, sf);
            g.Flush();
            TexImage cov = new TexImage(); cov.W = img.W; cov.H = img.H; cov.P = new byte[img.P.Length];
            cov.CopyFrom(b);
            for (int i = 0; i < img.P.Length; i += 4)
            {
                double w = cov.P[i + 2] / 255.0;
                if (w <= 0) continue;
                img.P[i + 2] = (byte)Math.Round(img.P[i + 2] + (c.R - img.P[i + 2]) * w);
                img.P[i + 1] = (byte)Math.Round(img.P[i + 1] + (c.G - img.P[i + 1]) * w);
                img.P[i] = (byte)Math.Round(img.P[i] + (c.B - img.P[i]) * w);
                img.P[i + 3] = (byte)Math.Round(img.P[i + 3] + (alpha - img.P[i + 3]) * w);
            }
        }
    }

    public static void Text(TexImage img, string text, string font, float emPx, bool bold, Color c, float cx, float cy, float angle)
    {
        using (Bitmap b = img.ToBitmap())
        using (Graphics g = Graphics.FromImage(b))
        using (Font f = new Font(font, emPx, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel))
        using (SolidBrush br = new SolidBrush(c))
        {
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TranslateTransform(cx, cy);
            g.RotateTransform(angle);
            StringFormat sf = new StringFormat(); sf.Alignment = StringAlignment.Center; sf.LineAlignment = StringAlignment.Center;
            g.DrawString(text, f, br, 0, 0, sf);
            g.Flush();
            img.CopyFrom(b);
        }
    }

    // ------------------------------------------------------------ taking a device off, embossing a new one

    // The pixels inside rects where a tangent-space normal map shows relief (|xy| > threshold), grown by dilate
    // pixels: the outline of an embossed device such as the shako plate's lion.
    // exclude rects are cleared after growing, so the mask can't creep into a neighbouring device.
    public static bool[] ReliefMask(TexImage normal, List<int[]> rects, double threshold, int dilate, List<int[]> exclude)
    {
        bool[] m = new bool[normal.W * normal.H];
        foreach (int[] p in Pixels(normal, rects, null))
        {
            int o = p[2];
            double nx = normal.P[o + 2] / 127.5 - 1, ny = normal.P[o + 1] / 127.5 - 1;
            if (Math.Sqrt(nx * nx + ny * ny) > threshold) m[o / 4] = true;
        }
        m = Grow(m, normal.W, normal.H, dilate);
        if (exclude != null)
            foreach (int[] r in exclude)
                for (int y = Math.Max(0, r[1]); y < Math.Min(normal.H, r[1] + r[3]); y++)
                    for (int x = Math.Max(0, r[0]); x < Math.Min(normal.W, r[0] + r[2]); x++) m[y * normal.W + x] = false;
        return m;
    }

    public static bool[] RectMask(TexImage img, List<int[]> rects, List<int[]> exclude)
    {
        return RectMask(img, rects, exclude, 256);
    }

    // alphaBelow (< 256): only the pixels in the rects whose alpha is below it (cut-outs such as shot holes)
    public static bool[] RectMask(TexImage img, List<int[]> rects, List<int[]> exclude, int alphaBelow)
    {
        bool[] m = new bool[img.W * img.H];
        foreach (int[] p in Pixels(img, rects, exclude)) if (img.P[p[2] + 3] < alphaBelow) m[p[2] / 4] = true;
        return m;
    }

    // m grown by steps pixels (4-connected), e.g. so an inpaint mask picked out by colour takes the marks' soft edges too
    public static bool[] Grow(bool[] m, int W, int H, int steps)
    {
        for (int d = 0; d < steps; d++)
        {
            bool[] g = (bool[])m.Clone();
            for (int y = 1; y < H - 1; y++)
                for (int x = 1; x < W - 1; x++)
                {
                    int i = y * W + x;
                    if (!m[i] && (m[i - 1] || m[i + 1] || m[i - W] || m[i + W])) g[i] = true;
                }
            m = g;
        }
        return m;
    }

    // Fill the masked pixels from the pixels around them (harmonic fill: each ends up the mean of its neighbours),
    // e.g. to take a device off a plate. donor [x,y,w,h] (optional): a plain patch of the same surface, so the fill
    // isn't smooth. copyGrain = false (the default in recipes): grain is synthesised to match the spread of the
    // donor's fine grain (pixel minus local mean), as blurred noise shared by all channels so it doesn't change the
    // hue. copyGrain = true: the donor's grain itself is laid over the fill, mirror-tiled (shows repeats on big fills).
    // alpha: fill the alpha channel too.
    public static string Inpaint(TexImage img, bool[] mask, int[] donor, bool alpha, int iterations, bool copyGrain)
    {
        return Inpaint(img, mask, donor, alpha, iterations, copyGrain, null);
    }

    // domain (null: everywhere): the fill draws only on pixels inside it, as if the rest weren't there, so a mask
    // that reaches into a gutter isn't darkened by a neighbouring island's padding beyond it. mask must lie inside it.
    public static string Inpaint(TexImage img, bool[] mask, int[] donor, bool alpha, int iterations, bool copyGrain, bool[] domain)
    {
        int W = img.W, H = img.H, ch = alpha ? 4 : 3;
        int[] pos = new int[W * H];
        List<int> idx = new List<int>();
        int bx = W, by = H, bx1 = -1, by1 = -1;
        for (int i = 0; i < mask.Length; i++)
        {
            pos[i] = -1;
            int x = i % W, y = i / W;
            if (!mask[i] || x == 0 || y == 0 || x == W - 1 || y == H - 1) continue;
            pos[i] = idx.Count; idx.Add(i);
            if (x < bx) bx = x; if (y < by) by = y; if (x > bx1) bx1 = x; if (y > by1) by1 = y;
        }
        if (idx.Count == 0) return "0 px";
        // start: inverse-distance mix of the nearest unmasked pixel left, right, above and below
        double[] v = new double[idx.Count * 4];
        int[] dxs = { -1, 1, 0, 0 }, dys = { 0, 0, -1, 1 };
        for (int k = 0; k < idx.Count; k++)
        {
            int x = idx[k] % W, y = idx[k] / W; double wsum = 0;
            for (int d = 0; d < 4; d++)
            {
                int cx = x, cy = y, dist = 0; bool found = false;
                while (true)
                {
                    cx += dxs[d]; cy += dys[d]; dist++;
                    if (cx < 0 || cy < 0 || cx >= W || cy >= H) break;
                    if (domain != null && !domain[cy * W + cx]) break;
                    if (pos[cy * W + cx] < 0) { found = true; break; }
                }
                if (!found) continue;
                double w = 1.0 / dist; int o = (cy * W + cx) * 4;
                for (int c = 0; c < ch; c++) v[k * 4 + c] += img.P[o + c] * w;
                wsum += w;
            }
            for (int c = 0; c < ch; c++) v[k * 4 + c] = wsum > 0 ? v[k * 4 + c] / wsum : img.P[idx[k] * 4 + c];
        }
        // relax (Gauss-Seidel)
        int[] nb = { -1, 1, -W, W };
        if (domain == null)
            for (int it = 0; it < iterations; it++)
                for (int k = 0; k < idx.Count; k++)
                    for (int c = 0; c < ch; c++)
                    {
                        double s = 0;
                        for (int d = 0; d < 4; d++) { int j = idx[k] + nb[d], q = pos[j]; s += q >= 0 ? v[q * 4 + c] : img.P[j * 4 + c]; }
                        v[k * 4 + c] = s / 4;
                    }
        else
        {
            // only the neighbours inside the domain count (a pixel with none keeps its start value)
            int[] use = new int[idx.Count * 4]; int[] cnt = new int[idx.Count];
            for (int k = 0; k < idx.Count; k++)
                for (int d = 0; d < 4; d++) { int j = idx[k] + nb[d]; if (domain[j]) use[k * 4 + cnt[k]++] = j; }
            for (int it = 0; it < iterations; it++)
                for (int k = 0; k < idx.Count; k++)
                {
                    if (cnt[k] == 0) continue;
                    for (int c = 0; c < ch; c++)
                    {
                        double s = 0;
                        for (int d = 0; d < cnt[k]; d++) { int j = use[k * 4 + d], q = pos[j]; s += q >= 0 ? v[q * 4 + c] : img.P[j * 4 + c]; }
                        v[k * 4 + c] = s / cnt[k];
                    }
                }
        }
        double[] grain = donor != null ? Grain(img, donor, 3) : null;
        double[] noise = null, sd = new double[4];
        int nw = bx1 - bx + 1, nh = by1 - by + 1;
        if (grain != null && !copyGrain)
        {
            // spread of the donor's grain per channel, from the median deviation so glints and stray edges don't inflate it
            int cnt = grain.Length / 4;
            for (int c = 0; c < 4; c++)
            {
                double[] dev = new double[cnt];
                for (int i = 0; i < cnt; i++) dev[i] = Math.Abs(grain[i * 4 + c]);
                Array.Sort(dev);
                sd[c] = 1.4826 * dev[cnt / 2];
            }
            Random rnd = new Random(1810);
            noise = new double[nw * nh];
            for (int i = 0; i < noise.Length; i++)
                noise[i] = Math.Sqrt(-2 * Math.Log(1 - rnd.NextDouble())) * Math.Cos(2 * Math.PI * rnd.NextDouble());
            noise = GaussBlur(noise, nw, nh, 0.6);
            double var = 0; foreach (double q in noise) var += q * q;
            double norm = Math.Sqrt(var / noise.Length);
            for (int i = 0; i < noise.Length; i++) noise[i] /= norm;
        }
        for (int k = 0; k < idx.Count; k++)
        {
            int o = idx[k] * 4, x = idx[k] % W - bx, y = idx[k] / W - by;
            for (int c = 0; c < ch; c++)
            {
                double g = 0;
                if (noise != null) g = noise[y * nw + x] * sd[c];
                else if (grain != null) g = grain[(Mirror(y, donor[3]) * donor[2] + Mirror(x, donor[2])) * 4 + c];
                img.P[o + c] = B((v[k * 4 + c] + g) / 255.0);
            }
        }
        return idx.Count + " px";
    }

    // Smooth a strip along its length (alongY: down its columns, else along its rows). Each pixel of area becomes the
    // trimmed mean of the area's pixels within radius of it in its column (row), one unbroken run of area at a time, so
    // relief across the strip (a strap's rounded edges) stays while bumps, scratches and dents along it go. trim: the
    // share of the sorted window dropped at each end (0.25: the middle half is averaged), so a scratch doesn't smear
    // into a streak. fade: the change fades in over that many px from each end of a run, so a part left as it was meets
    // it without a seam. alpha: the alpha channel too.
    public static string SmoothAlong(TexImage img, bool[] area, bool alongY, int radius, double trim, int fade, bool alpha)
    {
        int W = img.W, H = img.H, ch = alpha ? 4 : 3, n = 0;
        int lines = alongY ? W : H, len = alongY ? H : W;
        byte[] src = (byte[])img.P.Clone();
        double[] win = new double[2 * radius + 1];
        for (int l = 0; l < lines; l++)
        {
            int i = 0;
            while (i < len)
            {
                if (!area[alongY ? i * W + l : l * W + i]) { i++; continue; }
                int s = i;
                while (i < len && area[alongY ? i * W + l : l * W + i]) i++;
                int e = i - 1;
                for (int k = s; k <= e; k++)
                {
                    int a = Math.Max(s, k - radius), b = Math.Min(e, k + radius), m = b - a + 1;
                    int drop = (int)Math.Floor(m * trim);
                    double w = fade > 0 ? Math.Min(1.0, (Math.Min(k - s, e - k) + 1.0) / (fade + 1.0)) : 1.0;
                    int o = (alongY ? k * W + l : l * W + k) * 4;
                    for (int c = 0; c < ch; c++)
                    {
                        for (int t = a; t <= b; t++) win[t - a] = src[(alongY ? t * W + l : l * W + t) * 4 + c];
                        Array.Sort(win, 0, m);
                        double sum = 0;
                        for (int t = drop; t < m - drop; t++) sum += win[t];
                        double v = sum / (m - 2 * drop);
                        img.P[o + c] = B((src[o + c] + (v - src[o + c]) * w) / 255.0);
                    }
                    n++;
                }
            }
        }
        return n + " px";
    }

    // Fine grain of a patch: each pixel minus the mean of its (2*rad+1)^2 neighbourhood inside the patch.
    static double[] Grain(TexImage img, int[] r, int rad)
    {
        int w = r[2], h = r[3];
        double[] g = new double[w * h * 4];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                double[] s = new double[4]; int n = 0;
                for (int yy = Math.Max(0, y - rad); yy <= Math.Min(h - 1, y + rad); yy++)
                    for (int xx = Math.Max(0, x - rad); xx <= Math.Min(w - 1, x + rad); xx++)
                    {
                        int o = ((r[1] + yy) * img.W + r[0] + xx) * 4;
                        for (int c = 0; c < 4; c++) s[c] += img.P[o + c];
                        n++;
                    }
                int oo = ((r[1] + y) * img.W + r[0] + x) * 4;
                for (int c = 0; c < 4; c++) g[(y * w + x) * 4 + c] = img.P[oo + c] - s[c] / n;
            }
        return g;
    }

    static int Mirror(int x, int n) { int p = 2 * n; x = ((x % p) + p) % p; return x < n ? x : p - 1 - x; }

    static double[] GaussBlur(double[] a, int w, int h, double sigma)
    {
        if (sigma <= 0) return a;
        int r = (int)Math.Ceiling(sigma * 3);
        double[] k = new double[2 * r + 1]; double ks = 0;
        for (int i = -r; i <= r; i++) { k[i + r] = Math.Exp(-i * i / (2 * sigma * sigma)); ks += k[i + r]; }
        for (int i = 0; i < k.Length; i++) k[i] /= ks;
        double[] t = new double[w * h], o = new double[w * h];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                double s = 0;
                for (int i = -r; i <= r; i++) s += a[y * w + Math.Max(0, Math.Min(w - 1, x + i))] * k[i + r];
                t[y * w + x] = s;
            }
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                double s = 0;
                for (int i = -r; i <= r; i++) s += t[Math.Max(0, Math.Min(h - 1, y + i)) * w + x] * k[i + r];
                o[y * w + x] = s;
            }
        return o;
    }

    // A shape's height field: its coverage (red channel of cov) blurred into rounded edges, cropped to the shape's
    // padded bounding box. null for an empty shape.
    static double[] ShapeHeight(TexImage cov, double blur, out int x0, out int y0, out int bw, out int bh)
    {
        int W = cov.W, H = cov.H, x1 = -1, y1 = -1;
        x0 = W; y0 = H; bw = 0; bh = 0;
        for (int i = 0; i < W * H; i++)
            if (cov.P[i * 4 + 2] > 0)
            {
                int x = i % W, y = i / W;
                if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
            }
        if (x1 < 0) return null;
        int pad = (int)Math.Ceiling(blur * 3) + 2;
        x0 = Math.Max(1, x0 - pad); y0 = Math.Max(1, y0 - pad); x1 = Math.Min(W - 2, x1 + pad); y1 = Math.Min(H - 2, y1 + pad);
        bw = x1 - x0 + 1; bh = y1 - y0 + 1;
        double[] h = new double[bw * bh];
        for (int y = 0; y < bh; y++)
            for (int x = 0; x < bw; x++) h[y * bw + x] = cov.P[((y0 + y) * W + x0 + x) * 4 + 2] / 255.0;
        return GaussBlur(h, bw, bh, blur);
    }

    // The xy of the shape's surface normal at a pixel of its height field (height = coverage * strength pixels).
    // Tangent space as Unity reads it (OpenGL): red points right, green points up; image rows run down.
    static void ShapeSlope(double[] h, int bw, int x, int y, double strength, out double rx, out double ry)
    {
        double dx = (h[y * bw + x + 1] - h[y * bw + x - 1]) / 2, dy = (h[(y + 1) * bw + x] - h[(y - 1) * bw + x]) / 2;
        double nx = -dx * strength, ny = dy * strength, len = Math.Sqrt(nx * nx + ny * ny + 1);
        rx = nx / len; ry = ny / len;
    }

    // Emboss a shape into a tangent-space normal map, blended onto the normals already there (whiteout blend).
    public static string Emboss(TexImage normal, TexImage cov, double blur, double strength)
    {
        int x0, y0, bw, bh;
        double[] h = ShapeHeight(cov, blur, out x0, out y0, out bw, out bh);
        if (h == null) return "empty shape";
        int n = 0;
        for (int y = 1; y < bh - 1; y++)
            for (int x = 1; x < bw - 1; x++)
            {
                double rx, ry; ShapeSlope(h, bw, x, y, strength, out rx, out ry);
                if (Math.Abs(rx) < 1e-3 && Math.Abs(ry) < 1e-3) continue;
                int o = ((y0 + y) * normal.W + x0 + x) * 4;
                double ax = normal.P[o + 2] / 127.5 - 1, ay = normal.P[o + 1] / 127.5 - 1, az = normal.P[o] / 127.5 - 1;
                double rz = Math.Sqrt(Math.Max(0, 1 - rx * rx - ry * ry));
                double nx = ax + rx, ny = ay + ry, nz = az * rz, len = Math.Sqrt(nx * nx + ny * ny + nz * nz);
                normal.P[o + 2] = B(nx / len * 0.5 + 0.5); normal.P[o + 1] = B(ny / len * 0.5 + 0.5); normal.P[o] = B(nz / len * 0.5 + 0.5);
                n++;
            }
        return n + " px";
    }

    // Shade a colour map where a shape's emboss slopes, the way NormalDetail shades existing relief: darken by
    // amount * min(1, slope * gain). alpha: darken the alpha channel too (a specular map's smoothness).
    public static string EmbossShade(TexImage img, TexImage cov, double blur, double strength, double amount, double gain, bool alpha)
    {
        int x0, y0, bw, bh;
        double[] h = ShapeHeight(cov, blur, out x0, out y0, out bw, out bh);
        if (h == null) return "empty shape";
        int n = 0;
        for (int y = 1; y < bh - 1; y++)
            for (int x = 1; x < bw - 1; x++)
            {
                double rx, ry; ShapeSlope(h, bw, x, y, strength, out rx, out ry);
                double slope = Math.Sqrt(rx * rx + ry * ry);
                if (slope < 1e-3) continue;
                double f = 1 - amount * Math.Min(1, slope * gain);
                int o = ((y0 + y) * img.W + x0 + x) * 4;
                img.P[o + 2] = B(img.P[o + 2] / 255.0 * f); img.P[o + 1] = B(img.P[o + 1] / 255.0 * f); img.P[o] = B(img.P[o] / 255.0 * f);
                if (alpha) img.P[o + 3] = B(img.P[o + 3] / 255.0 * f);
                n++;
            }
        return n + " px";
    }

    // Lay an RGBA image of the same size over the texture: RGB blended by the image's alpha; the texture's alpha is kept.
    // shading (0..1): carry the texture's own light and dark (its baked folds) into the overlay, relative to the mean
    // brightness under it, so a painted-on sash creases with the coat.
    public static string Overlay(TexImage img, TexImage over, double opacity, double shading)
    {
        if (over.W != img.W || over.H != img.H) throw new Exception("overlay is " + over.W + "x" + over.H + ", texture is " + img.W + "x" + img.H);
        double sum = 0, wsum = 0;
        for (int i = 0; i < img.W * img.H; i++)
        {
            double a = over.P[i * 4 + 3] / 255.0;
            if (a < 0.5) continue;
            int o = i * 4;
            sum += (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0; wsum++;
        }
        double meanL = wsum > 0 ? sum / wsum : 1;
        int n = 0;
        for (int i = 0; i < img.W * img.H; i++)
        {
            double a = over.P[i * 4 + 3] / 255.0 * opacity;
            if (a <= 0) continue;
            int o = i * 4;
            double L = (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0;
            // clamped, so bright things under the overlay (lace loops under a sash) don't glow through
            double k = Math.Max(0.7, Math.Min(1.2, 1 + (L / meanL - 1) * shading));
            for (int c = 0; c < 3; c++) img.P[o + c] = B((img.P[o + c] + (over.P[o + c] * k - img.P[o + c]) * a) / 255.0);
            n++;
        }
        return string.Format("{0} px (mean L under it {1:F2})", n, meanL);
    }

    // Map each pixel's brightness onto a colour ramp (stops: brightness 0..1 -> colour), e.g. grey cords -> crimson and
    // gold, or a dark finial -> gilt. strength blends with the original; alpha (>= 0) also sets the alpha channel.
    public static string GradientMap(TexImage img, List<int[]> rects, List<int[]> exclude, bool[] only, double[] stopL, Color[] stopC, double strength, double lumLo, double lumHi)
    {
        int n = 0;
        foreach (int[] p in Pixels(img, rects, exclude, only))
        {
            int o = p[2];
            double L = (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0;
            if (L < lumLo || L > lumHi) continue;
            int k = 0;
            while (k < stopL.Length - 2 && L > stopL[k + 1]) k++;
            double t = stopL[k + 1] > stopL[k] ? Math.Max(0, Math.Min(1, (L - stopL[k]) / (stopL[k + 1] - stopL[k]))) : 0;
            Color a = stopC[k], b = stopC[k + 1];
            double r = (a.R + (b.R - a.R) * t) / 255.0, g = (a.G + (b.G - a.G) * t) / 255.0, bl = (a.B + (b.B - a.B) * t) / 255.0;
            img.P[o + 2] = B(img.P[o + 2] / 255.0 + (r - img.P[o + 2] / 255.0) * strength);
            img.P[o + 1] = B(img.P[o + 1] / 255.0 + (g - img.P[o + 1] / 255.0) * strength);
            img.P[o] = B(img.P[o] / 255.0 + (bl - img.P[o] / 255.0) * strength);
            n++;
        }
        return n + " px";
    }

    // Lay an image made elsewhere (a cap badge's maps) onto the texture with its top-left corner at
    // (atX, atY): RGB replaced, and alpha too when alpha is true (a diffuse's cut-outs, a specular map's smoothness).
    // mask (texture-sized, e.g. a UV island) limits it; every masked pixel must lie inside the image, so a stale
    // corner of what was there before can't survive outside it.
    public static string Paste(TexImage img, TexImage src, int atX, int atY, bool[] mask, bool alpha)
    {
        if (mask != null)
            for (int i = 0; i < mask.Length; i++)
            {
                if (!mask[i]) continue;
                int x = i % img.W - atX, y = i / img.W - atY;
                if (x < 0 || y < 0 || x >= src.W || y >= src.H)
                    throw new Exception("the mask reaches " + (i % img.W) + "," + (i / img.W) + ", outside the pasted image (" + src.W + "x" + src.H + " at " + atX + "," + atY + ")");
            }
        int n = 0;
        for (int y = 0; y < src.H; y++)
        {
            int ty = atY + y;
            if (ty < 0 || ty >= img.H) continue;
            for (int x = 0; x < src.W; x++)
            {
                int tx = atX + x;
                if (tx < 0 || tx >= img.W) continue;
                int i = ty * img.W + tx;
                if (mask != null && !mask[i]) continue;
                int o = i * 4, s = (y * src.W + x) * 4;
                img.P[o] = src.P[s]; img.P[o + 1] = src.P[s + 1]; img.P[o + 2] = src.P[s + 2];
                if (alpha) img.P[o + 3] = src.P[s + 3];
                n++;
            }
        }
        return n + " px";
    }

    // Pixels where a coverage image (red channel) is at least threshold (0-255): a shape used as a mask.
    public static bool[] CoverageMask(TexImage cov, int threshold)
    {
        bool[] m = new bool[cov.W * cov.H];
        for (int i = 0; i < m.Length; i++) m[i] = cov.P[i * 4 + 2] >= threshold;
        return m;
    }

    // Paint a colour through a coverage mask (red channel of cov). alpha >= 0 also paints the alpha channel.
    public static string PaintCoverage(TexImage img, TexImage cov, Color c, double opacity, int alpha)
    {
        int n = 0;
        for (int i = 0; i < img.W * img.H; i++)
        {
            double w = cov.P[i * 4 + 2] / 255.0 * opacity;
            if (w <= 0) continue;
            int o = i * 4;
            img.P[o + 2] = B((img.P[o + 2] + (c.R - img.P[o + 2]) * w) / 255.0);
            img.P[o + 1] = B((img.P[o + 1] + (c.G - img.P[o + 1]) * w) / 255.0);
            img.P[o] = B((img.P[o] + (c.B - img.P[o]) * w) / 255.0);
            if (alpha >= 0) img.P[o + 3] = B((img.P[o + 3] + (alpha - img.P[o + 3]) * w) / 255.0);
            n++;
        }
        return n + " px";
    }

    // Recolours a piece of trim as a whole, stripes and all (lace that becomes metal lace). The seed is every pixel in the
    // area that matches one of the selections; each selection is { hue lo, hue hi (both -1: any hue), sat min, sat max,
    // val min, val max }. A closing of radius `close` (grow, then shrink back) adds the narrow gaps between seed pixels:
    // a stripe that no selection can tell from the cloth around the trim, such as a red stripe on red cloth. Wider gaps
    // (the cloth inside a loop, between two loops) stay out. near > 0 keeps the mask within that many pixels (square) of a
    // pixel the first selection matches (the trim's body), so that the same colour elsewhere (a facing as blue as a
    // stripe) stays out. Every pixel in the mask then takes the target colour, keeping its brightness relative to the
    // mask's mean (contrast), so the stripes stay as darker or lighter lines in the metal. The selections read src (the
    // image itself, or the diffuse when painting the same trim into a specular map); alpha >= 0 also sets the alpha channel.
    public static string MaskRecolor(TexImage img, TexImage src, List<int[]> rects, List<int[]> exclude, bool[] only, double[][] sel, int close, int near, Color target, double contrast, int alpha)
    {
        if (src.W != img.W || src.H != img.H) throw new Exception("mask source is " + src.W + "x" + src.H + ", texture is " + img.W + "x" + img.H);
        bool[] mask = TrimMask(src, rects, exclude, only, sel, close, near);
        double sum = 0; int n = 0;
        for (int i = 0; i < mask.Length; i++)
        {
            if (!mask[i]) continue;
            int o = i * 4; n++;
            sum += (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0;
        }
        if (n == 0) return "0 px";
        double meanL = sum / n;
        for (int i = 0; i < mask.Length; i++)
        {
            if (!mask[i]) continue;
            int o = i * 4;
            double L = (0.299 * img.P[o + 2] + 0.587 * img.P[o + 1] + 0.114 * img.P[o]) / 255.0;
            double k = 1 + (L / meanL - 1) * contrast;
            img.P[o + 2] = B(target.R / 255.0 * k);
            img.P[o + 1] = B(target.G / 255.0 * k);
            img.P[o] = B(target.B / 255.0 * k);
            if (alpha >= 0) img.P[o + 3] = (byte)alpha;
        }
        return string.Format("{0} px (mean L {1:F2})", n, meanL);
    }

    // a minus b, for an op's pixel mask (a null: the whole texture minus b), e.g. an op's "spare" trim taken out of its shape_mask
    public static bool[] AndNot(bool[] a, bool[] b)
    {
        bool[] r = new bool[b.Length];
        for (int i = 0; i < b.Length; i++) r[i] = (a == null || a[i]) && !b[i];
        return r;
    }

    // a and b (b null: a as it is), e.g. a grown mask kept inside the rects it was picked from
    public static bool[] And(bool[] a, bool[] b)
    {
        if (b == null) return a;
        bool[] r = new bool[a.Length];
        for (int i = 0; i < a.Length; i++) r[i] = a[i] && b[i];
        return r;
    }

    // The trim that MaskRecolor paints, as a mask (see there): the seed pixels in src that a selection matches, closed over
    // gaps of up to about 2 x close px, within near px of the first selection's pixels when near > 0.
    public static bool[] TrimMask(TexImage src, List<int[]> rects, List<int[]> exclude, bool[] only, double[][] sel, int close, int near)
    {
        int W = src.W, H = src.H;
        bool[] area = new bool[W * H], seed = new bool[W * H], body = new bool[W * H], mask = new bool[W * H];
        int bx0 = W, by0 = H, bx1 = -1, by1 = -1;
        foreach (int[] p in Pixels(src, rects, exclude, only))
        {
            int i = p[1] * W + p[0], o = p[2]; area[i] = true;
            bx0 = Math.Min(bx0, p[0]); by0 = Math.Min(by0, p[1]); bx1 = Math.Max(bx1, p[0]); by1 = Math.Max(by1, p[1]);
            double h, s, v;
            RgbToHsv(src.P[o + 2] / 255.0, src.P[o + 1] / 255.0, src.P[o] / 255.0, out h, out s, out v);
            for (int k = 0; k < sel.Length; k++)
            {
                double[] q = sel[k];
                if (q[0] >= 0 && HueDistance(h, q[0], q[1]) > 0) continue;
                if (s < q[2] || s > q[3] || v < q[4] || v > q[5]) continue;
                seed[i] = true; if (k == 0) body[i] = true; break;
            }
        }
        if (bx1 < 0) return mask;
        bool[] nearBody = near > 0 ? DilateSquare(body, W, H, near, bx0, by0, bx1, by1) : null;
        List<int[]> disc = new List<int[]>();
        for (int dy = -close; dy <= close; dy++)
            for (int dx = -close; dx <= close; dx++)
                if (dx * dx + dy * dy <= close * close + close) disc.Add(new int[] { dx, dy });
        int gx0 = Math.Max(0, bx0 - close), gy0 = Math.Max(0, by0 - close), gx1 = Math.Min(W - 1, bx1 + close), gy1 = Math.Min(H - 1, by1 + close);
        bool[] grown = new bool[W * H];
        for (int y = gy0; y <= gy1; y++)
            for (int x = gx0; x <= gx1; x++)
                foreach (int[] d in disc)
                {
                    int xx = x + d[0], yy = y + d[1];
                    if (xx < 0 || yy < 0 || xx >= W || yy >= H) continue;
                    if (seed[yy * W + xx]) { grown[y * W + x] = true; break; }
                }
        for (int y = by0; y <= by1; y++)
            for (int x = bx0; x <= bx1; x++)
            {
                int i = y * W + x;
                if (!area[i] || !grown[i]) continue;
                if (nearBody != null && !nearBody[i]) continue;
                bool all = true;
                foreach (int[] d in disc)
                {
                    int xx = x + d[0], yy = y + d[1];
                    if (xx < 0 || yy < 0 || xx >= W || yy >= H || !grown[yy * W + xx]) { all = false; break; }
                }
                if (!all && !seed[i]) continue;
                mask[i] = true;
            }
        return mask;
    }

    // Square dilation by r, computed for the box [x0..x1] x [y0..y1] (sliding-window counts, one pass per axis).
    static bool[] DilateSquare(bool[] m, int W, int H, int r, int x0, int y0, int x1, int y1)
    {
        bool[] t = new bool[W * H], o = new bool[W * H];
        for (int y = Math.Max(0, y0 - r); y <= Math.Min(H - 1, y1 + r); y++)
        {
            int cnt = 0;
            for (int k = x0 - r; k <= x0 + r; k++) if (k >= 0 && k < W && m[y * W + k]) cnt++;
            for (int x = x0; x <= x1; x++)
            {
                if (x > x0)
                {
                    int add = x + r, rem = x - r - 1;
                    if (add < W && m[y * W + add]) cnt++;
                    if (rem >= 0 && m[y * W + rem]) cnt--;
                }
                t[y * W + x] = cnt > 0;
            }
        }
        for (int x = x0; x <= x1; x++)
        {
            int cnt = 0;
            for (int k = y0 - r; k <= y0 + r; k++) if (k >= 0 && k < H && t[k * W + x]) cnt++;
            for (int y = y0; y <= y1; y++)
            {
                if (y > y0)
                {
                    int add = y + r, rem = y - r - 1;
                    if (add < H && t[add * W + x]) cnt++;
                    if (rem >= 0 && t[rem * W + x]) cnt--;
                }
                o[y * W + x] = cnt > 0;
            }
        }
        return o;
    }
}
