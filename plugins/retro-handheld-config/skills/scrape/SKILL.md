---
name: scrape
description: Put covers and other artwork on a retro handheld for ES-DE, using the images already on the computer first and libretro-thumbnails for the rest. Use when the games in the frontend have no covers, or after copying new games.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" art plan *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" art plan *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" art plan *), Read(/${CLAUDE_PLUGIN_ROOT}/reference/**), Read(/${CLAUDE_PLUGIN_ROOT}/devices/**)
---

# Artwork for the games

Reply in the language the person writes in. Read
[the safety rules](${CLAUDE_PLUGIN_ROOT}/reference/safety.md) before doing anything.

## The tool

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" <command>
```

Keep the quotes and run one command per call. If `python3` does not exist, use
`python` or `py`. `art plan` only reads. `art fetch` downloads images and `art push`
copies them to the console and closes ES-DE: ask before each.

This works for ES-DE. For other frontends, say it is not supported yet.
Download only artwork, never games, BIOS or keys.

## 1. Ask what they want

Before anything else, ask which media they want:

- **covers only** (the usual choice, small and fast),
- or also **screenshots** and **title screens**.

Videos do not come from libretro. If they want videos, explain that ES-DE's own
scraper can get them with a free ScreenScraper account (Main menu → Scraper), and
that it is slower and uses more space. Do not run it for them.

## 2. Find the images they already have

Ask where the computer keeps images from other frontends, and look for usual places:
RetroBat (`roms`, where each system has an `images` folder), an older ES-DE
(`downloaded_media`), RetroArch (`thumbnails`). Every folder found is a `--source`.
These save most of the downloading.

## 3. Plan

```
art plan --roms /sdcard/ROMs --source FOLDER [--source FOLDER2] --out retro-handheld/art-plan.json
```

Add `--media covers,screenshots,titlescreens` for more than covers, and `--dat` with
the arcade DAT (see the `check-roms` skill) so clones use their parent's image and
arcade games can be found on libretro. Use `--system` to do one system.

The plan leaves out games that already have the image on the console. Tell the person:

- per system, how many are already there, from the computer, from libretro, not found;
- the "matched by title only" list: a different version of the same game, usually
  fine, but ask them to look at it;
- what was not found. A translated title (a Spanish name, for example) is often
  under its original name: you can search the libretro list yourself and offer it.

## 4. Download and copy (ask first)

1. `art fetch retro-handheld/art-plan.json` downloads only the libretro images, into
   a cache on the computer, and updates the plan. Images already in the cache are not
   downloaded again.
2. `art push retro-handheld/art-plan.json` closes ES-DE, copies the images and
   replaces nothing. Each image is named the way ES-DE looks for it: a game that is a
   folder (`Game.m3u`) gets `Game.m3u.png`.

## 5. Check on the console

Open ES-DE (`look screen` after the person opens it, or open it yourself) and look at
one system, including a multi-disc game if there is one. Say how much space the images
took. If there is a progress file (`look progress`), add the result to `Evidence`.

Next: the `test` skill, if games still need testing.
