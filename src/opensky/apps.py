"""Find an installed app by the name a person says ("chrome", "word", "vs code").

Handing Windows a bare name, or letting the model fall back to a web link, opened the
wrong app (asked for Chrome, got the default browser). This resolves the name to the
exact program first: the App Paths registry, then Start menu shortcuts.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Callable

ALIASES = {
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "word": "winword",
    "microsoft word": "winword",
    "excel": "excel",
    "microsoft excel": "excel",
    "powerpoint": "powerpnt",
    "microsoft powerpoint": "powerpnt",
    "paint": "mspaint",
    "terminal": "wt",
    "windows terminal": "wt",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "outlook": "olk",
    "teams": "ms-teams",
    "file explorer": "explorer",
    "files": "explorer",
    "calculator": "calc",
    "command prompt": "cmd",
    "snipping tool": "snippingtool",
}
SHORTCUT_TTL = 60.0
_cache: tuple[float, list[Path]] = (0.0, [])


def normalize(name: str) -> str:
    name = re.sub(r"[^\w\s+.-]", "", name.lower()).strip()
    name = re.sub(r"^(the|my)\s+", "", name)
    name = re.sub(r"\s+(app|application|program|browser)$", "", name)
    return ALIASES.get(name, name)


def _app_path(exe: str) -> str | None:
    if sys.platform != "win32":
        return None
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as key:
                value = str(winreg.QueryValue(key, None)).strip('"')
                if value:
                    return value
        except OSError:
            continue
    return None


def _start_menu() -> list[Path]:
    global _cache
    stamp, found = _cache
    if time.monotonic() - stamp < SHORTCUT_TTL and found:
        return found
    roots = [Path(os.environ.get(v, "")) / "Microsoft/Windows/Start Menu/Programs" for v in ("APPDATA", "PROGRAMDATA")]
    found = [p for root in roots if root.is_dir() for p in root.rglob("*.lnk")]
    _cache = (time.monotonic(), found)
    return found


def _best_shortcut(name: str, shortcuts: list[Path]) -> Path | None:
    words = name.split()
    best: tuple[int, int, Path] | None = None
    for path in shortcuts:
        stem = path.stem.lower()
        if "uninstall" in stem:
            continue
        stem_words = re.findall(r"[\w+.-]+", stem)
        if stem == name:
            score = 3
        elif stem_words[-len(words):] == words or stem_words[: len(words)] == words:
            score = 2  # "chrome" in "Google Chrome", "zoom" in "Zoom Workplace"
        elif all(w in stem_words for w in words):
            score = 1
        else:
            continue
        candidate = (score, -len(stem), path)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    return best[2] if best else None


def find(
    spoken: str,
    shortcuts: Callable[[], list[Path]] = _start_menu,
    app_path: Callable[[str], str | None] = _app_path,
    which: Callable[[str], str | None] = shutil.which,
) -> str | None:
    """The program or shortcut to start for a spoken app name, or None if nothing matches."""
    name = normalize(spoken)
    if not name:
        return None
    exe = name if name.endswith(".exe") else f"{name.replace(' ', '')}.exe"
    return app_path(exe) or (str(p) if (p := _best_shortcut(name, shortcuts())) else None) or which(exe)


OPEN_RE = re.compile(r"^(?:please\s+)?(?:open|launch|start|run)\s+(?P<app>[\w\s+.-]{1,40}?)[.!]?$", re.I)


def quick_open(text: str, find_app: Callable[[str], str | None] = find) -> tuple[str, str] | None:
    """For "open chrome" and the like: (name, program) to start right away, without the model."""
    match = OPEN_RE.match(text.strip())
    if not match or re.search(r"\b(and|then|with|in|on|to)\b", match["app"], re.I):
        return None  # anything more than one app is a task for the model
    target = find_app(match["app"])
    return (match["app"].strip(), target) if target else None
