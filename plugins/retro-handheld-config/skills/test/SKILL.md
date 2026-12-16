---
name: test
description: Launch games on a connected Android retro handheld, look at the screen and explain failures. Use when checking that systems work, or when a game shows a black screen, closes, has no controls or runs slowly.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Read(/${CLAUDE_PLUGIN_ROOT}/reference/**), Read(/${CLAUDE_PLUGIN_ROOT}/devices/**)
---

# Test games

Reply in the language the person writes in. Read
[the safety rules](${CLAUDE_PLUGIN_ROOT}/reference/safety.md) before doing anything.

## The tool

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" <command>
```

Keep the quotes and run one command per call: `look` commands written exactly like
this need no permission. If `python3` does not exist, use `python` or `py`.

Commands below are written without that prefix. `look` commands only read. `do`
commands can change the console, and each one needs the owner's permission.

## Before starting

1. Run `look progress` and `look info`. If no console is ready, use `connect`.
2. Agree with the owner which systems to test. One game per system is enough.
3. Say that you are going to use the screen, and wait for a yes. Do not touch the
   console while the owner is playing.

## For each system

1. Find a game: `look games snes --roms /storage/CARD/Roms --match zelda`. The card
   path is in `look info`.
2. Launch it: `do launch snes "/storage/CARD/Roms/snes/Game.sfc" --roms /storage/CARD/Roms`.
   - It uses the usual emulator for that folder. Change it with `--emulator` and
     `--core`.
   - If an emulator is already open, the tool stops. Ask the owner before adding
     `--replace`: an unsaved game would be lost.
3. **Open every capture it prints and look at it.** On consoles with two screens,
   check both.
4. If it is still loading, wait and run `look screen`. Some systems take a minute.
5. Press a button, such as `do key start`, and capture again to see whether the
   game answers. Stop at menus with saved games: one more press could load, replace or
   erase one.
6. Write down the level it reached, using
   [the evidence levels](${CLAUDE_PLUGIN_ROOT}/reference/evidence.md).
7. Close it with `do stop APP`, using the package that the launch printed.

## When it fails

Find the symptom in [failures](${CLAUDE_PLUGIN_ROOT}/reference/failures.md). Change
one thing at a time and launch again. Before changing a settings file, make a copy
and say where it is.

Open the same game from inside the emulator. If it fails there too, the problem is
the game, the BIOS or the emulator. If it works there, the problem is folder access
or the frontend.

## Report

Give a short table with system, game, level and what is left to fix. Name what was
not tested. If there is a progress file, add the results to `Evidence`.
