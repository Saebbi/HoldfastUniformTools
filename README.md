# Holdfast uniform tools

Command-line tools for making uniform mods for *Holdfast: Nations At War* with its SDK. They repaint textures from recipes, paint details in real centimetres on the model, measure the game's own uniforms, hats and heads, do the Unity work in batch mode, and check the finished `.umod` before you upload it.

They are not an official part of the game or its SDK.

## What you need

- Windows with PowerShell 5.1 (it comes with Windows)
- Python 3 with numpy: `python -m pip install numpy` (made and tested with Python 3.10)
- The game and the Holdfast SDK, both from Steam
- For the scripts in `unity/`: the Unity version the SDK project asks for (2022.3)

The tools find the game and the SDK in your Steam libraries, and Unity in Unity Hub's folder. Anything kept elsewhere can be named once:

| Variable | What it points to |
| --- | --- |
| `HOLDFAST_GAME` | the game's data folder, `...\Holdfast Nations At War\Holdfast NaW_Data` |
| `HOLDFAST_SDK` | the SDK project, `...\Holdfast NaW Project - SDK` |
| `HOLDFAST_UMOD` | a `.umod` of your own (see below) |
| `UNITY_EXE` | `Unity.exe` |

`python -I holdfast_paths.py` prints what the Python tools find.

**A `.umod` of your own.** The game's files don't describe their own data layout, so the tools that read them borrow it from a mod built with the SDK. Build any uniform mod once, and they take the newest one in the SDK's upload folder.

## The tools

Run everything from this folder. Each file explains its options at the top.

### Textures

| Tool | What it does |
| --- | --- |
| `texpaint/texpaint.ps1` | Repaints a texture from a JSON recipe: recolour, tint, shapes, text, overlays, embossing on normal maps, filling in. No installs needed |
| `mesh/fbx_mesh.py` | Reads a mesh out of an FBX file |
| `mesh/uv_raster.py` | Works out where on the body each texel of the texture lies. The tools below need this |
| `mesh/coat_design.py` | Lapels, lace loops, pocket flaps |
| `mesh/sash_overlay.py` | A waist sash |
| `mesh/sash_buckle.py` | A brass buckle's texture, and its shadow |
| `mesh/chevron_overlay.py` | Chevrons on the sleeves |
| `mesh/tartan.py` | Tartan trousers from a thread count |
| `mesh/breeches.py` | Breeches, stockings and half-gaiters |

### The game's files (only ever read)

| Tool | What it does |
| --- | --- |
| `game_scan.py` | Looks into the game's prefabs: sizes, placements, uniform data |
| `game_icon.py` | Saves one of the game's class icons as a PNG |
| `game_heads.py` | Measures how a hat fits the game's 29 heads, with a check picture |
| `stock_hat.py` | Reads a hat or a whole uniform out of the game: its mesh, and where its textures are. `unity/Get-StockUniform.ps1` runs it and decodes the textures too |

### Built mods

| Tool | What it does |
| --- | --- |
| `inspect_umod.py` | Lists what is in a `.umod` and checks it for mistakes that break uniforms or flags in game |
| `umod_uniform.py` | Takes one uniform out of a `.umod` |
| `repack_umod.py` | Makes a built `.umod` smaller without changing anything in it, by packing like textures side by side; checks the result against the original and keeps a backup. Uniforms that share much of their textures gain the most |
| `restore_prefabs.py` | Repairs the mod's prefabs after a Build Mod that was stopped halfway |
| `make-preview.ps1` | Makes the Steam Workshop preview picture |

### Unity

Close Unity before running these. They put their editor scripts in `Assets\HoldfastTools\Editor`, outside your mod's folder, so they are never built into your mod.

| Tool | What it does |
| --- | --- |
| `unity/Add-UniformVariant.ps1` | Adds a uniform for another class from one you have already made |
| `unity/Add-Flag.ps1` | Adds a regimental flag, with a cloth that hangs from its pike as the game's own do |
| `unity/Add-RevolutionFaction.ps1` | Puts your British uniforms in the American Revolution British faction too |
| `unity/Add-RepackAfterBuild.ps1` | Run once: from then on Build Mod runs `repack_umod.py` by itself when it finishes. `-Remove` takes it out again |
| `unity/Render-SpawnSprites.ps1` | Renders the spawn menu's pictures and links them |
| `unity/Get-StockUniform.ps1` | Takes a hat or uniform out of the game, textures included |
| `unity/FirstPersonArms.cs` | For your own editor scripts: first-person arms cut from your uniform |
| `unity/ModelRoundTrip.cs`, `blender/roundtrip.py` | Check that a model still fits the game's skeleton after Blender |

## Try it

The examples dress the SDK's own soldier in blue lapels, a sash, chevrons and tartan trousers. They only write to `examples\work`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File examples\Prepare.ps1
python -I mesh/coat_design.py examples/lapels.json
python -I mesh/sash_overlay.py examples/sash.json
python -I mesh/chevron_overlay.py examples/chevrons.json
python -I mesh/tartan.py examples/tartan.json
powershell -NoProfile -ExecutionPolicy Bypass -File texpaint\texpaint.ps1 examples\recipe.json
```

The result is `examples\work\Example_Diffuse.png`. Copy the JSON files next to your own textures and change them from there: paths in them are relative to the file they are in. `buckle.json` and `breeches.json` are examples for `mesh/sash_buckle.py` and `mesh/breeches.py`.

Check a built mod:

```powershell
python -I inspect_umod.py "<path to your .umod>"
```

## Good to know

- Back up your SDK project before you use the scripts in `unity/`. They change files in your mod's folder.
- Don't stop Build Mod halfway: it leaves the mod's prefabs converted. `restore_prefabs.py` puts them back.
- After a game update, take hats and uniforms out of the game again before you build on them.
- What comes out of the game, the SDK or someone else's mod belongs to its makers. Don't publish it by itself, and ask other modders before you use their work. `.gitignore` keeps such files out of this repository.

## Licence

Copyright (C) 2026 Saebbi

These tools are free software under the [GNU General Public License](LICENSE), version 3 or (at your option) any later version. You may use, change and share them, also for money. If you pass on the tools, changed or not, or a program that contains code from them, you must do it under the same licence and make the full source code available. They come without any warranty.

The licence covers the tools, not what you make with them: your textures, uniforms and mods stay yours, under whatever terms you like.
