---
name: connect
description: Connect an Android retro handheld to this computer over USB and find out why it is not detected. Use when setting up USB debugging or ADB, or when the console shows as missing, unauthorized or offline.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/handheld.py" look *), Read(/${CLAUDE_PLUGIN_ROOT}/reference/**), Read(/${CLAUDE_PLUGIN_ROOT}/devices/**)
---

# Connect a handheld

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

## Steps

1. Run `look devices`. If a console is **ready**, go to step 4.
2. If nothing is found, guide the owner one step at a time:
   1. Use a data cable, plugged straight into the computer. Many cables only charge.
   2. On the console, open Settings, About, and tap **Build number** seven times.
      That turns on Developer options.
   3. In Developer options, turn on **USB debugging**.
   4. Unlock the console, plug it in and accept the prompt.
3. If it is found but not ready:
   - **unauthorized**: the owner has to accept the prompt on the console. If it
     does not show, unplug, unlock the console and plug it in again.
   - **offline**: unplug and plug in again, then restart the console.
   - **more than one device**: ask which one, then add `--serial` to every command.
     Never choose for the owner.
4. Run `look info` and tell the owner, in one or two sentences, which console it
   is and whether it has been tested with this plugin.

## adb is missing

Point to Google's official Android platform-tools page, which the tool prints.
Do not install it without asking. Under WSL, a Windows `adb.exe` works: set
`HANDHELD_ADB` to its full path.

## Limits

- Handhelds that run Linux are not supported yet. Say so and stop. Do not try
  Android steps on them.
- When the whole setup is finished, offer to turn USB debugging off.

Next: the `start` skill plans the setup, and `test` checks games.
