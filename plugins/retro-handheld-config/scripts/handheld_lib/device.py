"""Identify the console and match it to a profile."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .adb import HandheldError
from .screen import list_displays

MARKETED_GB = (1, 2, 3, 4, 6, 8, 12, 16, 18, 24, 32)


def read_info(adb) -> dict:
    def prop(name):
        return adb.shell("getprop", name).strip()

    sdk = prop("ro.build.version.sdk")
    if not sdk.isdigit():
        raise HandheldError(
            "This console does not answer like Android. Handhelds that run Linux are not supported yet."
        )
    memory = re.search(r"MemTotal:\s+(\d+)", adb.shell("cat", "/proc/meminfo"))
    gb = int(memory[1]) / 1024 / 1024 if memory else 0
    return {
        "manufacturer": prop("ro.product.manufacturer"),
        "model": prop("ro.product.model"),
        "android": prop("ro.build.version.release"),
        "sdk": int(sdk),
        "soc": prop("ro.soc.model"),
        # Android reports a little less than the size on the box.
        "ram_gb": next((size for size in MARKETED_GB if size >= gb), round(gb)) if gb else None,
        "displays": [{"logical": d.logical, "role": d.role, "size": list(d.size)} for d in list_displays(adb)],
        "volumes": [v for v in adb.shell("ls", "/storage").split() if v not in ("emulated", "self")],
        "packages": sorted(
            line[len("package:"):].strip()
            for line in adb.shell("pm", "list", "packages", "-3").splitlines()
            if line.startswith("package:")
        ),
    }


def load_profiles(folder: Path) -> list[dict]:
    return [json.loads(file.read_text(encoding="utf-8")) for file in sorted(Path(folder).glob("*.json"))]


def match_profile(info: dict, profiles: list[dict]) -> dict | None:
    for profile in profiles:
        wanted = profile["match"]
        if (
            wanted["manufacturer"].lower() == info["manufacturer"].lower()
            and wanted["model"].lower() in info["model"].lower()
        ):
            return profile
    return None
