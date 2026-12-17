# Known failures

Most of these come from setting up an AYN Thor. Check the cause before
applying the fix.

## Opens, but no picture

| What you see | Likely cause | How to check | What to do |
|---|---|---|---|
| Black screen for a while, then the game | Slow first load | MAME took about 30 seconds and Naomi about a minute | Wait, then `look screen` |
| RetroArch shows its menu or closes at once | Core not downloaded | In RetroArch, open Load Core and look for it | The owner downloads it from the Core Downloader |
| RetroArch stays black | BIOS missing, or the System/BIOS folder points elsewhere | Settings, Directory, System/BIOS | Put the owner's BIOS there, or correct the path |
| Only one of the two screens shows the game | The emulator is using one screen | Capture both | Change the layout in the emulator |

## Does not open the game

| What you see | Likely cause | How to check | What to do |
|---|---|---|---|
| "Storage access failed" in Flycast | It only has access to the parent folder | Other Flycast systems may work | Add each system folder in Flycast, one by one |
| The emulator opens on its game list | No access to that folder, or the launch command was ignored | Open the game from inside the emulator | Give the emulator access to the system folder, such as `Roms/ps2` |
| A 3DS game does not open in Azahar | It is encrypted. The extension does not tell | Try another game known to be decrypted | The owner dumps it again, decrypted |
| An arcade game reports missing files | The set is for another emulator version, or needs its parent or BIOS `.zip` | Read the list of missing files | Check the set against the emulator's list with the `check-roms` skill. Not every game runs on both FinalBurn Neo and MAME |
| A Switch game opens from ES-DE but not from this tool | ES-DE gives Eden temporary access to the file. This tool cannot, so Eden needs its own access to the folder | Open it from ES-DE | Add the folder inside Eden, or test Switch from ES-DE. It is not a broken game |
| Eden reports a key error | The keys are older than the firmware | Compare versions | The owner dumps keys of the same version or later |
| One game fails and the rest of the system works | Damaged file | Compare its size or checksum with the owner's original | Copy it again and check the size |

## Closes by itself

| What you see | Likely cause | How to check | What to do |
|---|---|---|---|
| Every Switch game closes at the start | Stock GPU driver | `do launch` shows a crash in the graphics library | Install a Turnip driver for that GPU inside Eden. It can be undone there |
| Only heavy games close, after loading | Out of memory | The app disappears with no crash line | Close other apps. If it repeats, the console may not have enough memory |

## Controls

| What you see | Likely cause | How to check | What to do |
|---|---|---|---|
| GameCube or Wii ignores the buttons | Dolphin has none assigned | Dolphin, controller settings | Assign them. GameCube and Wii are separate |
| Wii U ignores the buttons | Cemu has no controller set | Cemu, input settings | Controller 1 as Wii U GamePad, then Setup all inputs |

## Frontend

| What you see | Likely cause | How to check | What to do |
|---|---|---|---|
| A multi-disc game in ES-DE shows no cover | The game is a folder (`Game.m3u`) and ES-DE looks for `Game.m3u.png`, not `Game.png` | Look at the name of the image in `downloaded_media/<system>/covers` | Rename the image, or use the `scrape` skill, which names it right |

## The console

| What you see | Likely cause | What to do |
|---|---|---|
| It disappears during a copy | USB connection dropped | Unplug and plug in again. Compare file sizes before continuing |
| It does not come back | The USB service is stuck | Restart the console |
