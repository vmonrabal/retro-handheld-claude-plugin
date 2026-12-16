#!/usr/bin/env python3
"""Look at and control an Android retro handheld over USB.

'look' commands only read. 'do' commands can change what is on the console.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from handheld_lib import screen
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
    return Path(args.out) if args.out else Path(tempfile.gettempdir()) / "retro-handheld"


def capture_all(adb, folder: Path, name: str) -> list[Path]:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return [screen.capture(adb, d, folder / f"{stamp}-{name}-{d.role}{d.logical}.png") for d in screen.list_displays(adb)]


def look_screen(args):
    adb = connect(args)
    for file in capture_all(adb, captures_folder(args), "screen"):
        print(f"Capture: {file}")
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
