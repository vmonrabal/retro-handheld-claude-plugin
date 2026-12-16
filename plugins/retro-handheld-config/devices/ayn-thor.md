# AYN Thor

Learned while setting up one AYN Thor Base (8 GB of RAM). Performance notes come
from short tests, so treat them as hints and not as verdicts.

## Screens

- Two screens. The top one is logical display 0 and the bottom one is display 4.
- The id used for screenshots is different on every unit. The tool reads it.
- DS, 3DS and Wii U can use both screens. Check both captures before judging.

## Controls

- The built-in controls show up as an Xbox controller.
- Dolphin (GameCube) and Cemu arrived with no buttons mapped. A game that starts
  but ignores the controls is usually this, and not a broken game.
  - Cemu: set Controller 1 to Wii U GamePad, then use Setup all inputs.
  - Dolphin: choose the built-in controller and map it for each console. GameCube
    and Wii are separate.
- Android Settings ignored `do key back`, while other apps obeyed it. Press the arrow at
  the top of the page, or use `do key home`.
- In Cemu, the GamePad view goes to the bottom screen from the in-game menu (Back):
  Show PAD, then External PAD screen. It remembers the choice.

## Memory

- On the 8 GB model, Metroid Dread and Kirby and the Forgotten Land (Switch) ran
  out of memory and closed.
- Breath of the Wild (Wii U) ran at 12 to 14 frames per second in one short test
  with no tuning. Super Mario 3D World (Wii U) ran at 30.

## Access to folders

- Flycast needs access to each system folder on its own (`dreamcast`, `naomi`,
  `naomi2`, `atomiswave`) to open games from ES-DE. Access to the parent folder
  is not enough.

## Other

- Switch games in Eden rendered correctly with a Turnip GPU driver.
- Copies over USB dropped several times. Check the size of what was copied, and
  if the console disappears, unplug the cable and restart the console.
