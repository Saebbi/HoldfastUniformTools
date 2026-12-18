# SPDX-License-Identifier: GPL-3.0-or-later
"""Where Holdfast is on this PC: the game's data folder and the last .umod built with the SDK, for the tools' defaults.

The game is looked for in every Steam library (Steam's own libraryfolders.vdf). Set HOLDFAST_GAME to its data folder
("...\\Holdfast Nations At War\\Holdfast NaW_Data") when it isn't found there, HOLDFAST_UMOD to a .umod of your own to use
that one; or give the tools --game and --umod.

  python -I holdfast_paths.py        prints what it finds
"""
import glob
import os
import re
import sys

GAME = os.path.join('steamapps', 'common', 'Holdfast Nations At War', 'Holdfast NaW_Data')
UPLOADS = os.path.join('AppData', 'LocalLow', 'Anvil Game Studio', 'Holdfast NaW - SDK')


def steam_libraries():
    """Every Steam library folder on this PC."""
    roots = []
    try:
        import winreg
        for hive, key, value in ((winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                                 (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(winreg.QueryValueEx(k, value)[0])
            except OSError:
                pass
    except ImportError:                                     # not on Windows
        roots += [os.path.expanduser(p) for p in ('~/.steam/steam', '~/.local/share/Steam')]
    found = []
    for root in roots:
        found.append(root)
        vdf = os.path.join(root, 'steamapps', 'libraryfolders.vdf')
        if os.path.exists(vdf):
            with open(vdf, encoding='utf-8', errors='replace') as f:
                found += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
    return list({os.path.normcase(os.path.normpath(p)): os.path.normpath(p) for p in found}.values())


def game_data():
    """The game's data folder (the one with its .assets files); stops with a message when it isn't found."""
    given = os.environ.get('HOLDFAST_GAME')
    for p in [given] if given else [os.path.join(lib, GAME) for lib in steam_libraries()]:
        if os.path.exists(os.path.join(p, 'resources.assets')):
            return p.replace('\\', '/')
    sys.exit('%s; give --game <...\\Holdfast NaW_Data> or set HOLDFAST_GAME' % (
        'no resources.assets in HOLDFAST_GAME (%s)' % given if given else 'Holdfast is in none of the Steam libraries'))


def own_umod():
    """The newest .umod built with the SDK on this PC. The game's files carry no type trees, so the tools borrow them
    from a .umod, which does; any uniform mod of yours will do. Stops with a message when there is none."""
    given = os.environ.get('HOLDFAST_UMOD')
    if given:
        return given
    built = glob.glob(os.path.join(os.path.expanduser('~'), UPLOADS, '*', '*.umod'))
    if not built:
        sys.exit('no .umod in the SDK\'s upload folder; build a uniform mod once, or give --umod or set HOLDFAST_UMOD')
    return max(built, key=os.path.getmtime)


if __name__ == '__main__':
    print('Steam libraries: %s' % ', '.join(steam_libraries()))
    print('game data:       %s' % game_data())
    print('own .umod:       %s' % own_umod())
