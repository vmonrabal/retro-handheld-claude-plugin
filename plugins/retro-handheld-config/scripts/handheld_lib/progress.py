"""The file that lets a later session continue the setup."""
from __future__ import annotations

from pathlib import Path

FOLDER = "retro-handheld"
TEMPLATE = """# Handheld setup

## Console

{manufacturer} {model}, Android {android}, {ram_gb} GB of RAM

## What I want to play

## Plan

## Done

## Evidence

| System | Game | Level | Capture | Notes |
|---|---|---|---|---|

## Pending

## Backups
"""


def path(folder: Path) -> Path:
    return Path(folder) / FOLDER / "PROGRESS.md"


def init(folder: Path, info: dict) -> Path:
    """Create the progress folder. Keeps a progress file that already exists."""
    file = path(folder)
    (file.parent / "captures").mkdir(parents=True, exist_ok=True)
    (file.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    if not file.exists():
        file.write_text(TEMPLATE.format(**info), encoding="utf-8")
    return file
