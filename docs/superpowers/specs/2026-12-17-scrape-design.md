# scrape: artwork for the console's games

Approved by the owner on 2026-12-17, after doing it by hand on the AYANEO Pocket Air Mini.

## Why

A frontend without covers is hard to browse. The owner usually has most covers
already on the computer (RetroBat, an older ES-DE, RetroArch thumbnails), so
downloading everything again is slow and wasteful. On the AYANEO, 505 of 516
covers were already on the PC; only 11 had to come from libretro.

## Goals

- Ask first which media the person wants: covers only, or also screenshots and
  title screens. libretro has no videos: if someone wants videos, explain ES-DE's
  own scraper with a ScreenScraper account, and do not run it for them.
- Use the computer's images first, libretro-thumbnails second.
- Only add files to the console. Never replace or delete media that is there.
- Name files the way ES-DE looks for them.

## Non-goals (version 1)

- Frontends other than ES-DE (Cocoon, Daijishō…): later.
- Videos, marquees, 3D boxes, manuals.
- Writing gamelists or game descriptions.

## Approaches

1. **Commands in the plugin tool, with tests; the skill says when to use them.** Chosen:
   the traps found on the AYANEO are fixed once in tested code.
2. Skill text only, Claude writes a script each time. Rejected: different every
   time, and the same mistakes come back.
3. ES-DE's built-in scraper. Rejected: no libretro, needs an account, ignores the
   covers on the PC.

## Design

Three commands under a new `art` group of `handheld.py`, code in `handheld_lib/art.py`,
system names in `data/art-systems.json`.

### `art plan --roms R --source DIR... [--media covers,screenshots,titlescreens] [--dat FILE] [--esde DIR] [--out plan.json]`

Read only. Lists what is on the console, what the computer has, and what libretro has.

- Console games: the entries of each `R/<system>` folder. Files that are games;
  folders with an extension (ES-DE "folder as file", e.g. `Game.m3u/`) count as one
  game; plain folders (Naomi GD-ROM data) are skipped.
- ES-DE media name: file name without extension; **for a folder, its full name**
  (`Game.m3u` → `Game.m3u.png`). Without that ES-DE shows no image (seen on the AYANEO).
- Already on the console: anything in `<esde>/downloaded_media/<system>/<media>/` with
  that name and any image extension. Those games are left out.
- Computer sources, each `--source` searched recursively for three layouts:
  - EmulationStation/RetroBat/Batocera: `<sys>/images/<name>-thumb.(png|jpg)` is the cover.
  - ES-DE: `<sys>/<covers|screenshots|titlescreens>/<name>.(png|jpg)`.
  - libretro/RetroArch thumbnails: `<Libretro System>/Named_Boxarts|Named_Snaps|Named_Titles/<name>.png`.
  The system folder can have other names (`gc` ↔ `gamecube`, `cps` ↔ `cps1/2/3`): the
  table in `art-systems.json` lists them. Arcade systems also search each other.
- Matching: same name first ("exact"). Otherwise the title without tags in
  brackets, `&`/`and`/`_` ignored ("probable": the person should look at those).
  Arcade clones fall back to the parent from the DAT (`cloneof`).
- libretro: names come from the repository's file list (GitHub API, one request per
  system, kept in a cache folder). Prefer the exact name, then a name without Beta/Demo/
  Kiosk/Proto, then the most region and language tags in common, then the shortest.
  Arcade repos are too big to list: with `--dat`, the expected name is the DAT
  description (and then the parent's); it is checked when downloading.
- Output: per system, how many are already there, from the computer, from libretro and
  not found; every "probable" and "not found" game by name. `--out` writes the plan as JSON.

### `art fetch PLAN [--cache DIR]`

Downloads the libretro images in the plan from `raw.githubusercontent.com`
(`thumbnails.libretro.com` missed some files). Ask before running it.

- Checks the PNG/JPEG signature. A short text file is a git symlink to another
  image in the same folder: follow it once.
- Writes `.part` and renames; files already in the cache are not downloaded again.
- A file that cannot be found is reported and left out; the rest goes on.
- Updates the plan with the local file.

### `art push PLAN [--esde DIR]`

Copies to `<esde>/downloaded_media/<system>/<media>/`. Ask before running it.

- Stops ES-DE first (`am force-stop org.es_de.frontend`) and says so.
- Lists the console again and skips anything that is already there: never overwrites.
- Copies everything in one `adb push` of a staged folder (fast), then counts the files.
- Windows `adb.exe` from WSL gets a Windows path.

### Skill `scrape`

- Asks which media; says videos are not from libretro.
- Asks where the computer's images are (suggest RetroBat/ES-DE/RetroArch folders it finds).
- `art plan`, shows the summary and the "probable" ones, asks before `fetch` and `push`.
- After `push`, opens ES-DE and looks at one system, including one multi-disc game.
- Never downloads games, BIOS or anything but artwork.

## Testing

- Unit tests with temp folders and the fake adb: each layout, exact vs probable,
  folder-as-file names, skip existing, arcade parent, libretro choice, symlink
  following, bad download, no overwrite on push.
- Real run on the AYANEO: the plan must say every game already has a cover. Then remove
  one system's covers on the console and check the skill puts them back.
