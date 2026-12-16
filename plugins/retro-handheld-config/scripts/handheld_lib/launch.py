"""Open a game the way ES-DE does, then gather evidence of what happened.

The launch commands in data/launchers.json follow the Android configuration
published by the ES-DE project.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from . import screen
from .adb import HandheldError

DATA = Path(__file__).resolve().parent.parent.parent / "data"
LAUNCHERS = json.loads((DATA / "launchers.json").read_text(encoding="utf-8"))
SYSTEMS = json.loads((DATA / "systems.json").read_text(encoding="utf-8"))
INTERNAL = "/storage/emulated/0"
NOT_GAMES = {
    ".txt", ".xml", ".json", ".nfo", ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".sav", ".srm",
    ".state", ".sbi", ".ccd", ".sub", ".db", ".dat", ".ini", ".cfg", ".bak", ".keys",
}


@dataclass
class Evidence:
    package: str
    running: bool
    in_front: bool
    foreground: str
    crashes: list = field(default_factory=list)
    captures: list = field(default_factory=list)


def _absolute(path: str) -> str:
    path = str(PurePosixPath(path))
    return INTERNAL + path[len("/sdcard"):] if path == "/sdcard" or path.startswith("/sdcard/") else path


def saf_uri(path: str, roms: str, system: str) -> str:
    """The address Android gives a file inside a folder the app was allowed to read."""
    path, folder = _absolute(path), f"{_absolute(roms)}/{system}"
    if ".." in PurePosixPath(path).parts or not path.startswith(folder + "/"):
        raise HandheldError(f"{path} is not inside {folder}.")
    if path.startswith(INTERNAL + "/"):
        root, volume = INTERNAL, "primary"
    else:
        volume = PurePosixPath(path).parts[2] if path.startswith("/storage/") else ""
        root = f"/storage/{volume}"
    if not volume:
        raise HandheldError(f"{path} is not in the internal storage or on a card.")

    def document(p):
        return quote(f"{volume}:{p[len(root) + 1:]}", safe="!'()*~")

    return f"content://com.android.externalstorage.documents/tree/{document(folder)}/document/{document(path)}"


def build_command(emulator, path, roms, system, core, package, inject="") -> list[str]:
    launcher = LAUNCHERS[emulator]
    if emulator == "retroarch" and not core:
        raise HandheldError(f"Say which RetroArch core to use for '{system}', with --core.")
    component = next(c for c in launcher["components"] if c.split("/")[0] == package)
    values = {
        "{path}": _absolute(path), "{uri}": saf_uri(path, roms, system),
        "{package}": package, "{core}": core or "", "{inject}": inject,
    }
    pattern = re.compile("|".join(map(re.escape, values)))
    return ["am", "start", "-n", component] + [pattern.sub(lambda m: values[m[0]], a) for a in launcher["args"]]


def _in_front(adb) -> list[str]:
    """Package in front on each screen."""
    text = adb.shell("dumpsys", "activity", "activities")
    found = re.findall(r"topResumedActivity=ActivityRecord\{\S+ \S+ ([\w.]+)/", text)
    return list(dict.fromkeys(found))


def _installed(adb, launcher) -> str:
    for component in launcher["components"]:
        package = component.split("/")[0]
        if adb.shell("pm", "path", package).strip():
            return package
    raise HandheldError(f"{launcher['name']} is not installed on the console.")


def _title_id(adb, path) -> str:
    title = adb.shell("cat", path).strip()
    if not re.fullmatch(r"[A-Z]{4}\d{5}", title):
        raise HandheldError(f"{path} must contain only the game's Title ID, such as PCSF00007.")
    return title


def launch(adb, system, path, roms, emulator=None, core=None, wait=None, out=Path("."), replace=False) -> Evidence:
    known = SYSTEMS.get(system)
    if not known and not emulator:
        raise HandheldError(f"I do not know which emulator opens '{system}'. Say it with --emulator.")
    if not emulator:
        emulator = known["emulator"]
    if emulator not in LAUNCHERS:
        raise HandheldError(f"Unknown emulator '{emulator}'. Choose one of: {', '.join(LAUNCHERS)}.")
    if not core and known and known["emulator"] == emulator:
        core = known.get("core")
    wait = wait if wait is not None else (known or {}).get("wait", 15)

    saf_uri(path, roms, system)  # refuses anything outside the system folder
    path = _absolute(path)
    if not adb.shell("ls", "-d", path).strip():
        raise HandheldError(f"There is no game at {path}.")
    package = _installed(adb, LAUNCHERS[emulator])
    inject = _title_id(adb, path) if emulator == "vita3k" else ""
    command = build_command(emulator, path, roms, system, core, package, inject)

    names = {c.split("/")[0]: item["name"] for item in LAUNCHERS.values() for c in item["components"]}
    busy = [names[p] for p in _in_front(adb) if p in names]
    if busy and not replace:
        raise HandheldError(
            f"{busy[0]} is open and may have a game in progress. Ask the owner first, then repeat with --replace."
        )

    screen.wake(adb)
    adb.shell("am", "force-stop", package)
    clock = adb.shell("date", "+%m-%d %H:%M:%S.000").strip()
    started = adb.shell(*command)
    error = re.search(r"^Error.*", started, re.M)
    if error:
        raise HandheldError(f"Android did not open {LAUNCHERS[emulator]['name']}. {error[0]}")
    time.sleep(wait)

    front = _in_front(adb)
    crashes = [
        line for line in adb.shell("logcat", "-b", "crash", "-d", "-T", clock).splitlines()
        if line.strip() and not line.startswith("---------")
    ]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    captures = [
        screen.capture(adb, d, Path(out) / f"{stamp}-{system}-{d.role}{d.logical}.png")
        for d in screen.list_displays(adb)
    ]
    return Evidence(
        package=package,
        running=bool(adb.shell("pidof", package).strip()),
        in_front=package in front,
        foreground=", ".join(front),
        crashes=crashes[:20],
        captures=captures,
    )


def list_games(adb, system, roms, match="") -> list[str]:
    folder = f"{_absolute(roms)}/{system}"
    files = [
        PurePosixPath(line) for line in adb.shell("find", folder, "-maxdepth", "3", "-type", "f", timeout=120).splitlines()
        if line.startswith(folder + "/")
    ]
    with_index = {f.parent for f in files if f.suffix.lower() in (".cue", ".gdi")}
    games = [
        str(f) for f in files
        if not f.name.startswith(".") and f.suffix.lower() not in NOT_GAMES
        and not (f.suffix.lower() in (".bin", ".raw") and f.parent in with_index)
        and match.lower() in f.name.lower()
    ]
    if not games:
        raise HandheldError(f"No games found in {folder}{f' matching {match!r}' if match else ''}.")
    return sorted(games)
