"""Artwork for ES-DE: what the console has, what the computer has, what libretro has.

Only adds files to the console. Never replaces or deletes media.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Set, Tuple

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


Index = Dict[str, Dict[str, Path]]
_TAGS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_FOLDER_GAME = re.compile(r"\.(m3u|cue|gdi|chd|iso|zip|7z)$", re.I)


def loose(name: str) -> str:
    """A name with tags, punctuation, '&', '_' and the word 'and' removed, for 'probable' matches."""
    text = _TAGS.sub(" ", _FOLDER_GAME.sub("", name)).lower().replace("&", " ").replace("_", " ")
    words = re.findall(r"[a-z0-9]+", text)
    return "".join(w for w in words if w != "and")


def index_sources(sources: List[Path], media: str) -> Index:
    """Images on the computer, by system folder (lowercase) and image name.

    Three layouts: <sys>/images/<name>-thumb.* (EmulationStation, RetroBat, Batocera; covers
    only), <sys>/<media>/<name>.* (ES-DE) and <Libretro System>/Named_*/<name>.png.
    """
    index: Index = {}
    for source in sources:
        for folder, _, files in os.walk(source):
            here = Path(folder)
            parent = here.name
            for file in files:
                path = here / file
                if path.suffix.lower() not in IMAGES:
                    continue
                name = file[: -len(path.suffix)]
                if parent.lower() == "images" and media == "covers":
                    if not name.endswith("-thumb"):
                        continue
                    name = name[: -len("-thumb")]
                elif parent not in (media, MEDIA[media]):
                    continue
                index.setdefault(here.parent.name.lower(), {}).setdefault(name, path)
    return index


def _folders(system: str) -> List[str]:
    info = SYSTEMS.get(system, {})
    keys = [system] + info.get("folders", []) + ([info["libretro"]] if "libretro" in info else [])
    if info.get("arcade"):
        for other, data in SYSTEMS.items():
            if data.get("arcade"):
                keys += [other] + data.get("folders", []) + [data["libretro"]]
    seen, ordered = set(), []
    for key in keys:
        if key.lower() not in seen:
            seen.add(key.lower())
            ordered.append(key.lower())
    return ordered


def safe(name: str) -> str:
    """The name libretro-thumbnails uses: these characters become '_'."""
    return re.sub(r'[&*/:`<>?\\|"]', "_", name)


def find_local(system: str, name: str, index: Index, parent: Optional[str] = None) -> Optional[Tuple[Path, str]]:
    """An image on the computer for this game: (path, 'exact' or 'probable')."""
    folders = [index[k] for k in _folders(system) if k in index]
    for wanted in [name, safe(name)] + ([parent, safe(parent)] if parent else []):
        for images in folders:
            if wanted in images:
                return images[wanted], "exact"
    keys = {loose(name)} | ({loose(parent)} if parent else set())
    keys.discard("")
    for images in folders:
        by_title = _by_title(images)
        for key in sorted(keys):
            if key in by_title:
                return by_title[key], "probable"
    return None


_TITLES: Dict[int, Tuple[dict, Dict[str, Path]]] = {}


def _by_title(images: Dict[str, Path]) -> Dict[str, Path]:
    """loose(name) -> image, worked out once per folder."""
    known = _TITLES.get(id(images))
    if known is None or known[0] is not images:
        titles: Dict[str, Path] = {}
        for image, path in sorted(images.items()):
            titles.setdefault(loose(image), path)
        known = _TITLES[id(images)] = (images, titles)
    return known[1]
