# plugin.program.simplelauncher
A decidedly un-advanced addon to launch Windows, Linux, or macOS programs from within Kodi. 

Wildly untested.

## Editing the library by hand
Games are stored in `programs.json` in the add-on's `addon_data` folder. The previous version is kept as `programs.json.bak` whenever a game is added, edited or removed.

A sample with one minimal entry and one using every field:

```json
[
  {
    "title": "Outlast",
    "path": "/home/me/Desktop/Outlast.desktop"
  },
  {
    "title": "Katamari Damacy",
    "year": "2004",
    "description": "Roll the katamari and make it bigger.",
    "image": "/home/me/art/boxfronts/Katamari Damacy.jpg",
    "fanart": "/home/me/art/fanarts/Katamari Damacy.jpg",
    "clearlogo": "/home/me/art/clearlogos/Katamari Damacy.png",
    "path": "C:/Games/Katamari Damacy.lnk"
  }
]
```

Each game needs only a `title` and a `path`. In Windows paths, write `\\` or `/` instead of a single `\`.

Play history is kept separately in `history.json`, so launching a game never changes `programs.json`.

## Artwork by title
In the add-on's settings, choose an artwork folder containing any of `boxfronts`, `fanarts` and `clearlogos`. A `.jpg` or `.png` named after a game is used when that game's `image`, `fanart` or `clearlogo` is blank or missing. Case, spaces and punctuation are ignored.

## Importing from Steam (Linux)
Choose **Import from Steam** from a game's context menu, or from the list when it's empty, and tick the games to add. Non-Steam games added to Steam are included; hidden games and missing programs are not. Games already listed are left out. Imported games use the art Steam has downloaded unless you set your own.

## Flatpak Kodi
Launching programs from the Flatpak version of Kodi needs session bus access:

    flatpak override --user --socket=session-bus tv.kodi.Kodi

This lets Kodi run programs outside its sandbox.

## Changes

### 1.2.0
- Linux: import installed Steam and non-Steam games, with any art Steam has

### 1.1.0
- **Add New Program has moved:** it's now **Add Game** in each game's context menu. The item only appears in the list when there are no games
- Edit and Remove are available from home screen widgets too
- Remove asks for confirmation
- Edit shows a menu of fields, so you can change just one
- Only `title` and `path` are required
- Blank artwork is found by title in an artwork folder
- Home screen widgets reload after launching or changing a game
- A mistake in `programs.json` is reported with its line number
- Play history is stored in its own file; dates from older versions are still used

### 1.0.22
- Fixed Edit and Remove acting on the wrong game
- Editing: an empty or cancelled prompt keeps the old value; cancelling the title stops the edit
- The library is saved safely, indented, with one backup
- A message is shown when a game can't be found, and it isn't marked as played
- Linux: games can be launched from Flatpak Kodi
