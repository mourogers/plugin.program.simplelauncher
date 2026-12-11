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

class SimpleLauncher:
    def __init__(self):
        self.addon = xbmcaddon.Addon()
        self.addon_path = xbmcvfs.translatePath(self.addon.getAddonInfo('path'))
        self.data_path = xbmcvfs.translatePath(self.addon.getAddonInfo('profile'))
        if not os.path.exists(self.data_path):
            os.makedirs(self.data_path)
        self.programs_file = os.path.join(self.data_path, 'programs.json')

    def get_programs(self):
        if not os.path.exists(self.programs_file):
            return []
        try:
            # utf-8-sig also accepts the marker some Windows editors add
            with open(self.programs_file, 'r', encoding='utf-8-sig') as f:
                return json.load(f)
        except UnicodeDecodeError:
            # Hand-edited and saved in the system's own encoding
            with open(self.programs_file, 'r') as f:
                return json.load(f)

    def save_programs(self, programs, backup=True):
        # Write a new file and swap it in, so a crash can't leave half a library
        temp_file = self.programs_file + '.tmp'
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(programs, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        if backup and os.path.exists(self.programs_file):
            shutil.copyfile(self.programs_file, self.programs_file + '.bak')
        os.replace(temp_file, self.programs_file)

    def find_program(self, programs, path, title):
        # The list on screen is sorted differently from the file, so look the
        # game up by what it is, not by its position.
        for index, program in enumerate(programs):
            if program.get('path') == path and program.get('title') == title:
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
            'path': path,
            'lastplayed': 0
        })
        self.save_programs(programs)
        self.refresh_view()

    def edit_program(self, path, title):
        # (key, label, browse type, file mask). No browse type means typed text.
        fields = [
            ('title', "Title", None, ''),
            ('year', "Year", None, ''),
            ('description', "Description", None, ''),
            ('image', "Thumbnail", 2, ".jpg|.png"),
            ('fanart', "Fanart", 2, ".jpg|.png"),
            ('clearlogo', "Clearlogo", 2, ".png"),
            ('path', "Program", 1, ''),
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

            choices = [f"{label}: {program.get(key, '')}" for key, label, _, _ in fields]
            selected = dialog.select(f"Edit {title}", choices, preselect=selected)
            if selected < 0:  # backed out of the menu
                break

            key, label, kind, mask = fields[selected]
            old = program.get(key, '')
            if kind is None:
                new = dialog.input(f"Enter {label.lower()}", defaultt=old)
            else:
                new = dialog.browse(kind, f"Select {label.lower()}", "files", mask, defaultt=old)

            # Kodi returns an empty value when cancelled, so keep what was there
            if not new or new == old:
                continue

            program[key] = new
            # One backup per visit to this menu, so it holds the game as it was
            self.save_programs(programs, backup=not changed)
            changed = True
            path, title = program['path'], program['title']

        if changed:
            self.refresh_view()

    def remove_program(self, path, title):
        programs = self.get_programs()
        index = self.find_program(programs, path, title)
        if index is None:
            return
        removed_program = programs.pop(index)
        self.save_programs(programs)
        xbmcgui.Dialog().notification("Success", f"Removed program: {removed_program['title']}", xbmcgui.NOTIFICATION_INFO, 5000)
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
        programs = self.get_programs()
        for program in programs:
            if program['path'] == path:
                program['lastplayed'] = int(time.time())
                break
        self.save_programs(programs, backup=False)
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

    def refresh_view(self):
        xbmc.executebuiltin('Container.Refresh')
        xbmc.executebuiltin('RefreshRSS')  # This updates widgets

    def add_program_dialog(self):
        dialog = xbmcgui.Dialog()
        title = dialog.input("Enter program title")
        if not title:
            return
        year = dialog.input("Enter year")
        description = dialog.input("Enter description")
        image = dialog.browse(2, "Select thumbnail image", "files", ".jpg|.png")
        fanart = dialog.browse(2, "Select fanart image", "files", ".jpg|.png")
        clearlogo = dialog.browse(2, "Select clearlogo image", "files", ".png")
        path = dialog.browse(1, "Select program", "files")

        if title and path:
            self.add_program(title, year, description, image, fanart, clearlogo, path)
            xbmcgui.Dialog().notification("Success", f"Added program: {title}", xbmcgui.NOTIFICATION_INFO, 5000)
        else:
            xbmcgui.Dialog().notification("Error", "Failed to add program", xbmcgui.NOTIFICATION_ERROR, 5000)

    def show_programs(self):
        programs = self.get_programs()
        listing = []

        is_widget = xbmc.getCondVisibility('Window.IsActive(home)') == 1

        programs.sort(key=lambda x: x['lastplayed'], reverse=True)

        if not is_widget:
            list_item = xbmcgui.ListItem(label="[COLOR green]Add New Program[/COLOR]")
            url = f"plugin://{self.addon.getAddonInfo('id')}/?action=add"
            listing.append((url, list_item, True))

        for program in programs:
            list_item = xbmcgui.ListItem(label=program['title'])

            # Expanded art dictionary to include clearlogo
            art_dict = {
                'thumb': program['image'],
                'icon': program['image'],
                'poster': program['image'],
                'landscape': program['image'],
                'fanart': program['fanart']
            }

            # Add clearlogo if it exists
            if program.get('clearlogo'):
                art_dict['clearlogo'] = program['clearlogo']

            list_item.setArt(art_dict)

            list_item.setInfo('video', {
                'title': program['title'],
                'year': program['year'],
                'plot': program['description'],
                'lastplayed': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(program['lastplayed']))
            })

            if not is_widget:
                game = urllib.parse.urlencode({'path': program['path'], 'title': program['title']},
                                              quote_via=urllib.parse.quote, safe='')
                list_item.addContextMenuItems([
                    ('Edit', f'RunPlugin(plugin://{self.addon.getAddonInfo("id")}/?action=edit&{game})'),
                    ('Remove', f'RunPlugin(plugin://{self.addon.getAddonInfo("id")}/?action=remove&{game})')
                ])

            url = f"plugin://{self.addon.getAddonInfo('id')}/?action=launch&path={urllib.parse.quote(program['path'])}"
            listing.append((url, list_item, False))

        xbmcplugin.addDirectoryItems(handle=int(sys.argv[1]), items=listing, totalItems=len(listing))
        xbmcplugin.setContent(int(sys.argv[1]), 'videos')
        xbmcplugin.addSortMethod(int(sys.argv[1]), xbmcplugin.SORT_METHOD_LASTPLAYED)
        xbmcplugin.endOfDirectory(int(sys.argv[1]))

if __name__ == '__main__':
    launcher = SimpleLauncher()
    params = dict(urllib.parse.parse_qsl(sys.argv[2][1:]))
    if params.get('action') == 'launch':
        launcher.launch_program(params['path'])
    elif params.get('action') == 'add':
        launcher.add_program_dialog()
    elif params.get('action') == 'edit':
        launcher.edit_program(params['path'], params['title'])
    elif params.get('action') == 'remove':
        launcher.remove_program(params['path'], params['title'])
    else:
        launcher.show_programs()