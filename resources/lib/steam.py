"""Reads what the Steam client already keeps on disk. Nothing goes online.

None of these files are a public interface, so anything missing or unexpected
is skipped rather than treated as an error.
"""
import os
import re

URL = 'steam://rungameid/'

# Installed alongside games, but not games
TOOLS = re.compile(r'Proton (\d|Experimental|Hotfix|EasyAntiCheat|BattlEye)|Steam Linux Runtime|Steamworks Common')

# Steam's file names for each kind of art, best first
ART = {
    'image': ('library_600x900.jpg', 'library_capsule.jpg', 'header.jpg'),
    'fanart': ('library_hero.jpg',),
    'clearlogo': ('logo.png',),
}

def find_root():
    for folder in ('~/.local/share/Steam', '~/.steam/steam',
                   '~/.var/app/com.valvesoftware.Steam/.local/share/Steam'):
        folder = os.path.expanduser(folder)
        if os.path.isdir(os.path.join(folder, 'steamapps')):
            return folder
    return None

def read_values(path, key):
    # Steam's text files are lines of "key" "value"
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            content = f.read()
    except OSError:
        return []
    values = re.findall(r'"%s"\s+"((?:\\.|[^"\\])*)"' % key, content)
    return [re.sub(r'\\(.)', r'\1', value) for value in values]

def installed_games(root):
    """(app id, name) of each installed game in every Steam library, by name."""
    games = {}
    libraries = [root] + read_values(os.path.join(root, 'steamapps', 'libraryfolders.vdf'), 'path')
    for library in libraries:
        folder = os.path.join(library, 'steamapps')
        try:
            files = os.listdir(folder)
        except OSError:  # such as a drive that isn't plugged in
            continue
        for name in files:
            if not (name.startswith('appmanifest_') and name.endswith('.acf')):
                continue
            manifest = os.path.join(folder, name)
            appid = read_values(manifest, 'appid')
            title = read_values(manifest, 'name')
            state = read_values(manifest, 'StateFlags')
            # 4 is the "fully installed" bit; others may be set with it
            if not (appid and title and state and state[0].isdigit() and int(state[0]) & 4):
                continue
            if not TOOLS.match(title[0]):
                games[appid[0]] = re.sub('[™®©]', '', title[0]).strip()
    return sorted(games.items(), key=lambda game: game[1].lower())

def app_id(path):
    """The app id in a steam:// path, or None."""
    if not path.startswith(URL):
        return None
    appid = path[len(URL):].strip('/')
    return appid if appid.isdigit() else None

def art(root, appid):
    """Whichever of image, fanart and clearlogo Steam has for a game."""
    found = {}
    # Newer art sits in subfolders with random names
    for folder, _, files in os.walk(os.path.join(root, 'appcache', 'librarycache', appid)):
        for name in files:
            found.setdefault(name, os.path.join(folder, name))
    result = {}
    for kind, names in ART.items():
        for name in names:
            if name in found:
                result[kind] = found[name]
                break
    return result
