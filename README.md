# retro-handheld-config

A [Claude Code](https://code.claude.com/docs) plugin to set up Android retro handhelds.
Claude connects to the console over USB, plans the setup with you, opens your games and
looks at the screen to check whether they run.

It comes out of setting up a real AYN Thor, and carries the problems that came up and how
they were solved.

> Early version. It connects, plans, checks arcade and disc files, and tests. Skills to install and configure everything
> else are on the way.

## Skills

| Skill | What it does | Try asking |
|---|---|---|
| `/retro-handheld-config:connect` | Connects the console and finds out why it is not detected | "My console does not show up" |
| `/retro-handheld-config:start` | Plans the setup, or continues one | "I have a new AYN Thor, where do I begin?" |
| `/retro-handheld-config:check-roms` | Checks arcade sets and disc images on your computer, and rebuilds broken arcade sets from your other files | "Will my Neo Geo games run with FinalBurn Neo?" |
| `/retro-handheld-config:scrape` | Puts covers (and screenshots or title screens) on the console for ES-DE, from the images already on your computer first and libretro for the rest | "My games have no covers" |
| `/retro-handheld-config:test` | Opens games, looks at the screen, explains failures | "My PS2 games show a black screen" |

You do not need to remember the names. Describe the problem, in any language.

## What it will not do

- Find, link to or download games, BIOS, firmware or keys. You bring your own.
- Delete, move or replace your files without asking.
- Reset the console, get root access or flash firmware.
- Call a game working without having seen it on the screen.

## Requirements

- [Claude Code](https://code.claude.com/docs)
- Python 3.9 or later
- [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (`adb`).
  If it is not in your `PATH`, set `HANDHELD_ADB` to its full path.
- A USB data cable

## Install

Inside Claude Code:

```
/plugin marketplace add vmonrabal/retro-handheld-claude-plugin
/plugin install retro-handheld-config@retro-handheld-config
```

## Consoles

| Console | Status |
|---|---|
| AYN Thor Base | Tested on a real unit with Android 13: connection, both screens, and one game each for SNES, PS2, Dreamcast and DS |
| Other Android handhelds | Not tested. The plugin says so and uses generic Android steps |
| Linux handhelds | Not supported yet |

The Thor was already set up when the plugin was written, so the first run of each emulator
has not been replayed with it.

The tool is written to run on Windows, macOS and Linux. So far it has only driven a real console
from Linux (WSL).

## Privacy

The plugin uploads nothing by itself. Progress, backups and captures go to a `retro-handheld`
folder where you open Claude Code, with a `.gitignore` that keeps it out of your repositories.
Before that folder exists, captures go to the temporary folder of your system.
Captures that Claude looks at are sent to Anthropic, like anything else you show to Claude.

## Roadmap

`check-bios`, `install-apps`, `config-emulators` and
`config-frontend`. After that, more consoles and Linux handhelds.

## Contributing

To add a console, copy `plugins/retro-handheld-config/devices/ayn-thor.json` and its notes.
Use `experimental` until the whole flow has been tried on a real unit. Run the tests with:

```
python3 -m unittest discover -s tests
```

## Licence

[MIT](LICENSE). Not affiliated with AYN, Anthropic or the projects it works with.
