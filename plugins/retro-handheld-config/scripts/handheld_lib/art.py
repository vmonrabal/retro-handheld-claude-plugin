"""Artwork for ES-DE: what the console has, what the computer has, what libretro has.

Only adds files to the console. Never replaces or deletes media.
"""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Set

DATA = Path(__file__).resolve().parent.parent.parent / "data"
SYSTEMS: Dict[str, dict] = json.loads((DATA / "art-systems.json").read_text(encoding="utf-8"))

# ES-DE media folder -> libretro-thumbnails folder.
MEDIA = {"covers": "Named_Boxarts", "screenshots": "Named_Snaps", "titlescreens": "Named_Titles"}
IMAGES = (".png", ".jpg", ".jpeg")
NOT_GAMES = {
    ".txt", ".xml", ".json", ".nfo", ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".sav", ".srm",
    ".state", ".sbi", ".ccd", ".sub", ".db", ".dat", ".ini", ".cfg", ".bak", ".keys", ".mkv",
}
TRACKS = (".bin", ".raw", ".img")


def media_name(entry: str, is_dir: bool) -> Optional[str]:
    """The name ES-DE gives the game's images, or None if the entry is not a game.

    A folder whose name has an extension is one game for ES-DE ("folder as file"),
    and its images use the whole name: Game.m3u/ -> Game.m3u.png.
    """
    path = PurePosixPath(entry)
    if entry.startswith("."):
        return None
    if is_dir:
        return entry if path.suffix and not path.suffix[1:].isdigit() else None
    if path.suffix.lower() in NOT_GAMES or not path.suffix:
        return None
    return path.stem


def _lines(text: str) -> List[str]:
    return [line for line in text.replace("\r", "").split("\n") if line]


def console_games(adb, roms: str, systems: Optional[List[str]] = None) -> Dict[str, List[str]]:
    """Games on the console by system, as ES-DE media names."""
    roms = roms.rstrip("/")
    found: Dict[str, Dict[str, bool]] = {}
    for kind in ("f", "d"):
        for line in _lines(adb.shell("find", roms, "-mindepth", "2", "-maxdepth", "2", "-type", kind, timeout=120)):
            rest = line[len(roms) + 1:] if line.startswith(roms + "/") else None
            if not rest or "/" not in rest:
                continue
            system, entry = rest.split("/", 1)
            if "/" in entry:
                continue
            if systems is None or system in systems:
                found.setdefault(system, {})[entry] = kind == "d"
    games: Dict[str, List[str]] = {}
    for system, entries in sorted(found.items()):
        sheets = {PurePosixPath(e).stem for e, d in entries.items() if not d and e.lower().endswith((".cue", ".gdi"))}
        names = set()
        for entry, is_dir in entries.items():
            path = PurePosixPath(entry)
            if not is_dir and path.suffix.lower() in TRACKS and any(path.stem.startswith(s) for s in sheets):
                continue
            name = media_name(entry, is_dir)
            if name:
                names.add(name)
        if names:
            games[system] = sorted(names)
    return games


def console_media(adb, esde: str, system: str, media: str) -> Set[str]:
    """Images ES-DE already has for one system, by name without extension."""
    folder = f"{esde.rstrip('/')}/downloaded_media/{system}/{media}"
    names = set()
    for line in _lines(adb.shell("find", folder, "-maxdepth", "1", "-type", "f", timeout=60)):
        path = PurePosixPath(line)
        if line.startswith(folder + "/") and path.suffix.lower() in IMAGES:
            names.add(path.name[: -len(path.suffix)])
    return names
