"""Check game files on the computer before they go to a console.

Arcade sets are compared with the emulator's DAT by CRC and size. Disc images are
checked for the files they point to. Nothing here changes the owner's files: repairs
are written to a new folder.
"""
from __future__ import annotations

import os
import shlex
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .adb import HandheldError

# Official DATs. Names and checksums only, no games.
DATS = {
    "fbneo": "https://raw.githubusercontent.com/libretro/FBNeo/master/dats/"
             "FinalBurn%20Neo%20(ClrMame%20Pro%20XML%2C%20Arcade%20only).dat",
    "mame2003-plus": "https://raw.githubusercontent.com/libretro/mame2003-plus-libretro/master/metadata/"
                     "mame2003-plus.xml",
}

Key = Tuple[str, int]  # (crc, size)
DISCS = {".chd", ".cue", ".iso", ".bin", ".img", ".pbp", ".cso", ".gdi", ".cdi", ".ccd", ".mds", ".toc", ".rvz"}
READ_TO_END = {".chd", ".iso", ".bin", ".cso", ".pbp", ".img", ".gdi", ".cdi", ".rvz"}


@dataclass(frozen=True)
class Rom:
    name: str
    size: int
    crc: str

    @property
    def key(self) -> Key:
        return (self.crc, self.size)


@dataclass
class Game:
    name: str
    roms: List[Rom]
    parent: Optional[str] = None
    romof: Optional[str] = None
    is_bios: bool = False
    bios: Optional[str] = None
    description: str = ""


@dataclass
class Result:
    name: str
    status: str
    needs: Optional[str] = None
    missing: List[str] = field(default_factory=list)
    repairable: bool = False


def load_dat(path) -> Dict[str, Game]:
    """Read a Logiqx or MAME XML DAT."""
    try:
        root = ET.parse(str(path)).getroot()
    except (ET.ParseError, OSError) as error:
        raise HandheldError(f"{path} is not a DAT file this tool can read ({error}).")
    games = {}
    for node in root:
        if node.tag not in ("game", "machine") or not node.get("name"):
            continue
        rom_list = [
            Rom(r.get("name"), int(r.get("size", "0")), r.get("crc").lower().zfill(8))
            for r in node.findall("rom")
            if r.get("crc") and r.get("status") != "nodump"
        ]
        games[node.get("name")] = Game(
            node.get("name"), rom_list, node.get("cloneof"), node.get("romof"),
            node.get("isbios") == "yes" or node.get("runnable") == "no",
            description=(node.findtext("description") or "").strip(),
        )
    if not games:
        raise HandheldError(f"{path} has no games. Is it a DAT file?")
    for game in games.values():
        game.bios = _bios_of(game, games)
    return games


def _bios_of(game: Game, games: Dict[str, Game]) -> Optional[str]:
    seen, name = set(), game.romof
    while name and name not in seen and name in games:
        if games[name].is_bios:
            return name
        seen.add(name)
        name = games[name].romof
    return None


def _zips(folder: Path, recursive: bool) -> Iterable[Path]:
    pattern = "**/*.zip" if recursive else "*.zip"
    return sorted(p for p in Path(folder).glob(pattern) if p.is_file())


def _members(path: Path) -> Optional[Dict[Key, str]]:
    """The files in a zip by checksum, or None when the zip cannot be read."""
    try:
        with zipfile.ZipFile(path) as z:
            return {("%08x" % i.CRC, i.file_size): i.filename for i in z.infolist() if not i.is_dir()}
    except (zipfile.BadZipFile, OSError, ValueError):
        return None


class Index:
    """Every file found in the zips of some folders, by checksum."""

    def __init__(self, folders: Iterable[Path]):
        self.where: Dict[Key, Tuple[Path, str]] = {}
        for folder in folders:
            for path in _zips(folder, recursive=True):
                for key, member in (_members(path) or {}).items():
                    self.where.setdefault(key, (path, member))

    def has(self, keys: Iterable[Key]) -> bool:
        return all(k in self.where for k in keys)


def _chain(game: Game, games: Dict[str, Game]) -> List[str]:
    """The game, its parents and its BIOS: the zips an emulator looks in."""
    names, name = [], game.name
    while name and name in games and name not in names:
        names.append(name)
        name = games[name].parent or games[name].romof
    if game.bios and game.bios not in names:
        names.append(game.bios)
    return names


def _bios_keys(game: Game, games: Dict[str, Game]) -> Set[Key]:
    return {r.key for r in games[game.bios].roms} if game.bios in games else set()


def _parse_names(names) -> Optional[Set[str]]:
    if names is None:
        return None
    return {n[:-4] if n.lower().endswith(".zip") else n for n in names}


def audit_folder(folder, games: Dict[str, Game], sources: Iterable[Path], names=None) -> List[Result]:
    folder, wanted = Path(folder), _parse_names(names)
    found = {p.stem: _members(p) for p in _zips(folder, recursive=False)}
    index: Optional[Index] = None

    def everything() -> Index:
        nonlocal index
        if index is None:
            index = Index([folder, *sources])
        return index

    results = []
    for name in sorted(wanted if wanted is not None else found):
        if name in found and found[name] is None:
            results.append(Result(name, "damaged"))
            continue
        game = games.get(name)
        if game is None:
            results.append(Result(name, "unknown" if name in found else "not found"))
            continue
        bios_keys = _bios_keys(game, games)
        own_keys = {r.key for r in game.roms} - bios_keys
        if name not in found:
            ok = everything().has(own_keys)
            results.append(Result(name, "not in folder" if ok else "not found", repairable=ok))
            continue
        have: Set[Key] = set()
        for link in _chain(game, games):
            have |= set((found.get(link) or {}).keys())
        missing = [r for r in game.roms if r.key not in have]
        if not missing:
            results.append(Result(name, "complete"))
            continue
        missing_keys = {r.key for r in missing}
        result = Result(name, f"missing {len(missing)}", missing=[r.name for r in missing])
        if game.parent and game.parent not in found and missing_keys <= {r.key for r in games.get(game.parent, Game('', [])).roms}:
            result.status, result.needs, result.missing = "needs parent", game.parent, []
        elif game.bios and game.bios not in found and missing_keys <= bios_keys:
            result.status, result.needs, result.missing = "needs bios", game.bios, []
        to_fix = missing_keys - bios_keys
        result.repairable = bool(to_fix) and everything().has(to_fix)
        results.append(result)
    return results


def _inside(path: Path, folder: Path) -> bool:
    path, folder = path.resolve(), folder.resolve()
    return path == folder or folder in path.parents


def repair(folder, games: Dict[str, Game], sources: Iterable[Path], out, names=None) -> List[Path]:
    """Write complete non-merged sets to a new folder. Returns the zips written."""
    folder, out, sources = Path(folder), Path(out), [Path(s) for s in sources]
    for place in (folder, *sources):
        if _inside(out, place):
            raise HandheldError(f"{out} is inside {place}. Choose a new folder, so the originals stay as they are.")
    wanted = _parse_names(names)
    if wanted is None:
        wanted = {r.name for r in audit_folder(folder, games, sources) if r.status not in ("complete", "unknown", "damaged")}
    index = Index([folder, *sources])
    written = []
    for name in sorted(wanted):
        game = games.get(name)
        target = out / f"{name}.zip"
        if game is None or game.is_bios or target.exists():
            continue
        bios_keys = _bios_keys(game, games)
        roms = [r for r in game.roms if r.key not in bios_keys]
        if not roms or not index.has(r.key for r in roms):
            continue
        out.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".zip.part")
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as new:
            done = set()
            for rom in roms:
                if rom.name in done:
                    continue
                path, member = index.where[rom.key]
                with zipfile.ZipFile(path) as old:
                    new.writestr(rom.name, old.read(member))
                done.add(rom.name)
        with zipfile.ZipFile(partial) as check:
            broken = check.testzip() is not None
        if broken:
            partial.unlink()
            raise HandheldError(f"The rebuilt {target.name} did not read back correctly.")
        os.replace(partial, target)
        written.append(target)
    return written


def _cue_files(text: str) -> List[str]:
    return [m[0] or m[1] for m in re.findall(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))', text, re.M | re.I)]


def _gdi_files(text: str) -> List[str]:
    files = []
    for line in text.splitlines()[1:]:
        try:
            parts = shlex.split(line)
        except ValueError:
            parts = line.split()
        if len(parts) >= 5:
            files.append(parts[4])
    return files


def _m3u_files(text: str) -> List[str]:
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


LISTS = {".cue": _cue_files, ".gdi": _gdi_files, ".m3u": _m3u_files}


def _reads_to_end(path: Path) -> Optional[str]:
    try:
        with open(path, "rb") as f:
            if path.suffix.lower() == ".chd" and f.read(8) != b"MComprHD":
                return "is not a CHD file (wrong signature)"
            while f.read(1 << 22):
                pass
    except OSError as error:
        return f"cannot be read to the end ({error.strerror or error})"
    return None


def check_discs(folder, deep: bool = False, names=None) -> List[Tuple[str, str]]:
    """Problems with disc images and zips under a folder, as (file, problem).

    With names, only files with those names, wherever they are under the folder, and
    with deep also the tracks and discs they point to.
    """
    folder, problems = Path(folder), []
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    if names is not None:
        wanted = set(names)
        picked = [p for p in files if p.name in wanted]
        for missing in sorted(wanted - {p.name for p in picked}):
            problems.append((missing, "not found under " + str(folder)))
        files = picked
    for path in files:
        name, ext = path.relative_to(folder).as_posix(), path.suffix.lower()
        if ext in LISTS:
            text = path.read_text(encoding="utf-8", errors="replace")
            listed = LISTS[ext](text)
            lost = [f for f in listed if not (path.parent / f).is_file()]
            if lost:
                problems.append((name, "points to files that are not there: " + ", ".join(lost)))
            if ext == ".m3u":
                extra = [f for f in listed if Path(f).suffix.lower() not in DISCS]
                if extra:
                    problems.append((name, "lists files that are not a disc: " + ", ".join(extra)
                                     + ". List only the discs; files such as .sbi work next to their disc"))
            if deep and names is not None:
                for f in listed:
                    track = path.parent / f
                    if track.is_file() and track.suffix.lower() in READ_TO_END:
                        problem = _reads_to_end(track)
                        if problem:
                            problems.append((track.relative_to(folder).as_posix(), problem))
        elif ext == ".zip":
            if _members(path) is None:
                problems.append((name, "is a damaged zip"))
            elif deep:
                try:
                    with zipfile.ZipFile(path) as z:
                        if z.testzip() is not None:
                            problems.append((name, "has a damaged file inside"))
                except (zipfile.BadZipFile, OSError):
                    problems.append((name, "is a damaged zip"))
        elif deep and ext in READ_TO_END:
            problem = _reads_to_end(path)
            if problem:
                problems.append((name, problem))
    return problems
