# How it works

For anyone who wants to change the tracker or check what it does. To use it, the
[README](../README.md) is enough.

Two things meet on the map: what the game's own files say about the world, read once by
`extract`, and what the save says about you, read again after every autosave.

## The save

A PC save is a container (BND4) with a checksum in front of each part: ten characters, a
list of them for the load screen, and a copy of the game's rules. Nothing is encrypted.

- **Half-written files.** The game takes a moment to write, and the size never changes.
  Only the checksums tell a finished file from an unfinished one, so when one is wrong,
  `server/save.py` waits a little and reads again.
- **Out of the game's way.** On Windows, an open file can keep another program from writing it.
  `server/sharing.py` allows everything meanwhile, and there the save is read only after it has
  not changed for a moment.
- **No fixed places.** Several lists inside a character vary in length, so the event flags
  move around from save to save. The reader steps over every part in order and stops when
  something is not as expected: an impossible length, no face data where it belongs, flags
  that do not end where they should. An error is better than a wrong map.
- **Which character?** The save does not say who is being played, but only that one's
  playtime grows. The map follows it until you pick another one.
- **Which file?** Saves are recognised by content (`server/saves.py`), because mod loaders
  use names of their own.

## Event flags

Nearly everything the game remembers about the world is a numbered yes or no: a grace
found, a boss beaten, an item taken. They are stored in blocks of 1000, that is 125 bytes,
in an order of their own. `data/eventflag_bst.txt` lists which block is where:

```
flag 1045540001   block 1045540 -> place P     byte P * 125 + 1 // 8,  bit 1 from the left
```

Each marker knows its flag, so progress is a lookup and never a guess.

## Positions

The open world is a grid of cells, 256 m wide, each with its origin in the middle. One metre
is one pixel of the map picture, which begins at column 28 and ends at row 64:

```
x = (column - 28) * 256 + 128 + east
y = (64 - row) * 256 + 128 - north
```

Dungeons have coordinates of their own. A table of the game (`WorldMapLegacyConvParam`)
says which point of a dungeon is which point of the open world, sometimes by way of another
dungeon. Most have several rows that agree. For Crumbling Farum Azula, the Haligtree and the
Finger Birthing Grounds they do not, because the picture shows these far from where one
enters. There the row that the game marks as its base point counts. `tools/worldmap.py` does
this for markers and for the player alike.

## The map picture

The game stores each tile in many versions, depending on the map fragments found and on
what has happened in the world. A mask per tile says which version belongs to the complete
map. Going by the file names alone gives a patchwork. `extract_tiles.py` picks the right
ones, puts them together and cuts them into a pyramid of zoom levels.

The game's archives are encrypted with public keys and mostly compressed with Oodle. The
decompressor is the DLL that comes with the game; it is not part of this project.

## What the server gives away

It listens on one port, answers this PC, and other devices only with the access key. The
browser never learns paths or the Steam id. In the container the server has no network of
its own: systemd passes in the one open socket.

## The ZIP for Windows

`windows/package/build.py` puts it together from the official Python, Pillow and this
repository. Windows 11 may refuse programs without a signature (Smart App Control), so there are
as few as possible: "Elden Ring Tracker.exe" is Python's own signed `pythonw.exe` under another
name, decryption comes from Windows itself, and Zstandard from Python. Only Pillow remains. It is
needed for reading the map data, not for the map.

## Layout

```
er-tracker              every command; the tray only calls it
tray/er-tracker-tray    tray icon and menu
deploy/                 templates for the systemd units and the app menu entry
server/
  main.py               the web server and its options; Python's own library only
  tracker.py            follows the save, keeps the check marks, informs open pages
  saves.py              finds the save files
  save.py               save -> characters, event flags, position; tolerates half-written files
  sharing.py            opens the save without hindering the game
  markers.py            joins the generated files, groups caves, merges characters
  access.py             access key, Host and cross-site checks
web/                    plain JavaScript modules, nothing to build
  index.html, css/      the page; theme.css is shared with the phone page
  js/main.js            start, and what the server sends
  js/state.js           markers, progress, the choices in the sidebar
  js/categories.js      what there is to show, and how it looks
  js/map.js             moving, zooming and drawing the tiles
  js/arrange.js         which symbols share one spot or make room for another
  js/symbols.js         drawing them
  js/world.js           the map with everything on it: labels, player, pointing
  js/popup.js, sidebar.js, dom.js
  js/qr.js, phone.js    the QR code page
tools/                  run in this order by ./er-tracker extract
  extract_tiles.py      game archives -> tile pyramid
  extract_places.py     graces, bosses, places, fragments -> markers.json, legacy-conv.json
  find_maps.py          which map files exist
  extract_items.py      map files + event scripts -> items.json
  extract_map_symbols.py  the game's own map symbols
  extract_item_icons.py item category symbols from the inventory pictures
  extract_characters.py characters, invaders, boss positions -> characters.json
  report.py             the summary at the end
  categories.py         item id -> category
  worldmap.py           coordinates in a map -> pixel on the big map
  common.py             what the scripts above share
  gamefiles/            readers for archives, bundles, tables, texts, maps, tiles; decryption
windows/                Windows only
  find.py               the game, through Steam's own files, and the save folder
  extract.py            runs the steps above; the same as in ./er-tracker, which a test checks
  tray.py               icon and menu; the server starts after the icon and ends with it
  control.py            what the menu entries do; settings in %LOCALAPPDATA%\er-tracker
  winapi.py             the calls into Windows itself
  package/              makes the ZIP: build.py, check.py, and what starts the tray
icons-src/              draws the symbols made for this project
data/
  eventflag_bst.txt     flag block -> group table
  npc-states.json       flags for the stage of a character's story
  mfg/                  id lists and names from Map for Goblins
```
