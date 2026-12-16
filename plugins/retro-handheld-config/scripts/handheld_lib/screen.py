"""See the screens, find controls by their text, press them."""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .adb import HandheldError

DUMP_FILE = "/data/local/tmp/handheld-ui.xml"
PNG_START = b"\x89PNG\r\n\x1a\n"
KEYS = {
    "back": 4, "home": 3, "enter": 66,
    "up": 19, "down": 20, "left": 21, "right": 22,
    "a": 96, "b": 97, "x": 99, "y": 100, "start": 108, "select": 109,
}


@dataclass
class Display:
    logical: int
    physical: str  # id used by screencap; differs on every unit
    role: str
    size: tuple = (0, 0)


@dataclass
class Control:
    text: str
    desc: str
    id: str
    display: int
    bounds: tuple
    checked: bool = False
    path: tuple = ()  # place in the tree, to tell nested controls from overlapping ones

    @property
    def center(self) -> tuple:
        left, top, right, bottom = self.bounds
        return (left + right) // 2, (top + bottom) // 2

    @property
    def label(self) -> str:
        return self.text or self.desc or self.id.rpartition("/")[2]

    def contains(self, other: "Control") -> bool:
        return len(self.path) < len(other.path) and other.path[: len(self.path)] == self.path


def list_displays(adb) -> list[Display]:
    found = {}
    for line in adb.shell("dumpsys", "display").splitlines():
        logical = re.search(r"DisplayInfo\{.*?displayId (\d+)", line)
        physical = re.search(r'uniqueId "local:(\d+)"', line)
        if logical and physical:
            size = re.search(r"real (\d+) x (\d+)", line)
            # The override line comes second and follows the current rotation.
            found[int(logical[1])] = (physical[1], (int(size[1]), int(size[2])) if size else (0, 0))
    if not found:
        return [Display(0, "", "main")]
    return [
        Display(logical, physical, "main" if position == 0 else "second", size)
        for position, (logical, (physical, size)) in enumerate(sorted(found.items()))
    ]


def _controls_from(xml: str) -> list[Control]:
    root = ET.fromstring(xml.encode())
    controls = []

    def walk(element, display, path):
        for position, node in enumerate(element):
            place = path + (position,)
            walk(node, display, place)
            if node.tag != "node":
                continue
            bounds = tuple(map(int, re.findall(r"-?\d+", node.get("bounds", ""))))
            if node.get("package") == "com.android.systemui" or len(bounds) != 4:
                continue
            control = Control(
                node.get("text", ""), node.get("content-desc", ""), node.get("resource-id", ""),
                display, bounds, node.get("checked") == "true", place,
            )
            if control.label:
                controls.append(control)

    for display in root.iter("display"):
        walk(display, int(display.get("id", 0)), (display.get("id"),))
    if root.tag != "displays":
        walk(root, 0, ())
    controls.sort(key=lambda c: (c.display, c.path[1:] if root.tag == "displays" else c.path))
    return controls


def read_controls(adb) -> list[Control]:
    for attempt in range(4):
        if attempt:
            time.sleep(1)
        adb.shell("rm", "-f", DUMP_FILE)
        adb.shell("uiautomator", "dump", "--windows", DUMP_FILE)
        xml = adb.shell("cat", DUMP_FILE)
        if xml.strip():
            try:
                return _controls_from(xml)
            except ET.ParseError:
                continue
        if re.search(r"mWakefulness=(?!Awake)\w", adb.shell("dumpsys", "power")):
            raise HandheldError("The console is asleep, so its captures are black. Wake it with 'do wake' and look again.")
    raise HandheldError(
        "This screen does not describe its controls. Games and some emulator menus draw their own. "
        "Look at the capture instead, and use 'do key' or ask the owner to tap."
    )


def _names(control: Control) -> list[str]:
    return [n.lower() for n in (control.text, control.desc, control.id.rpartition("/")[2]) if n]


def find(controls, query: str, display=None) -> list[Control]:
    """Exact matches if there are any, otherwise partial ones."""
    wanted = query.strip().lower()
    if not wanted:
        raise HandheldError("Say which text to look for.")
    pool = [c for c in controls if display is None or c.display == display]
    matches = [c for c in pool if wanted in _names(c)] or [c for c in pool if any(wanted in n for n in _names(c))]
    # A button and the label inside it are one control: keep the innermost.
    return [c for c in matches if not any(c.contains(o) for o in matches)]


def describe(control: Control) -> str:
    return f"{control.label} (display {control.display})"


def press(adb, query: str, display=None, index=None) -> Control:
    controls = read_controls(adb)
    matches = find(controls, query, display)
    if not matches:
        visible = "\n".join(f"  {describe(c)}" for c in controls if c.text or c.desc) or "  nothing with a name"
        raise HandheldError(f"'{query}' is not on the screen. What is there:\n{visible}")
    if index is not None:
        if not 1 <= index <= len(matches):
            raise HandheldError(f"--index must be between 1 and {len(matches)}.")
        chosen = matches[index - 1]
    elif len(matches) > 1 or query.strip().lower() not in _names(matches[0]):
        # 'Install' is also inside 'Uninstall', and 'Allow' inside "Don't allow".
        options = "\n".join(f"  --index {n}: {describe(c)} at {c.center}" for n, c in enumerate(matches, 1))
        count = f"{len(matches)} matches" if len(matches) > 1 else "No exact match"
        raise HandheldError(f"{count} for '{query}'. Nothing was pressed. Use the exact text or choose one:\n{options}")
    else:
        chosen = matches[0]
    x, y = chosen.center
    adb.shell("input", "-d", str(chosen.display), "tap", str(x), str(y), check=True)
    return chosen


def capture(adb, display: Display, out: Path) -> Path:
    which = ["-d", display.physical] if display.physical else []
    data = adb.exec_out("screencap", *which, "-p")
    start = data.find(PNG_START)
    if start < 0:
        raise HandheldError("The console did not return a screen capture. Wake it up and try again.")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data[start:])
    return out


def capture_all(adb, folder: Path, name: str) -> tuple:
    """Capture every screen. Returns the files and what went wrong with the rest."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    files, problems = [], []
    for display in list_displays(adb):
        try:
            files.append(capture(adb, display, Path(folder) / f"{stamp}-{name}-{display.role}{display.logical}.png"))
        except HandheldError as error:
            problems.append(f"display {display.logical}: {error}")
    return files, problems


def scroll(adb, direction: str, display: int = 0) -> None:
    target = next((d for d in list_displays(adb) if d.logical == display), None)
    if target is None or not all(target.size):
        raise HandheldError(f"I cannot read the size of display {display}.")
    width, height = target.size
    low, high = height * 7 // 10, height * 3 // 10
    start, end = (low, high) if direction == "down" else (high, low)
    middle = str(width // 2)
    adb.shell("input", "-d", str(display), "swipe", middle, str(start), middle, str(end), "300", check=True)


def key(adb, name: str, display: int = 0) -> None:
    adb.shell("input", "-d", str(display), "keyevent", str(KEYS[name]), check=True)


def wake(adb) -> None:
    adb.shell("input", "keyevent", "224", check=True)
    adb.shell("wm", "dismiss-keyguard")
