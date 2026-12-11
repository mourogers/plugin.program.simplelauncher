import xbmcaddon
import xbmcgui
import xbmc
import xbmcvfs
import xbmcplugin
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import time

from resources.lib import steam

class LibraryError(Exception):
    """programs.json can't be read. The message is shown to the user."""

def text(program, key):
    # Hand-edited entries may leave fields out, or type a year as a number
    value = program.get(key)
    return '' if value is None else str(value)

def match_key(name):
    # Ignore case, spaces and punctuation, so "Baldur's Gate 3" matches
    # "baldurs gate 3.png". File names can't hold some characters titles can.
    return ''.join(c for c in name.lower() if c.isalnum())

class SimpleLauncher:
    def __init__(self):
        self.addon = xbmcaddon.Addon()
        self.addon_path = xbmcvfs.translatePath(self.addon.getAddonInfo('path'))
        self.data_path = xbmcvfs.translatePath(self.addon.getAddonInfo('profile'))
        if not os.path.exists(self.data_path):
            os.makedirs(self.data_path)
        self.programs_file = os.path.join(self.data_path, 'programs.json')
        self.history_file = os.path.join(self.data_path, 'history.json')
        self.history = self.get_history()

    def get_programs(self):
        if not os.path.exists(self.programs_file):
            return []
        try:
            try:
                # utf-8-sig also accepts the marker some Windows editors add
                with open(self.programs_file, 'r', encoding='utf-8-sig') as f:
                    programs = json.load(f)
            except UnicodeDecodeError:
                # Hand-edited and saved in the system's own encoding
                with open(self.programs_file, 'r') as f:
                    programs = json.load(f)
        except json.JSONDecodeError as e:
            raise LibraryError(f"programs.json has a mistake at line {e.lineno}, column {e.colno} "
                               f"(or just before it): {e.msg}")
        except UnicodeDecodeError:
            raise LibraryError("programs.json has characters that can't be read. Save it as UTF-8.")
        if not isinstance(programs, list) or not all(isinstance(p, dict) for p in programs):
            raise LibraryError("programs.json must be a list of games: [ {...}, {...} ]")
        return programs

    def write_json(self, file, data, backup=False):
        # Write a new file and swap it in, so a crash can't leave half a file
        temp_file = file + '.tmp'
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        if backup and os.path.exists(file):
            shutil.copyfile(file, file + '.bak')
        os.replace(temp_file, file)

    def save_programs(self, programs, backup=True):
        self.write_json(self.programs_file, programs, backup)

    def get_history(self):
        # When each game was last played, by path. It's kept apart from
        # programs.json so that launching never rewrites a file you're editing.
        try:
            with open(self.history_file, 'r', encoding='utf-8') as f:
                history = json.load(f)
            return history if isinstance(history, dict) else {}
        except (OSError, ValueError):
            return {}

    def find_program(self, programs, path, title):
        # The list on screen is sorted differently from the file, so look the
        # game up by what it is, not by its position.
        for index, program in enumerate(programs):
            if text(program, 'path') == path and text(program, 'title') == title:
                return index
        xbmcgui.Dialog().notification("Error", "Program not found", xbmcgui.NOTIFICATION_ERROR, 5000)
        self.refresh_view()
        return None

    def add_program(self, title, year, description, image, fanart, clearlogo, path):
        programs = self.get_programs()
        programs.append({
            'title': title,
            'year': year,
            'description': description,
            'image': image,
            'fanart': fanart,
            'clearlogo': clearlogo,
            'path': path
        })
        self.save_programs(programs)
        self.refresh_view()

    def edit_program(self, path, title):
        # (key, label, browse type, file mask). No browse type means typed text.
        fields = [
            ('title', "Title", None, ''),
            ('path', "Program", 1, ''),
            ('year', "Year", None, ''),
            ('description', "Description", None, ''),
            ('image', "Thumbnail", 2, ".jpg|.png"),
            ('fanart', "Fanart", 2, ".jpg|.png"),
            ('clearlogo', "Clearlogo", 2, ".png"),
        ]
        dialog = xbmcgui.Dialog()
        selected = 0
        changed = False

        while True:
            programs = self.get_programs()
            index = self.find_program(programs, path, title)
            if index is None:
                return
            program = programs[index]

            choices = [f"{label}: {text(program, key)}" for key, label, _, _ in fields]
            selected = dialog.select(f"Edit {title}", choices, preselect=selected)
            if selected < 0:  # backed out of the menu
                break

            key, label, kind, mask = fields[selected]
            old = text(program, key)
            if kind is None:
                new = dialog.input(f"Enter {label.lower()}", defaultt=old)
            else:
                new = dialog.browse(kind, f"Select {label.lower()}", "files", mask, defaultt=old)

            # Kodi returns an empty value when cancelled, so keep what was there
            if not new or new == old:
                continue

            program[key] = new
            if key == 'path' and old in self.history:
                self.history[new] = self.history[old]
                self.write_json(self.history_file, self.history)
            # One backup per visit to this menu, so it holds the game as it was
            self.save_programs(programs, backup=not changed)
            changed = True
            path, title = text(program, 'path'), text(program, 'title')

        if changed:
            self.refresh_view()

    def remove_program(self, path, title):
        programs = self.get_programs()
        index = self.find_program(programs, path, title)
        if index is None:
            return
        if not xbmcgui.Dialog().yesno("Remove game", f"Remove {title} from the list?"):
            return
        removed_program = programs.pop(index)
        self.save_programs(programs)
        xbmcgui.Dialog().notification("Success", f"Removed program: {text(removed_program, 'title')}", xbmcgui.NOTIFICATION_INFO, 5000)
        self.refresh_view()

    def path_exists(self, path):
        # URLs such as steam:// are not files, so there is nothing to check
        if '://' in path and not path.startswith('special://'):
            return True
        path = xbmcvfs.translatePath(path)
        if os.path.exists('/.flatpak-info'):
            # Flatpak can't see every host folder, so ask the host
            # 3 means missing. Any other failure means we couldn't ask.
            result = subprocess.call(['flatpak-spawn', '--host', 'sh', '-c',
                                      'test -e "$1" || exit 3', 'sh', path])
            if result not in (0, 3):
                raise OSError("Kodi can't run programs outside Flatpak (see README)")
            return result == 0
        return os.path.exists(path)

    def mark_played(self, path):
        self.history[path] = int(time.time())
        self.write_json(self.history_file, self.history)
        self.refresh_view()

    def notify_launch_error(self, message):
        xbmc.log(f"Simple Launcher: {message}", level=xbmc.LOGERROR)
        xbmcgui.Dialog().notification("Could not launch", message, xbmcgui.NOTIFICATION_ERROR, 5000)

    def launch_linux(self, path):
        target = xbmcvfs.translatePath(path) if path.startswith('special://') else path

        if not os.path.exists('/.flatpak-info'):
            command = ['xdg-open', target]
        elif target.endswith('.desktop'):
            # gio reads the shortcut the way the desktop does. Needs the
            # Flatpak to have session bus access.
            command = ['flatpak-spawn', '--host', 'gio', 'launch', target]
        else:
            command = ['flatpak-spawn', '--host', 'xdg-open', target]

        xbmc.log(f"Simple Launcher: running {command}", level=xbmc.LOGINFO)
        subprocess.Popen(command)

    def launch_program(self, path):
        # Windows also accepts things that aren't files, so there we just try
        # to start it and report a failure
        if not xbmc.getCondVisibility('system.platform.windows'):
            try:
                if not self.path_exists(path):
                    self.notify_launch_error(f"File not found: {path}")
                    return
            except OSError as e:
                self.notify_launch_error(str(e))
                return

        if xbmc.getCondVisibility('system.platform.windows'):
            try:
                os.startfile(path)
            except OSError as e:
                self.notify_launch_error(str(e))
                return
        elif xbmc.getCondVisibility('system.platform.linux'):
            self.launch_linux(path)
        elif xbmc.getCondVisibility('system.platform.osx'):
            subprocess.Popen(['open', path])

        self.mark_played(path)

    def last_played(self, program):
        # 'lastplayed' in programs.json is from older versions
        played = self.history.get(text(program, 'path'), program.get('lastplayed'))
        try:
            return int(played or 0)
        except (TypeError, ValueError):
            return 0

    def find_art(self, subfolder):
        # Images in one artwork folder, by the game name they match
        assets = self.addon.getSetting('assets_folder')
        if not assets:
            return {}
        if not assets.endswith(('/', '\\')):
            assets += '/'
        folder = assets + subfolder + '/'
        images = {}
        for name in sorted(xbmcvfs.listdir(folder)[1]):
            stem, extension = os.path.splitext(name)
            if extension.lower() in ('.jpg', '.jpeg', '.png') and match_key(stem):
                images[match_key(stem)] = folder + name
        return images

    def steam_root(self):
        # Linux only for now. Android also reports itself as Linux, but has no Steam.
        if xbmc.getCondVisibility('system.platform.linux'):
            return steam.find_root()
        return None

    def import_steam(self):
        root = self.steam_root()
        if not root:
            return
        programs = self.get_programs()

        # Leave out games already listed, whether added by import or by hand
        ids = {steam.app_id(text(p, 'path')) for p in programs}
        titles = {match_key(text(p, 'title')) for p in programs}
        found = [(appid, title, title) for appid, title in steam.installed_games(root)]
        found += [(appid, title, f"{title} (non-Steam)") for appid, title in steam.shortcut_games(root)]
        games = sorted((game for game in found
                        if game[0] not in ids and match_key(game[1]) not in titles),
                       key=lambda game: game[1].lower())

        dialog = xbmcgui.Dialog()
        if not games:
            dialog.notification("Import from Steam", "No new games found", xbmcgui.NOTIFICATION_INFO, 5000)
            return
        chosen = dialog.multiselect("Import from Steam", [label for _, _, label in games])
        if not chosen:
            return

        # Only what's required, so Steam's art is looked up and not copied in
        programs.extend({'title': games[i][1], 'path': steam.URL + games[i][0]} for i in chosen)
        self.save_programs(programs)
        dialog.notification("Success", f"Games imported: {len(chosen)}", xbmcgui.NOTIFICATION_INFO, 5000)
        self.refresh_view()

    def refresh_view(self):
        xbmc.executebuiltin('Container.Refresh')
        # Kodi reloads video widgets after a library scan. Scanning a folder
        # that doesn't exist triggers that without touching the library.
        xbmc.executebuiltin('UpdateLibrary(video,special://home/simplelauncher-refresh/)')

    def add_program_dialog(self):
        self.get_programs()  # report a broken file before asking seven questions
        dialog = xbmcgui.Dialog()
        title = dialog.input("Enter program title")
        if not title:
            return
        # The two required fields come first. The rest can be skipped.
        path = dialog.browse(1, "Select program", "files")
        if not path:
            return
        year = dialog.input("Enter year")
        description = dialog.input("Enter description")
        image = dialog.browse(2, "Select thumbnail image", "files", ".jpg|.png")
        fanart = dialog.browse(2, "Select fanart image", "files", ".jpg|.png")
        clearlogo = dialog.browse(2, "Select clearlogo image", "files", ".png")

        self.add_program(title, year, description, image, fanart, clearlogo, path)
        xbmcgui.Dialog().notification("Success", f"Added program: {title}", xbmcgui.NOTIFICATION_INFO, 5000)

    def show_programs(self):
        programs = self.get_programs()
        listing = []

        is_widget = xbmc.getCondVisibility('Window.IsActive(home)') == 1

        # A game needs a title and a path. Leave out any that don't, and say which.
        incomplete = [str(number) for number, program in enumerate(programs, 1)
                      if not (text(program, 'title') and text(program, 'path'))]
        if incomplete:
            programs = [p for p in programs if text(p, 'title') and text(p, 'path')]
            if not is_widget:
                xbmcgui.Dialog().notification("Missing title or path",
                                              f"Skipped game number {', '.join(incomplete)} in programs.json",
                                              xbmcgui.NOTIFICATION_ERROR, 8000)

        programs.sort(key=self.last_played, reverse=True)

        boxfronts = self.find_art('boxfronts')
        fanarts = self.find_art('fanarts')
        clearlogos = self.find_art('clearlogos')

        plugin_url = f"plugin://{self.addon.getAddonInfo('id')}/"

        steam_root = self.steam_root()

        # Adding is on each game's context menu. With no games there is no menu
        # to open, so offer it as an item instead.
        if not programs:
            list_item = xbmcgui.ListItem(label="[COLOR green]Add Game[/COLOR]")
            listing.append((f"{plugin_url}?action=add", list_item, False))
            if steam_root:
                list_item = xbmcgui.ListItem(label="[COLOR green]Import from Steam[/COLOR]")
                listing.append((f"{plugin_url}?action=import_steam", list_item, False))

        for program in programs:
            list_item = xbmcgui.ListItem(label=text(program, 'title'))

            # Expanded art dictionary to include clearlogo
            # Paths in programs.json win. Blank ones are looked up by title in
            # the artwork folder, then in Steam's own art.
            key = match_key(text(program, 'title'))
            appid = steam.app_id(text(program, 'path'))
            steam_art = steam.art(steam_root, appid) if steam_root and appid else {}
            image = text(program, 'image') or boxfronts.get(key) or steam_art.get('image', '')
            art_dict = {
                'thumb': image,
                'icon': image,
                'poster': image,
                'landscape': image,
                'fanart': text(program, 'fanart') or fanarts.get(key) or steam_art.get('fanart', '')
            }

            # Add clearlogo if it exists
            clearlogo = text(program, 'clearlogo') or clearlogos.get(key) or steam_art.get('clearlogo', '')
            if clearlogo:
                art_dict['clearlogo'] = clearlogo

            list_item.setArt(art_dict)

            info = {
                'title': text(program, 'title'),
                'plot': text(program, 'description')
            }
            if text(program, 'year').isdigit():
                info['year'] = int(text(program, 'year'))
            played = self.last_played(program)
            if played:
                info['lastplayed'] = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(played))
            list_item.setInfo('video', info)

            game = urllib.parse.urlencode({'path': text(program, 'path'), 'title': text(program, 'title')},
                                          quote_via=urllib.parse.quote, safe='')
            menu = [('Add Game', f'RunPlugin({plugin_url}?action=add)')]
            if steam_root:
                menu.append(('Import from Steam', f'RunPlugin({plugin_url}?action=import_steam)'))
            list_item.addContextMenuItems(menu + [
                ('Edit', f'RunPlugin({plugin_url}?action=edit&{game})'),
                ('Remove', f'RunPlugin({plugin_url}?action=remove&{game})')
            ])

            url = f"{plugin_url}?action=launch&path={urllib.parse.quote(text(program, 'path'))}"
            listing.append((url, list_item, False))

        xbmcplugin.addDirectoryItems(handle=int(sys.argv[1]), items=listing, totalItems=len(listing))
        xbmcplugin.setContent(int(sys.argv[1]), 'videos')
        xbmcplugin.addSortMethod(int(sys.argv[1]), xbmcplugin.SORT_METHOD_LASTPLAYED)
        xbmcplugin.endOfDirectory(int(sys.argv[1]))

if __name__ == '__main__':
    launcher = SimpleLauncher()
    params = dict(urllib.parse.parse_qsl(sys.argv[2][1:]))
    try:
        if params.get('action') == 'launch':
            launcher.launch_program(params['path'])
        elif params.get('action') == 'add':
            launcher.add_program_dialog()
        elif params.get('action') == 'import_steam':
            launcher.import_steam()
        elif params.get('action') == 'edit':
            launcher.edit_program(params['path'], params['title'])
        elif params.get('action') == 'remove':
            launcher.remove_program(params['path'], params['title'])
        else:
            launcher.show_programs()
    except LibraryError as e:
        xbmc.log(f"Simple Launcher: {e}", level=xbmc.LOGERROR)
        if xbmc.getCondVisibility('Window.IsActive(home)') != 1:
            xbmcgui.Dialog().ok("Simple Launcher", str(e))
        if not params.get('action'):
            xbmcplugin.endOfDirectory(int(sys.argv[1]), succeeded=False)
