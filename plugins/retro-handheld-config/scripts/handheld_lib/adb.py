"""Find adb, pick the console and run commands on it."""
from __future__ import annotations

import glob
import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class HandheldError(Exception):
    """A problem to explain to the person, without a traceback."""


NO_DEVICE = (
    "No console found. Check three things:\n"
    "  1. USB debugging is on, in Developer options.\n"
    "  2. The cable is a data cable, not a charge-only one.\n"
    "  3. The console is on and unlocked."
)
ADVICE = {
    "unauthorized": "Accept the USB debugging prompt on the console. If it does not show, "
    "unplug the cable, unlock the console and plug it in again.",
    "offline": "Unplug the cable and plug it in again. If it stays offline, restart the console.",
    "no permissions": "This computer is not allowed to use the USB device. On Linux, install the "
    "Android udev rules, then unplug the console and plug it in again.",
}
LOST = re.compile(
    r"device '[^']*' not found|no devices/emulators found|device (still )?(offline|unauthorized|authorizing)"
    r"|error: closed|protocol fault|more than one device|device not found",
    re.I,
)


@dataclass
class Device:
    serial: str
    state: str
    model: str = ""


def is_wsl() -> bool:
    return bool(os.environ.get("WSL_DISTRO_NAME"))


def windows_path(path) -> str:
    """The Windows form of a WSL path, for adb.exe."""
    done = subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True)
    if done.returncode:
        raise HandheldError(f"I could not turn {path} into a Windows path: {done.stderr.strip()}")
    return done.stdout.strip()


def sdk_candidates() -> list[Path]:
    """Usual places where Android tools live, on each system."""
    roots = [Path.home() / "Library/Android/sdk", Path.home() / "Android/Sdk"]
    if os.environ.get("LOCALAPPDATA"):
        roots.append(Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk")
    if is_wsl():
        roots += [Path(p) for p in glob.glob("/mnt/c/Users/*/AppData/Local/Android/Sdk")]
    return [root / "platform-tools" / name for root in roots for name in ("adb", "adb.exe")]


def find_adb(env=os.environ) -> str:
    chosen = env.get("HANDHELD_ADB")
    if chosen:
        if Path(chosen).is_file():
            return chosen
        raise HandheldError(f"HANDHELD_ADB points to a file that does not exist: {chosen}")
    path = env.get("PATH", "")
    for name in ("adb", "adb.exe"):
        found = shutil.which(name, path=path) if path else None
        if found:
            return found
    for candidate in sdk_candidates():
        if candidate.is_file():
            return str(candidate)
    raise HandheldError(
        "adb is not installed, or not where I can find it. Download Android platform-tools from\n"
        "https://developer.android.com/tools/releases/platform-tools, unzip it, and either add it to\n"
        "PATH or set HANDHELD_ADB to the full path of adb."
    )


def parse_devices(output: str) -> list[Device]:
    devices = []
    started = False
    for line in output.splitlines():
        if line.startswith("List of devices"):
            started = True
        elif started and line.strip():
            serial, _, rest = line.strip().partition("\t")
            if not rest:
                serial, _, rest = line.strip().partition(" ")
            rest = rest.strip()
            state = "no permissions" if rest.startswith("no permissions") else rest.split(" ")[0]
            model = re.search(r"\bmodel:(\S+)", rest)
            devices.append(Device(serial, state, model[1] if model else ""))
    return devices


def advice(state: str) -> str:
    return ADVICE.get(state, f"The console is in the state '{state}'. Unplug it, plug it in and try again.")


class Adb:
    def __init__(self, path: str, serial: str | None = None, run=subprocess.run):
        self.path = path
        self.serial = serial
        self._run = run

    def _call(self, args: list[str], timeout: float) -> subprocess.CompletedProcess:
        command = [self.path] + (["-s", self.serial] if self.serial else []) + args
        options = {}
        if self.path.lower().endswith(".exe") and is_wsl():
            # Windows programs complain when started from a Linux folder.
            options["cwd"] = str(Path(self.path).resolve().parent)
        try:
            done = self._run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, **options)
        except subprocess.TimeoutExpired:
            raise HandheldError(
                f"The console stopped answering after {timeout:g} seconds. Check the cable and that the console is awake."
            ) from None
        except OSError as error:
            raise HandheldError(f"I could not run adb at {self.path}: {error}") from None
        dropped = done.returncode == 255 and not done.stdout and not done.stderr
        if dropped or (done.returncode and LOST.search(done.stderr.decode(errors="replace"))):
            raise HandheldError(
                "The connection to the console was lost. Check the cable, unplug it and plug it in again, "
                "then run 'look devices'."
            )
        return done

    def devices(self) -> list[Device]:
        serial, self.serial = self.serial, None
        try:
            done = self._call(["devices", "-l"], 30)
            if done.returncode:
                raise HandheldError(f"adb could not list the consoles:\n{done.stderr.decode(errors='replace').strip()}")
            return parse_devices(done.stdout.decode(errors="replace").replace("\r", ""))
        finally:
            self.serial = serial

    def select(self) -> Device:
        """Pick the only console, or the one asked for. Never guesses."""
        found = self.devices()
        if self.serial:
            found = [d for d in found if d.serial == self.serial]
            if not found:
                raise HandheldError(f"There is no console with serial {self.serial}. Run 'look devices'.")
        if not found:
            raise HandheldError(NO_DEVICE)
        if len(found) > 1:
            names = "\n".join(f"  {d.model or 'unknown'} ({d.state}): --serial {d.serial}" for d in found)
            raise HandheldError(f"More than one device is connected. Say which one to use:\n{names}")
        if found[0].state != "device":
            raise HandheldError(f"The console is {found[0].state}. {advice(found[0].state)}")
        self.serial = found[0].serial
        return found[0]

    def shell(self, *args: str, timeout: float = 30, check: bool = False) -> str:
        """Run one command on the console. Each argument arrives exactly as given.

        With check, a command that the console rejects raises HandheldError. Android
        tools often report errors on stderr and still exit with 0.
        """
        done = self._call(["shell", shlex.join(args)], timeout)
        output = done.stdout.decode(errors="replace").replace("\r\n", "\n")
        if check:
            errors = done.stderr.decode(errors="replace").replace("\r\n", "\n")
            problem = re.search(r"^Error.*|^.*Exception\b.*", f"{errors}\n{output}", re.M)
            if done.returncode or problem:
                detail = problem[0] if problem else (errors or output).strip() or f"exit code {done.returncode}"
                raise HandheldError(f"The console rejected '{args[0]}': {detail}")
        return output

    def exec_out(self, *args: str, timeout: float = 30) -> bytes:
        return self._call(["exec-out", shlex.join(args)], timeout).stdout


    def push(self, folder, remote: str, timeout: float = 1800) -> str:
        """Copy the contents of a folder on this computer into a folder on the console."""
        windows = self.path.lower().endswith(".exe") and is_wsl()
        local = (windows_path(folder) + "\\.") if windows else f"{folder}/."
        done = self._call(["push", local, remote], timeout)
        if done.returncode:
            raise HandheldError(f"Copying to the console failed: {done.stderr.decode(errors='replace').strip()}")
        return done.stdout.decode(errors="replace")
