"""Reads what the Steam client already keeps on disk. Nothing goes online.

None of these files are a public interface, so anything missing or unexpected
is skipped rather than treated as an error.
"""
import glob
import os
import re
import struct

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

def read_binary(data, i=0):
    """Steam's binary key/value format, as far as shortcuts.vdf uses it."""
    values = {}
    while data[i] != 8:  # 8 ends a group
        kind = data[i]
        end = data.index(0, i + 1)
        key = data[i + 1:end].decode('utf-8', 'replace').lower()  # case varies
        i = end + 1
        if kind == 0:  # group
            values[key], i = read_binary(data, i)
        elif kind == 1:  # text
            end = data.index(0, i)
            values[key] = data[i:end].decode('utf-8', 'replace')
            i = end + 1
        elif kind == 2:  # 32-bit number
            values[key] = struct.unpack_from('<I', data, i)[0]
            i += 4
        else:
            raise ValueError(f"unknown type {kind}")
    return values, i + 1

def is_missing(exe):
    # Only judge folders that Flatpak Kodi can see as they are. Elsewhere, such
    # as /usr, it sees its own files and not the computer's.
    path = exe.strip('"')
    visible = ('/home/', '/var/home/', '/run/media/', '/media/', '/mnt/')
    return path.startswith(visible) and not os.path.exists(path)

def shortcut_games(root):
    """(id, name) of the non-Steam games added to Steam, by name."""
    games = {}
    for file in glob.glob(os.path.join(glob.escape(root), 'userdata', '*', 'config', 'shortcuts.vdf')):
        try:
            with open(file, 'rb') as f:
                shortcuts = read_binary(f.read() + b'\x08')[0].get('shortcuts', {})
            for entry in shortcuts.values():
                name = re.sub(r'\.exe$', '', entry.get('appname', ''), flags=re.IGNORECASE).strip()
                short_id = entry.get('appid')
                if name and short_id and not entry.get('ishidden') and not is_missing(entry.get('exe', '')):
                    # steam://rungameid/ takes a longer id for these
                    games[str((short_id << 32) | 0x02000000)] = name
        except (OSError, ValueError, IndexError, AttributeError, TypeError, struct.error):
            continue
    return sorted(games.items(), key=lambda game: game[1].lower())

def custom_art(root, appid):
    """Art set by hand or by another program, which Steam shows over its own."""
    number = int(appid)
    if number > 0xFFFFFFFF:  # non-Steam games file art under the short id
        number >>= 32
    names = {'image': f'{number}p', 'fanart': f'{number}_hero', 'clearlogo': f'{number}_logo'}
    result = {}
    for kind, name in names.items():
        for extension in ('.png', '.jpg'):
            found = glob.glob(os.path.join(glob.escape(root), 'userdata', '*', 'config', 'grid', name + extension))
            if found:
                result[kind] = found[0]
                break
    return result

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
    result.update(custom_art(root, appid))
    return result
