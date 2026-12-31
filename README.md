# er-tracker

Offline Elden Ring progress map for Linux/Proton: graces, bosses, items, invaders and
characters, ticked off from the save file and viewable on a phone.

```
game --writes--> save file --read-only--> container, no network --> systemd socket :8099
                                                                       |- this PC: no key
                                                                       '- phone: key once, then cookie
```

It only reads the save file and never looks at the game process. The container has its
own process namespace, so it could not see the game even if it tried.

## Set up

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

## Commands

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
Tests: `python3 -m unittest discover -s test -p 'test_[ms]*.py'` for the server, and everything with
`podman run --rm --network=none -v "$PWD:/app:ro" --security-opt=label=disable -w /app localhost/er-tracker:latest /opt/venv/bin/python -m unittest discover test`.

## Modded play

Saves are recognised by content, not by name, up to three folders deep.

- **Separate save next to the normal one** (me3: `savefile = "Modded.sl2"` in the profile): nothing to
  set up. Pick it under "Save file" in the sidebar.
- **Separate folder** (another Proton prefix, for example): "Change the save folder..." in the tray, or
  `./er-tracker save <folder>`. "Back to the normal save folder" undoes it.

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

After a change in `server/`: `systemctl --user restart er-tracker`.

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
