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
import subprocess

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
        programs = self.get_programs()
        index = self.find_program(programs, path, title)
        if index is None:
            return
        program = programs[index]
        dialog = xbmcgui.Dialog()

        # Kodi returns an empty value when a prompt is cancelled, so an empty
        # answer keeps what was there. Cancelling the title stops the edit.
        title = dialog.input("Enter program title", defaultt=program['title'])
        if not title:
            return

        def ask(key, heading):
            old = program.get(key, '')
            return dialog.input(heading, defaultt=old) or old

        def pick(key, kind, heading, mask=''):
            old = program.get(key, '')
            return dialog.browse(kind, heading, "files", mask, defaultt=old) or old

        year = ask('year', "Enter year")
        description = ask('description', "Enter description")
        image = pick('image', 2, "Select thumbnail image", ".jpg|.png")
        fanart = pick('fanart', 2, "Select fanart image", ".jpg|.png")
        clearlogo = pick('clearlogo', 2, "Select clearlogo image", ".png")
        path = pick('path', 1, "Select program")

        # update() keeps any extra fields added by hand
        program.update({
            'title': title,
            'year': year,
            'description': description,
            'image': image,
            'fanart': fanart,
            'clearlogo': clearlogo,
            'path': path
        })
        self.save_programs(programs)
        xbmcgui.Dialog().notification("Success", f"Updated program: {title}", xbmcgui.NOTIFICATION_INFO, 5000)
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
            return subprocess.call(['flatpak-spawn', '--host', 'test', '-e', path]) == 0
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

    def launch_program(self, path):
        # Windows also accepts things that aren't files, so there we just try
        # to start it and report a failure
        if not xbmc.getCondVisibility('system.platform.windows') and not self.path_exists(path):
            self.notify_launch_error(f"File not found: {path}")
            return

        if xbmc.getCondVisibility('system.platform.windows'):
            try:
                os.startfile(path)
            except OSError as e:
                self.notify_launch_error(str(e))
                return
        elif xbmc.getCondVisibility('system.platform.linux'):
            try:
                import os
                import re
                import subprocess
                
                xbmc.log(f"Attempting to launch desktop file: {path}", level=xbmc.LOGINFO)
                
                # Parse the .desktop file to extract the Exec command
                try:
                    with open(path, 'r') as f:
                        desktop_content = f.readlines()
                    
                    exec_cmd = None
                    for line in desktop_content:
                        if line.startswith('Exec='):
                            exec_cmd = line[5:].strip()
                            break
                    
                    if exec_cmd:
                        xbmc.log(f"Found Exec command: {exec_cmd}", level=xbmc.LOGINFO)
                        
                        # Check if it's a Steam URL
                        if 'steam://' in exec_cmd:
                            xbmc.log("Detected Steam URL, handling specifically", level=xbmc.LOGINFO)
                            
                            # Extract the Steam URL
                            steam_url_match = re.search(r'steam://\S+', exec_cmd)
                            if steam_url_match:
                                steam_url = steam_url_match.group(0)
                                xbmc.log(f"Extracted Steam URL: {steam_url}", level=xbmc.LOGINFO)
                                
                                # Launch the Steam URL using flatpak-spawn
                                subprocess.Popen(['flatpak-spawn', '--host', 'xdg-open', steam_url])
                                xbmc.log(f"Launched Steam URL with xdg-open: {steam_url}", level=xbmc.LOGINFO)
                            else:
                                # If we couldn't extract the URL, just run the command
                                subprocess.Popen(['flatpak-spawn', '--host', 'sh', '-c', exec_cmd])
                                xbmc.log(f"Launched full command: {exec_cmd}", level=xbmc.LOGINFO)
                        else:
                            # Not a Steam URL, just run the command normally
                            subprocess.Popen(['flatpak-spawn', '--host', 'sh', '-c', exec_cmd])
                            xbmc.log(f"Launched command: {exec_cmd}", level=xbmc.LOGINFO)
                    else:
                        xbmc.log("No Exec line found in .desktop file, falling back to xdg-open", level=xbmc.LOGERROR)
                        subprocess.Popen(['flatpak-spawn', '--host', 'xdg-open', path])
                except Exception as e:
                    xbmc.log(f"Error processing .desktop file: {e}", level=xbmc.LOGERROR)
                    # Fall back to xdg-open
                    subprocess.Popen(['flatpak-spawn', '--host', 'xdg-open', path])
            except Exception as e:
                xbmc.log(f"All launch methods failed: {e}", level=xbmc.LOGERROR)
                print(f"An error occurred while trying to launch: {e}")
                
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