# check-roms: design

Status: approved by the owner on 2026-12-17, while setting up an AYANEO Pocket Air Mini
from scratch. Extends the `check-roms` row of the main design.

## Intent

Before games are copied to a console, find out which ones will start with the chosen
emulator, say why the others will not, and rebuild the ones that can be fixed from
other files the owner already has. On the AYN Thor this was done by hand for hundreds
of arcade sets; the skill turns that work into something repeatable.

## What it checks

- **Arcade sets** (FinalBurn Neo, CPS, Neo Geo, MAME 2003-Plus): each zip is compared
  with the emulator's official DAT by CRC and size. A set is *complete*, *needs its
  parent*, *needs its BIOS*, *missing N files*, *damaged* (zip cannot be read) or
  *unknown* (not in the DAT). A set that misses files is *repairable* when every
  missing file is in another zip of the owner's sources. A set asked for by name that
  is not in the folder is *not in folder* when the sources can build it, otherwise
  *not found*.
- **Discs**: `.cue`, `.gdi` and `.m3u` point to files that exist; with `--deep`, every
  `.chd`, `.iso`, `.bin`, `.cso` and `.pbp` is read to the end; `.chd` files start with
  the CHD signature.
- **Any folder**: damaged zips.

## How it works

- Reading is the default. Reports go to the terminal, or JSON with `--json`.
- Repairs only run when the owner says yes. They never touch the original files: the
  rebuilt zips are written to a new folder on the computer, named with the DAT's file
  names, as non-merged sets (parent files included, BIOS files left out). The tool
  refuses to write into a source folder or over an existing file.
- DATs come from the official repositories (libretro/FBNeo and
  libretro/mame2003-plus-libretro). They hold names and checksums, not games. A
  downloaded DAT is kept only if it reads as a DAT; on 2026-12-17 the MAME 2003-Plus
  file upstream was cut short, and the tool refuses it.
- The skill never searches for, links to or downloads games or BIOS.

## Approaches considered

1. **Script per case, like on the Thor.** Fast once, but every console starts again. Rejected.
2. **A `check` command group in `handheld.py` plus a skill** (chosen). Same tool and
   permission model as the other skills; the reading commands can be pre-approved.
3. **Rely on ClrMamePro or RomVault.** Powerful, but Windows-only GUIs that an agent
   cannot drive, and a lot to install for a beginner. Mentioned in the skill as an
   alternative for big collections.

## Left for later

- FinalBurn Neo does not need small PAL/PLD files, but the DAT does not mark them as
  optional. They count as missing; the skill tells the agent to launch such a set
  before calling it broken (seen with `pgm.zip` on the AYANEO).
- Cartridge checks against No-Intro DATs (large files, little gain).
- Checking file extensions against ES-DE's system list.
- CHD contents (only the header and that the file reads to the end).
