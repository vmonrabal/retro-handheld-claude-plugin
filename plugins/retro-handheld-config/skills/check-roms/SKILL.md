---
name: check-roms
description: Check game files on the computer before copying them to a retro handheld. Use when arcade games (FinalBurn Neo, CPS, Neo Geo, MAME) may be incomplete or need a parent or BIOS, when disc images may be missing tracks, or to rebuild broken arcade sets from other files the owner has.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" check arcade *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" check arcade *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" check arcade *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" check discs *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" check discs *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" check discs *), Read(/${CLAUDE_PLUGIN_ROOT}/reference/**), Read(/${CLAUDE_PLUGIN_ROOT}/devices/**)
---

# Check game files

Reply in the language the person writes in. Read
[the safety rules](${CLAUDE_PLUGIN_ROOT}/reference/safety.md) before doing anything.

## The tool

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" <command>
```

Keep the quotes and run one command per call. If `python3` does not exist, use
`python` or `py`. `check arcade` and `check discs` only read. `check dat` downloads
a file and `check repair` writes new files: ask first.

This skill works on files **on this computer**, before they go to the console.
Never search for, link to or download games or BIOS. Work only with what the owner has.

## Arcade games

An arcade game is a zip with many files. Each emulator expects an exact set, listed
in its DAT. A zip with the right name can still fail to start.

1. Ask which emulator will run them. FinalBurn Neo runs most CPS, Neo Geo and
   classic arcade games; MAME 2003-Plus is the other choice in this tool.
2. Download its DAT once: `check dat fbneo` (or `check dat mame2003-plus`). It is a
   list of names and checksums, not games. If the download is broken, the tool says
   so and saves nothing: tell the owner and stop, do not look for copies elsewhere.
3. Check the folder: `check arcade FOLDER --dat retro-handheld/dats/fbneo.dat`. If
   the owner has chosen some games, pass them with `--names`, one per line in a file
   or separated by commas.
4. Ask the owner for other folders with arcade zips, such as other frontends or old
   backups, and add each one with `--source`. Missing pieces are often there.
5. Explain the result in plain words:
   - **complete**: will start.
   - **needs parent** or **needs bios**: copy that zip too, into the same folder.
   - **missing N**: some files are missing. **repairable** means they are in the
     sources.
   - **not in folder**: not in that folder, but a complete set can be built from
     the sources.
   - **damaged** or **unknown**: the zip cannot be read, or the emulator does not
     know that name. Another version of the game may work: check it with `--names`.
   - Missing files that are only tiny PAL or PLD chips (a few hundred bytes) often
     do not stop FinalBurn Neo. Copy the set and launch it before calling it broken.
6. To fix them, ask first, then run `check repair` with the same options and
   `--out NEWFOLDER`. It writes complete zips to that new folder and never changes
   the originals. Copy to the console from there.

Mention that tools like ClrMamePro or RomVault do this for whole collections, if the
owner wants to go further.

## Disc images

Run `check discs FOLDER`. It finds `.cue`, `.gdi` and `.m3u` files that point to
tracks that are not there, and damaged zips. Add `--deep` to read every image to the
end. It is slow, but it finds copies damaged by a bad card or cable. With `--names`,
it checks only the chosen files, wherever they are under the folder, and the tracks
they point to.

When a list file points to the wrong name, do not edit the original: write a fixed
copy next to the progress file and copy that one to the console.

On the console, ES-DE lists a disc folder as a second entry next to its `.m3u`. Use
ES-DE's folder-as-file layout instead: a folder named `Game.m3u` that holds the discs
and a `Game.m3u` file listing them by name.

Naomi GD-ROM games need their disc folder (for example `ikaruga/gdl-0010.chd`) next to
the zip. Copy both.

## Report

Give a short table per system: how many will start, how many can be repaired, what
the owner has to decide. Name what was not checked. If there is a progress file
(`look progress`), add the result to `Evidence`.

Next: copy the files to the console, then use the `test` skill.
