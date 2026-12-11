# Simple Launcher
A decidedly un-advanced add-on to launch Windows, Linux, or macOS programs from within Kodi.

Recent versions have been tested on Linux (Flatpak Kodi), but not on Windows or macOS. Testers welcome.

## Installing
1. Download the zip from the [latest release](https://github.com/mourogers/plugin.program.simplelauncher/releases/latest).
2. In Kodi, go to **Add-ons**, choose **Install from zip file** and pick the download. Kodi may ask you to allow unknown sources first.
3. Open **Simple Launcher** from your program add-ons.

To update, install the newer zip the same way, then restart Kodi. Your games are kept.

**Using Flatpak Kodi?** Do the [one-time setup](#flatpak-kodi) below, or nothing will launch.

## Adding games
When the list is empty, choose **Add Game**. After that, **Add Game** is in each game's context menu.

You'll be asked for a title and the program to run. Year, description and images are optional: back out of any you want to skip.

- **Windows:** pick a program or shortcut.
- **Linux:** pick a `.desktop` shortcut. Outside Flatpak the file is opened with `xdg-open`, which may not run `.desktop` files on every system.
- **macOS:** pick an application or file.

## Importing from Steam (Linux)
1. Choose **Import from Steam** from a game's context menu, or from the list when it's empty.
2. Tick the games you want and confirm.

What's listed:

- Installed Steam games. Games you own but haven't installed are left out.
- Non-Steam games you've added to Steam, marked **(non-Steam)**. Hidden ones are left out, as are those whose program can no longer be found.
- Only games that aren't already in your list, going by Steam ID or title.

Imported games launch through Steam, and use whatever art Steam has. Non-Steam games usually have none, so add it with an [artwork folder](#artwork) or in `programs.json`. Year and description are left blank.

## Editing and removing games
Open a game's context menu:

- **Edit** shows each field. Pick one, change it, and you're returned to the list of fields. Back out when you're done. An empty answer keeps the old value, so to clear a field, edit `programs.json`.
- **Remove** takes the game off the list after you confirm. Nothing is uninstalled.

The list is ordered by when each game was last played.

## Artwork
In the add-on's settings, choose an **Artwork folder** containing any of these subfolders:

| Subfolder | Used for |
|---|---|
| `boxfronts` | Cover |
| `fanarts` | Background |
| `clearlogos` | Logo |

Name each `.jpg` or `.png` after its game. Case, spaces and punctuation are ignored, so `baldurs gate 3.png` matches *Baldur's Gate 3*.

Where there's more than one source, the first of these wins:

1. A path in `programs.json`
2. Your artwork folder
3. Steam's art, for Steam and non-Steam entries

## Editing the library by hand
Games are stored in `programs.json`, in `userdata/addon_data/plugin.program.simplelauncher/` inside Kodi's data folder:

| System | Kodi's data folder |
|---|---|
| Windows | `%APPDATA%\Kodi` |
| Linux | `~/.kodi` |
| Linux (Flatpak) | `~/.var/app/tv.kodi.Kodi/data` |
| macOS | `~/Library/Application Support/Kodi` |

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

- Each game needs only a `title` and a `path`.
- In Windows paths, write `\\` or `/` instead of a single `\`.
- A game imported from Steam has a path like `steam://rungameid/238320`.
- If the file has a mistake, Kodi shows the line number and leaves the file as it is.
- `programs.json.bak` holds the previous version from before the last change made in Kodi.
- Play history is kept in `history.json`, so launching a game never changes `programs.json`.

## Flatpak Kodi
Launching programs from the Flatpak version of Kodi needs session bus access. Run this once, then restart Kodi:

    flatpak override --user --socket=session-bus tv.kodi.Kodi

This lets Kodi, and any of its add-ons, run programs outside the sandbox.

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
