# plugin.program.simplelauncher
A decidedly un-advanced addon to launch Windows, Linux, or macOS programs from within Kodi. 

Wildly untested.

## Editing the library by hand
Games are stored in `programs.json` in the add-on's `addon_data` folder. The previous version is kept as `programs.json.bak` whenever a game is added, edited or removed.

## Flatpak Kodi
Launching programs from the Flatpak version of Kodi needs session bus access:

    flatpak override --user --socket=session-bus tv.kodi.Kodi

This lets Kodi run programs outside its sandbox.

## Changes

### 1.1.0
- Edit shows a menu of fields, so you can change just one

### 1.0.22
- Fixed Edit and Remove acting on the wrong game
- Editing: an empty or cancelled prompt keeps the old value; cancelling the title stops the edit
- The library is saved safely, indented, with one backup
- A message is shown when a game can't be found, and it isn't marked as played
- Linux: games can be launched from Flatpak Kodi
