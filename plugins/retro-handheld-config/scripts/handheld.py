#!/usr/bin/env python3
"""Look at and control an Android retro handheld over USB.

'look' commands only read. 'do' commands can change what is on the console.
"""
from __future__ import annotations

import argparse
import sys

from handheld_lib.adb import Adb, HandheldError, NO_DEVICE, advice, find_adb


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
