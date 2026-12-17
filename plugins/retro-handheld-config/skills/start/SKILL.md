---
name: start
description: Plan and begin setting up an Android retro handheld such as an AYN Thor, or resume a setup already in progress. Use when someone has a new handheld, asks where to begin, or wants to continue.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Read(/${CLAUDE_PLUGIN_ROOT}/reference/**), Read(/${CLAUDE_PLUGIN_ROOT}/devices/**)
---

# Start or resume a setup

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

## 1. Resume first

Run `look progress`. If there is a setup in progress, summarise in a few lines
what is done and what is pending, and continue from there. Check on the console
anything the file calls done before building on it. It may have changed.

## 2. Know the console

Run `look info`. If no console is ready, use the `connect` skill. If the tool
names a notes file, read it. If it says the console has not been tested, tell the
owner, and confirm each step on its screen.

## 3. Ask, one question at a time

Skip what you can see for yourself. In this order:

1. What do you most want to play?
2. Where are your games now: on the console, on a card, or on this computer?
3. Do you have your own BIOS files? Only ask if a chosen system needs them.
4. Do you want a frontend that shows all your games together?

Do not suggest every system by default. Fewer systems that are checked are better
than many that are not. If the console has little memory for a system, say so now.

## 4. Write the plan

Run `do progress-init`, then fill in the file it creates. Keep this order, so that
a failure points to its cause:

1. Games in folders with the right names.
2. Emulators installed and opened once.
3. BIOS in place.
4. One game per system, opened **from the emulator**.
5. Frontend.
6. Artwork.
7. One game per system, opened the way the frontend does it, with the `test` skill.

Show the plan to the owner and wait for a yes before changing anything.

## 5. Do the work

This version has skills for connecting, planning, checking game files (`check-roms`,
before step 1, for arcade games and disc images), artwork for ES-DE (`scrape`) and
testing. For the other steps,
say that there is no dedicated skill yet and offer to do them by hand, under the
same safety rules. Folder names and emulators for each system are in
`${CLAUDE_PLUGIN_ROOT}/data/systems.json`, and known problems in
[failures](${CLAUDE_PLUGIN_ROOT}/reference/failures.md).

After each step, update `Done`, `Evidence`, `Pending` and `Backups`. Do not write
serial numbers, card ids, accounts or passwords in the file.
