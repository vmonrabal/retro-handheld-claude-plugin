#!/usr/bin/env python3
"""Look at and control an Android retro handheld over USB, and check game files.

'look' commands only read. 'do' commands can change what is on the console.
'check' commands look at game files on this computer; only 'check repair' and
'check dat' write, and only new files.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from handheld_lib import art, launch, progress, roms, screen
from handheld_lib.adb import Adb, HandheldError, NO_DEVICE, advice, find_adb
from handheld_lib.device import load_profiles, match_profile, read_info

PLUGIN = Path(__file__).resolve().parent.parent


def make_adb(serial=None) -> Adb:
    return Adb(find_adb(), serial=serial)


def look_devices(args):
    devices = make_adb(args.serial).devices()
    if not devices:
        raise HandheldError(NO_DEVICE)
    for device in devices:
        serial = f"  --serial {device.serial}" if len(devices) > 1 else ""
        print(f"{device.model or 'unknown model'}: {'ready' if device.state == 'device' else device.state}{serial}")
        if device.state != "device":
            print(f"  {advice(device.state)}")


def connect(args) -> Adb:
    adb = make_adb(args.serial)
    adb.select()
    return adb


def look_info(args):
    info = read_info(connect(args))
    profile = match_profile(info, load_profiles(PLUGIN / "devices"))
    if args.json:
        print(json.dumps({**info, "profile": profile["id"] if profile else None}, indent=2))
        return
    print(f"Console:  {info['manufacturer']} {info['model']}")
    if profile:
        print(f"Profile:  {profile['name']} ({profile['status']}). Notes: {PLUGIN / 'devices' / profile['notes_file']}")
    else:
        print("Profile:  none. This console has not been tested with this plugin; check each step on its screen.")
    print(f"Android:  {info['android']} (SDK {info['sdk']})")
    print(f"Chip:     {info['soc'] or 'unknown'}")
    print(f"Memory:   {info['ram_gb'] or 'unknown'} GB")
    for d in info["displays"]:
        print(f"Screen:   display {d['logical']}, {d['role']}, {d['size'][0]}x{d['size'][1]}")
    cards = ", ".join(f"/storage/{v}" for v in info["volumes"])
    print(f"Storage:  /storage/emulated/0 (internal){', ' + cards + ' (card)' if cards else ', no card'}")
    print(f"Apps installed by the owner ({len(info['packages'])}): {', '.join(info['packages']) or 'none'}")


def captures_folder(args) -> Path:
    if args.out:
        return Path(args.out)
    project = progress.path(Path.cwd()).parent
    return project / "captures" if project.is_dir() else Path(tempfile.gettempdir()) / "retro-handheld"


def console_path(value: str) -> str:
    """A path on the console. Undoes what Git Bash on Windows does to it.

    Git Bash turns /storage/x into C:/Program Files/Git/storage/x before Python sees it.
    """
    changed = re.match(r"[A-Za-z]:[/\\].*?[/\\]((?:storage|sdcard)(?:/.*)?)$", value)
    return f"/{changed[1]}" if changed else value


def print_captures(files, problems):
    for file in files:
        print(f"Capture:  {file}")
    for problem in problems:
        print(f"No capture of {problem}")


def look_screen(args):
    adb = connect(args)
    print_captures(*screen.capture_all(adb, captures_folder(args), "screen"))
    try:
        controls = screen.read_controls(adb)
    except HandheldError as error:
        print(error)
        return
    for control in controls:
        if control.text or control.desc:
            print(f"  {'[on] ' if control.checked else ''}{screen.describe(control)}")


def do_press(args):
    print(f"Pressed {screen.describe(screen.press(connect(args), args.text, args.display, args.index))}")


def do_key(args):
    screen.key(connect(args), args.key, args.display)


def do_scroll(args):
    screen.scroll(connect(args), args.direction, args.display)


def do_wake(args):
    screen.wake(connect(args))


def look_games(args):
    games = launch.list_games(connect(args), args.system, args.roms, args.match)
    print("\n".join(games[: args.limit]))
    if len(games) > args.limit:
        print(f"... and {len(games) - args.limit} more. Narrow it with --match.")


def do_launch(args):
    evidence = launch.launch(
        connect(args), args.system, args.path, args.roms, emulator=args.emulator, core=args.core,
        wait=args.wait, out=captures_folder(args), replace=args.replace,
    )
    if not evidence.running:
        state = "is NOT running: it closed"
    elif evidence.in_front:
        state = "is running and in front"
    else:
        state = f"is running but NOT in front. In front: {evidence.foreground or 'unknown'}"
    print(f"App:      {evidence.package} {state}")
    for line in evidence.crashes:
        print(f"Crash:    {line}")
    print_captures(evidence.captures, evidence.problems)
    print("This does not prove that the game runs. Look at the captures to see what is on screen.")


def do_stop(args):
    print(f"Closed {launch.stop(connect(args), args.app)}.")


def look_progress(args):
    file = progress.path(Path.cwd())
    if file.is_file():
        print(f"{file}\n\n{file.read_text(encoding='utf-8')}")
    else:
        print("No setup in progress in this folder. 'do progress-init' creates the file.")


def do_progress_init(args):
    print(progress.init(Path.cwd(), read_info(connect(args))))


def read_names(value):
    if value is None:
        return None
    path = Path(value)
    items = path.read_text(encoding="utf-8").splitlines() if path.is_file() else value.split(",")
    return [item.strip() for item in items if item.strip()]


def check_arcade(args):
    results = roms.audit_folder(args.folder, roms.load_dat(args.dat), [Path(s) for s in args.source], read_names(args.names))
    if args.json:
        print(json.dumps([vars(r) for r in results], indent=1))
        return
    for r in results:
        detail = f" {r.needs}" if r.needs else (": " + ", ".join(r.missing) if r.missing else "")
        fix = "  (repairable)" if r.repairable and r.status != "complete" else ""
        print(f"{r.name:16} {r.status}{detail}{fix}")
    counts = {}
    for r in results:
        key = "missing files" if r.status.startswith("missing") else r.status
        counts[key] = counts.get(key, 0) + 1
    repairable = sum(r.repairable and r.status != "complete" for r in results)
    print("\n" + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())) + f". Repairable: {repairable}.")


def check_repair(args):
    written = roms.repair(args.folder, roms.load_dat(args.dat), [Path(s) for s in args.source], args.out, read_names(args.names))
    for path in written:
        print(f"Wrote {path}")
    print(f"{len(written)} sets written to {args.out}. The original files were not changed.")


def check_discs(args):
    problems = roms.check_discs(args.folder, deep=args.deep, names=read_names(args.names))
    for name, problem in problems:
        print(f"{name}: {problem}")
    print(f"{len(problems)} problems found{'' if args.deep else ' (add --deep to read every image to the end)'}.")


def check_dat(args):
    import urllib.request
    folder = Path(args.to) if args.to else (progress.path(Path.cwd()).parent / "dats")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{args.name}.dat"
    partial = folder / f"{args.name}.dat.part"
    try:
        with urllib.request.urlopen(roms.DATS[args.name], timeout=120) as response:
            partial.write_bytes(response.read())
        sets = len(roms.load_dat(partial))
    except (OSError, HandheldError) as error:
        partial.unlink(missing_ok=True)
        raise HandheldError(
            f"The {args.name} DAT downloaded from {roms.DATS[args.name]} is broken or did not download ({error}). "
            "Nothing was saved. Try again later, or use an older copy of the file."
        )
    os.replace(partial, target)
    print(f"{target} ({sets} sets)")


def art_cache(args) -> Path:
    return Path(args.cache) if args.cache else Path("retro-handheld") / "art-cache"


def art_plan(args):
    media = [m.strip() for m in args.media.split(",") if m.strip()]
    unknown = [m for m in media if m not in art.MEDIA]
    if unknown:
        raise HandheldError(f"Unknown media {', '.join(unknown)}. Use {', '.join(art.MEDIA)}.")
    sources = [Path(s) for s in args.source]
    for source in sources:
        if not source.is_dir():
            raise HandheldError(f"{source} is not a folder on this computer.")
    plan = art.make_plan(connect(args), args.roms, args.esde, sources, media, art_cache(args),
                         roms.load_dat(args.dat) if args.dat else None, args.system or None)
    if args.out:
        Path(args.out).write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    if args.json:
        print(json.dumps(plan, indent=1, ensure_ascii=False))
        return
    print("\n".join(art.summary(plan)))
    if args.out:
        print(f"\nPlan saved to {args.out}")


def read_plan(path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise HandheldError(f"I could not read the plan {path} ({error}). Run 'art plan --out' first.")


def art_fetch(args):
    plan = read_plan(args.plan)
    before = sum(1 for i in plan["items"] if i["state"] == "libretro")
    problems = art.fetch_images(plan, art_cache(args))
    Path(args.plan).write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{before - len(problems)} of {before} images from libretro are ready.")
    if problems:
        print("Not downloaded:\n" + "\n".join(f"  {p}" for p in problems))


def art_push(args):
    plan = read_plan(args.plan)
    with tempfile.TemporaryDirectory() as staging:
        print("Closing ES-DE so it reads the new images when it opens again.")
        count, problems = art.push_images(connect(args), plan, args.esde or plan.get("esde", "/sdcard/ES-DE"), Path(staging))
    print(f"Copied {count} images. Nothing on the console was replaced.")
    if problems:
        print("Problems:\n" + "\n".join(f"  {p}" for p in problems))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="handheld.py", description=__doc__)
    groups = parser.add_subparsers(dest="group", required=True)
    look = groups.add_parser("look", help="read only").add_subparsers(dest="command", required=True)

    def command(group, name, handler, help):
        sub = group.add_parser(name, help=help)
        sub.add_argument("--serial", help="which console, when several are connected")
        sub.set_defaults(handler=handler)
        return sub

    command(look, "devices", look_devices, "list connected consoles")
    info = command(look, "info", look_info, "what the console is and what it has installed")
    info.add_argument("--json", action="store_true")
    look_at = command(look, "screen", look_screen, "capture every screen and list its controls")
    look_at.add_argument("--out", help="folder for the captures")
    command(look, "progress", look_progress, "show the setup in progress in this folder")
    games = command(look, "games", look_games, "list the games of one system")
    games.add_argument("system", help="folder name, such as snes")
    games.add_argument("--roms", required=True, type=console_path, help="folder that contains the system folders")
    games.add_argument("--match", default="", help="only names that contain this text")
    games.add_argument("--limit", type=int, default=50)

    do = groups.add_parser("do", help="can change the console").add_subparsers(dest="command", required=True)
    press = command(do, "press", do_press, "press a control by its text")
    press.add_argument("text")
    press.add_argument("--display", type=int)
    press.add_argument("--index", type=int, help="which match, counting from 1")
    key = command(do, "key", do_key, "press a button")
    key.add_argument("key", choices=sorted(screen.KEYS))
    key.add_argument("--display", type=int, default=0)
    scroll = command(do, "scroll", do_scroll, "scroll a list")
    scroll.add_argument("direction", choices=("up", "down"))
    scroll.add_argument("--display", type=int, default=0)
    command(do, "wake", do_wake, "turn the screen on")
    command(do, "progress-init", do_progress_init, "create the progress file in this folder")
    start = command(do, "launch", do_launch, "open a game and gather evidence")
    start.add_argument("system", help="folder name, such as snes")
    start.add_argument("path", type=console_path, help="full path of the game on the console")
    start.add_argument("--roms", required=True, type=console_path, help="folder that contains the system folders")
    start.add_argument("--emulator", choices=sorted(launch.LAUNCHERS))
    start.add_argument("--core", help="RetroArch core, such as snes9x")
    start.add_argument("--wait", type=int, help="seconds before looking")
    start.add_argument("--replace", action="store_true", help="close an emulator that is already open")
    start.add_argument("--out", help="folder for the captures")
    stop = command(do, "stop", do_stop, "close an app")
    stop.add_argument("app", help="its package, or the name of an emulator")

    check = groups.add_parser("check", help="check game files on this computer").add_subparsers(dest="command", required=True)

    def files(name, handler, help):
        sub = check.add_parser(name, help=help)
        sub.set_defaults(handler=handler)
        return sub

    def arcade_options(sub):
        sub.add_argument("folder", help="folder with the arcade zips")
        sub.add_argument("--dat", required=True, help="the emulator's DAT file ('check dat' downloads it)")
        sub.add_argument("--source", action="append", default=[], help="other folder with zips to repair from; repeat it")
        sub.add_argument("--names", help="only these sets: a file with one per line, or names separated by commas")

    arcade = files("arcade", check_arcade, "compare arcade zips with the emulator's DAT")
    arcade_options(arcade)
    arcade.add_argument("--json", action="store_true")
    fix = files("repair", check_repair, "write complete sets to a new folder")
    arcade_options(fix)
    fix.add_argument("--out", required=True, help="new folder for the rebuilt zips")
    discs = files("discs", check_discs, "find disc images that point to missing files, and damaged zips")
    discs.add_argument("folder")
    discs.add_argument("--deep", action="store_true", help="also read every image to the end")
    discs.add_argument("--names", help="only these files: a file with one per line, or names separated by commas")
    dat = files("dat", check_dat, "download an official DAT")
    dat.add_argument("name", choices=sorted(roms.DATS))
    dat.add_argument("--to", help="folder for the DAT")

    images = groups.add_parser("art", help="artwork for ES-DE").add_subparsers(dest="command", required=True)
    plan = command(images, "plan", art_plan, "what each game needs and where it will come from (read only)")
    plan.add_argument("--roms", required=True, type=console_path, help="folder that contains the system folders")
    plan.add_argument("--source", action="append", required=True, help="folder on this computer with images; repeat it")
    plan.add_argument("--media", default="covers", help="covers, screenshots, titlescreens, separated by commas")
    plan.add_argument("--esde", default="/sdcard/ES-DE", type=console_path, help="ES-DE folder on the console")
    plan.add_argument("--system", action="append", help="only this system; repeat it")
    plan.add_argument("--dat", help="arcade DAT, for parent sets and libretro arcade names")
    plan.add_argument("--cache", help="folder for libretro lists and images")
    plan.add_argument("--out", help="save the plan to this file")
    plan.add_argument("--json", action="store_true")
    fetch = images.add_parser("fetch", help="download the libretro images of a plan")
    fetch.add_argument("plan")
    fetch.add_argument("--cache", help="folder for libretro lists and images")
    fetch.set_defaults(handler=art_fetch)
    push = command(images, "push", art_push, "copy the plan's images to ES-DE; closes ES-DE, replaces nothing")
    push.add_argument("plan")
    push.add_argument("--esde", type=console_path, help="ES-DE folder on the console (default: the plan's)")
    return parser


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        args.handler(args)
    except HandheldError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
