"""Artwork for ES-DE: what the console has, what the computer has, what libretro has.

Only adds files to the console. Never replaces or deletes media.
"""
from __future__ import annotations

import json
import os
import shutil
import re
import urllib.parse
import urllib.request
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


RAW = "https://raw.githubusercontent.com/libretro-thumbnails"
TREES = "https://api.github.com/repos/libretro-thumbnails"
_WORSE = re.compile(r"\((beta|demo|kiosk|proto|prototype|sample|pirate|unl|aftermarket)[^)]*\)", re.I)


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "retro-handheld-config"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def repo(system: str) -> str:
    return SYSTEMS[system]["libretro"].replace(" ", "_")


def image_url(system: str, media: str, name: str) -> str:
    return f"{RAW}/{repo(system)}/master/{MEDIA[media]}/{urllib.parse.quote(name + '.png')}"


def libretro_names(system: str, media: str, cache: Path, fetch=get) -> Optional[List[str]]:
    """Image names (without .png) libretro has for one system. One request per system, then cached.

    None when the list could not be read (no network, GitHub's limit of requests).
    """
    if system not in SYSTEMS:
        return []
    saved = cache / f"{repo(system)}.json"
    if saved.exists():
        paths = json.loads(saved.read_text(encoding="utf-8"))
    else:
        try:
            listing = json.loads(fetch(f"{TREES}/{repo(system)}/git/trees/master?recursive=1"))
        except (OSError, ValueError):
            return None
        if listing.get("truncated"):
            return None
        paths = [item["path"] for item in listing.get("tree", []) if item.get("path", "").endswith(".png")]
        cache.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(paths), encoding="utf-8")
    prefix = MEDIA[media] + "/"
    return sorted(p[len(prefix):-4] for p in paths if p.startswith(prefix) and "/" not in p[len(prefix):])


def _tags(name: str) -> Set[str]:
    return {t.strip().lower() for group in re.findall(r"\(([^)]*)\)", name) for t in group.split(",") if t.strip()}


def pick_libretro(name: str, candidates: List[str]) -> Optional[Tuple[str, str]]:
    """The best libretro image for a game: (name, 'exact' or 'probable')."""
    for wanted in (name, safe(name)):
        if wanted in candidates:
            return wanted, "exact"
    key = loose(name)
    same = [c for c in candidates if loose(c) == key] if key else []
    if not same:
        return None
    mine = _tags(name)
    same.sort(key=lambda c: (bool(_WORSE.search(c)), -len(_tags(c) & mine), len(c), c))
    return same[0], "probable"


def arcade_names(game: str, dat_games) -> List[str]:
    """libretro names for an arcade set: its DAT description, then its parent's."""
    names, seen = [], set()
    while game in dat_games and game not in seen:
        seen.add(game)
        info = dat_games[game]
        if info.description:
            names.append(safe(info.description))
        game = info.parent
    return names


def make_plan(adb, roms: str, esde: str, sources: List[Path], media: List[str], cache: Path,
              dat_games=None, systems: Optional[List[str]] = None, fetch=None) -> dict:
    """What each game still needs, and where each image will come from.

    Items have system, name, media, state ('local', 'libretro' or 'missing'), how
    ('exact' or 'probable'), and source (a file) or urls (to try in order).
    """
    fetch = fetch or get
    indexes = {m: index_sources(sources, m) for m in media}
    already: Dict[str, Dict[str, int]] = {}
    items, warnings = [], []
    for system, names in console_games(adb, roms, systems).items():
        info = SYSTEMS.get(system, {})
        for kind in media:
            there = console_media(adb, esde, system, kind)
            candidates = None
            for name in names:
                if dat_games and name in dat_games and dat_games[name].is_bios:
                    continue
                if name in there:
                    already.setdefault(system, {})[kind] = already.get(system, {}).get(kind, 0) + 1
                    continue
                item = {"system": system, "name": name, "media": kind, "state": "missing", "how": ""}
                parent = dat_games[name].parent if dat_games and name in dat_games else None
                local = find_local(system, name, indexes[kind], parent)
                if local:
                    item.update(state="local", how=local[1], source=str(local[0]))
                elif info.get("arcade"):
                    found = arcade_names(name, dat_games or {})
                    if found:
                        item.update(state="libretro", how="probable", libretro=found[0],
                                    urls=[image_url(system, kind, n) for n in found])
                elif info:
                    if candidates is None:
                        candidates = libretro_names(system, kind, cache, fetch)
                        if candidates is None:
                            candidates = []
                            warnings.append(f"Could not read libretro's list for {system} ({kind}): those games "
                                            "show as not found. Try again later.")
                    pick = pick_libretro(name, candidates)
                    if pick:
                        item.update(state="libretro", how=pick[1], libretro=pick[0],
                                    urls=[image_url(system, kind, pick[0])])
                items.append(item)
    return {"esde": esde, "already": already, "items": items, "warnings": warnings}


def summary(plan: dict) -> List[str]:
    """Lines for people: counts by system, then what to look at."""
    counts: Dict[str, Dict[str, int]] = {}
    for system, kinds in plan["already"].items():
        counts.setdefault(system, {})["already"] = sum(kinds.values())
    for item in plan["items"]:
        row = counts.setdefault(item["system"], {})
        row[item["state"]] = row.get(item["state"], 0) + 1
    lines = [
        f"{s}: {c.get('already', 0)} already there, {c.get('local', 0)} from this computer, "
        f"{c.get('libretro', 0)} from libretro, {c.get('missing', 0)} not found"
        for s, c in sorted(counts.items())
    ]
    if plan.get("warnings"):
        lines += [""] + plan["warnings"]
    probable = [i for i in plan["items"] if i["how"] == "probable"]
    if probable:
        lines += ["", "Matched by title only, check these:"]
        for i in probable:
            source = i.get("libretro") or Path(i.get("source", "")).name
            lines.append(f"  {i['system']} ({i['media']}): {i['name']} <- {source}")
    missing = [i for i in plan["items"] if i["state"] == "missing"]
    if missing:
        lines += ["", "Not found:"]
        lines += [f"  {i['system']} ({i['media']}): {i['name']}" for i in missing]
    return lines


SIGNATURES = (b"\x89PNG", b"\xff\xd8\xff")


def is_image(data: bytes) -> bool:
    return data.startswith(SIGNATURES)


def _download(url: str, fetch) -> bytes:
    """An image from libretro. A short text answer is a git symlink: follow it once."""
    data = fetch(url)
    if not is_image(data) and len(data) < 512:
        target = data.decode("utf-8", "replace").strip()
        if target.lower().endswith(".png") and "\n" not in target:
            data = fetch(url.rsplit("/", 1)[0] + "/" + urllib.parse.quote(target.rsplit("/", 1)[-1]))
    if not is_image(data):
        raise ValueError("the answer is not an image")
    return data


def fetch_images(plan: dict, cache: Path, fetch=None) -> List[str]:
    """Download the libretro images of a plan into the cache. Returns the problems."""
    fetch = fetch or get
    problems = []
    for item in plan["items"]:
        if item["state"] != "libretro":
            continue
        errors = []
        for url in item.get("urls", []):
            name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
            folder = cache / "images" / item["system"] / item["media"]
            path = folder / name
            if not (path.exists() and is_image(path.read_bytes()[:4])):
                try:
                    data = _download(url, fetch)
                except (OSError, ValueError) as error:
                    errors.append(f"{name}: {error}")
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                partial = path.with_name(path.name + ".part")
                partial.write_bytes(data)
                os.replace(partial, path)
            item.update(state="local", source=str(path))
            break
        else:
            problems.append(f"{item['system']} ({item['media']}): {item['name']}: " + "; ".join(errors or ["no address"]))
    return problems


ES_DE = "org.es_de.frontend"


def push_images(adb, plan: dict, esde: str, staging: Path) -> Tuple[int, List[str]]:
    """Copy the plan's images to ES-DE. Never replaces an image that is already there."""
    adb.shell("am", "force-stop", ES_DE)
    root = f"{esde.rstrip('/')}/downloaded_media"
    groups: Dict[Tuple[str, str], List[dict]] = {}
    for item in plan["items"]:
        if item["state"] == "local":
            groups.setdefault((item["system"], item["media"]), []).append(item)
    problems, sent = [], {}
    for (system, media), items in sorted(groups.items()):
        there = console_media(adb, esde, system, media)
        for item in items:
            source = Path(item["source"])
            if item["name"] in there:
                continue
            if not source.is_file():
                problems.append(f"{system} ({media}): {item['name']}: {source} is gone")
                continue
            folder = staging / system / media
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, folder / (item["name"] + source.suffix.lower()))
            sent.setdefault((system, media), []).append(item["name"])
    if not sent:
        return 0, problems
    adb.push(staging, root)
    count = 0
    for (system, media), names in sorted(sent.items()):
        there = console_media(adb, esde, system, media)
        for name in names:
            if name in there:
                count += 1
            else:
                problems.append(f"{system} ({media}): {name}: not on the console after copying")
    return count, problems
