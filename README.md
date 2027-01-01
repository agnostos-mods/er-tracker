# er-tracker

Offline Elden Ring progress map for Windows 11 and Linux/Proton: graces, bosses, items, invaders and
characters, ticked off from the save file and viewable on a phone.

```
game --writes--> save file --read-only--> tracker :8099
                                             |- this PC: no key
                                             '- phone: key once, then cookie
```

It only reads the save file, never changes it, and never looks at the game process. The map
is made on your PC from your own copy of the game.

## Windows 11 (test version)

> **Not yet tried with the real game on Windows.** Automatic tests pass on Windows, and its
> parts were tried one by one with a made-up game under Wine. Still open:
>
> - reading the map data from a real installation
> - following the save while the game runs. The tracker only reads the save, and only once it
>   has not changed for a moment. Still, **make a copy of `%APPDATA%\EldenRing` first.**
> - whether Smart App Control blocks a part of it (see below)
> - the icon on a real taskbar, and phone access through the Windows firewall
>
> Did it work, or not? Both are worth a message under "Issues". If reading the map data failed, add
> `cache\extract.log` from the tracker's folder. "Show log" opens another file, with your Windows user name,
> Steam ID and the key for phones in it: remove those first.

For Elden Ring from Steam. Nothing to install, no administrator rights.

1. Download `er-tracker-windows.zip` under [Releases](../../releases) and unpack all of it into a
   folder of your own, not under `Program Files`.
2. Open **Elden Ring Tracker.exe**. Its icon, a map pin, appears next to the clock, perhaps behind
   the small arrow.
3. Say OK to reading the map data. It takes a few minutes, once.
4. Click the icon to open the map. A right click shows the menu: stop, phones, start at login, save
   folder, map data, log.

**After a game patch:** "Update map data" in the menu. **A new version of the tracker:** quit it, unpack
the new ZIP into a new folder, read the map data again and delete the old folder. Settings and check
marks stay; "Start at login" has to be switched on again.

**Removing it:** switch off "Start at login", quit, and delete the folder and `%LOCALAPPDATA%\er-tracker`.

**If Windows refuses something:** "Elden Ring Tracker.exe" is the signed `pythonw.exe` of the Python
Software Foundation under another name, so Windows may call it Python. One part has no signature:
Pillow, which makes the pictures when the map data is read. Smart App Control, where it is switched
on, may block it; the tracker then says so. Windows has no exception for single programs there. It
is your decision whether the map is worth switching it off for.

**Phones** have no access until you allow it in the menu. Windows then asks whether Python may be
reached from the network: allow private networks only.

**The network:** the tracker contacts nobody. On Linux it runs in a container without any network, so it
could not even if it tried. Windows offers nothing that simple, so there you rely on the code:
it only answers on its own port, and the page is forbidden to load anything from elsewhere.

## Linux

The server runs in a container without network and with its own process namespace: it could
neither contact anybody nor see the game, even if it tried. A systemd socket passes the port in.

Needs Podman with Quadlet support, systemd, `curl`, Python with PyGObject for the tray icon, and a desktop that
shows tray icons (made for KDE Plasma; the dialogs use `kdialog`). Developed on Fedora with
Elden Ring from Steam.

```bash
git clone https://github.com/agnostos-mods/er-tracker.git && cd er-tracker
./er-tracker build      # downloads and builds the tools
./er-tracker extract    # reads your copy of the game, takes a few minutes
./er-tracker install    # then start "Elden Ring Tracker" from the application menu
```

Game on another drive: `ER_STEAMAPPS=/path/to/steamapps` before `extract` and `install`.

### Commands

| | |
|---|---|
| `./er-tracker build` | build the toolchain image (the only step that uses the network) |
| `./er-tracker extract` | game files -> tiles, icons, markers; repeat after a game patch or an update of the tracker. Full log: `cache/extract.log` |
| `./er-tracker install` | app menu entry and user units; repeat after an update or after moving the repo |
| `start` / `stop` / `open` / `lan on\|off` / `autostart on\|off` / `link` / `status` | what the tray menu does |
| `./er-tracker save [folder\|normal]` | show or change the save folder, also in the tray menu |
| `./er-tracker uninstall` | |

"Elden Ring Tracker" in the application menu starts the server and puts an icon in the
tray; quitting it stops the server. Settings live in `~/.config/er-tracker.conf`.

Overrides, remembered by `install`: `ER_STEAMAPPS`, `ER_GAME_DIR`, `ER_SAVE_DIR`, `ER_MAP_PORT`.
Tests: `python3 -m unittest discover -s test -p 'test_[mst]*.py'` for the server, and everything with
`podman run --rm --network=none -v "$PWD:/app:ro" --security-opt=label=disable -w /app localhost/er-tracker:latest /opt/venv/bin/python -m unittest discover test`.

## Modded play

Saves are recognised by content, not by name, up to three folders deep.

- **Separate save next to the normal one** (me3: `savefile = "Modded.sl2"` in the profile): nothing to
  set up. Pick it under "Save file" in the sidebar.
- **Separate folder** (another Proton prefix, for example): "Change the save folder..." in the tray, or on
  Linux `./er-tracker save <folder>`. "Back to the normal save folder" undoes it.

At start the map opens the save that was played or picked last. Copies in subfolders only open when picked.
Item places come from the unmodded game. Manual check marks are shared by all saves and characters.

## Changing the design

`web/` is served straight from this folder; edit and reload the page.

| What | Where |
|---|---|
| categories: names, colours, icons, symbol size, which are off at first | `web/js/categories.js` |
| an icon redrawn under the same name | raise `ICON_REV` in `web/js/symbols.js` |
| boss, invader, scarab, character, rune symbols | `icons-src/make_icons.py` |
| item shown for a category | `ITEMS` in `tools/extract_item_icons.py`, then `extract`; overview in `cache/item-icons.png` |
| how a marker is drawn | `web/js/symbols.js`, and which share one number in `web/js/arrange.js` |
| layout and colours | `web/css/theme.css`, `web/css/map.css` |
| texts | where they are shown: `web/index.html`, `web/js/popup.js`, `web/js/sidebar.js` |

After a change in `server/`: `systemctl --user restart er-tracker`, on Windows stop and start it in the menu.

## Limits

- As fresh as the last save the game wrote.
- Wiki links are built from the item name and open in a new tab. Nothing is fetched from the
  wiki, and a few links may miss.
- Characters are shown at every stop of their story. For 15 of them the popup says where that
  story stands in your save (`data/npc-states.json`). They do not count towards progress.
- Enemies that never come back and surely drop something (scarabs above all) are symbols of
  their own. What they and bosses or invaders give, or may give, is in the popup and found by
  the search, not by the item filters. Loot of ordinary enemies, items inside breakable objects, shop
  goods and a few script-spawned items are missing.
- Places count as discovered only where the game keeps a flag for that (62100-62999); the
  others, and all unnamed landmarks, are plain signposts. `track_place` in `server/markers.py`.
- Plants and other gathering spots (most gloveworts) are missing: the save does not record them
  as event flags, which is all the tracker reads.
- LAN traffic is plain HTTP: someone sniffing the network could read the key.
- Generated tiles, icons and markers are game assets. They are gitignored; keep it that way.

## Origin and licence

**The idea comes from [EldenRingMap](https://github.com/egormagurin/EldenRingMap) by Egor
Magurin**: a map in the browser that follows the save file. This project began as a changed
copy of it, with the first Linux version by [xizha127](https://github.com/xizha127/EldenRingMap)
as a guide. Its code has since been written anew, from the sources below. Thank you both!

Copyright (C) 2026 agnostos-mods. Free software under the [GPL, version 3](LICENSE) or later,
without any warranty.

What it builds on, with links and licences in the files named:

- file formats: SoulsFormats, UXM, soulstruct, fstools-rs, EROverlay (`tools/gamefiles/NOTICE.txt`)
- save layout: EldenRing-SaveForge, ER-Save-Editor, EldenRingSaveCopier (`server/NOTICE.txt`)
- item categories, event layouts, enemy names:
  [Map for Goblins](https://github.com/VirusAlex/ERR-MapForGoblins-DLL) (`data/mfg/NOTICE.txt`)
- where event flags are stored: [ER-Save-Lib](https://github.com/ClayAmore/ER-Save-Lib)
- character stories: [soulsmods event flag reference](https://soulsmods.github.io/elden-ring-eventparam/)
- decompression on Linux: [linoodle](https://github.com/McSimp/linoodle), fetched and built by `build`

Not affiliated with FromSoftware or Bandai Namco. Elden Ring and everything `extract` takes from
it belong to them. None of that is in this repository, and the licence above does not cover it.
