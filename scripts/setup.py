"""Install this checkout and make its desktop app available as ``opensky``."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

BEGIN = "# >>> OpenSky checkout PATH >>>"
END = "# <<< OpenSky checkout PATH <<<"


def repository_root() -> Path:
    return Path(__file__).resolve().parent.parent


def launcher_text(windows: bool) -> str:
    """Return a relocatable command shim; setup never bakes in the checkout path."""
    if windows:
        return r'''@echo off
set "OPENSKY_ROOT=%~dp0.."
if "%~1"=="" (
  pushd "%OPENSKY_ROOT%\desktop"
  call npm start
  set "OPENSKY_EXIT=%ERRORLEVEL%"
  popd
  exit /b %OPENSKY_EXIT%
)
"%OPENSKY_ROOT%\.venv\Scripts\opensky.exe" %*
'''
    return '''#!/bin/sh
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ "$#" -eq 0 ]; then
    cd "$ROOT/desktop" || exit 1
    exec npm start
fi
exec "$ROOT/.venv/bin/opensky" "$@"
'''


def replace_managed_block(contents: str, block: str) -> str:
    """Replace only our own PATH block, leaving all user content intact."""
    start = contents.find(BEGIN)
    if start >= 0:
        end = contents.find(END, start)
        if end < 0:
            raise ValueError(f"Found {BEGIN} without its matching {END}; refusing to edit the file")
        end += len(END)
        if end < len(contents) and contents[end:end + 1] == "\n":
            end += 1
        contents = contents[:start] + contents[end:]
    if contents and not contents.endswith("\n"):
        contents += "\n"
    return contents + block.rstrip() + "\n"


def shell_path_block(bin_dir: Path, shell: str) -> str:
    path = str(bin_dir)
    if shell == "fish":
        command = f"fish_add_path --move --path {shlex.quote(path)}"
    else:
        command = f"export PATH={shlex.quote(path)}:$PATH"
    return f"{BEGIN}\n{command}\n{END}"


def shell_startup_files(home: Path, shell: str) -> list[Path]:
    name = Path(shell).name.lower()
    if name == "zsh":
        return [home / ".zprofile", home / ".zshrc"]
    if name == "bash":
        login = home / ".bash_profile" if (home / ".bash_profile").exists() else home / ".profile"
        return [login, home / ".bashrc"]
    if name == "fish":
        return [home / ".config" / "fish" / "conf.d" / "opensky.fish"]
    raise RuntimeError(f"Unsupported shell {name!r}; supported shells are bash, zsh, and fish")


def add_windows_user_path(bin_dir: Path, current: str) -> str:
    """Put this checkout first while preserving every existing PATH entry."""
    wanted = os.path.normcase(os.path.normpath(str(bin_dir)))
    entries = [part for part in current.split(os.pathsep) if part]
    existing_index = next((i for i, part in enumerate(entries)
                           if os.path.normcase(os.path.normpath(part)) == wanted), None)
    if existing_index is None:
        entries.insert(0, str(bin_dir))
    elif existing_index:
        entries.insert(0, entries.pop(existing_index))
    return os.pathsep.join(entries)


def _install_windows_path(bin_dir: Path) -> None:
    import winreg

    key_path = r"Environment"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        updated = add_windows_user_path(bin_dir, current)
        if updated != current:
            winreg.SetValueEx(key, "Path", 0, kind, updated)


def install_dependencies(root: Path) -> None:
    check_node_version()
    venv = root / ".venv"
    if not venv.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([str(python), "-m", "pip", "install", "-e", ".[voice]"], cwd=root, check=True)
    subprocess.run(["npm", "ci"], cwd=root / "desktop", check=True)


def check_node_version() -> tuple[int, int, int]:
    result = subprocess.run(["node", "--version"], capture_output=True, text=True, check=True)
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", result.stdout.strip())
    if not match:
        raise RuntimeError(f"Could not read Node.js version from {result.stdout.strip()!r}")
    version = tuple(map(int, match.groups()))
    if version < (22, 18, 0):
        raise RuntimeError(f"OpenSky desktop requires Node.js 22.18 or newer; found {result.stdout.strip()}")
    return version


def configure_path(bin_dir: Path) -> list[Path]:
    if os.name == "nt":
        _install_windows_path(bin_dir)
        return []
    shell = os.environ.get("SHELL", "")
    files = shell_startup_files(Path.home(), shell)
    block = shell_path_block(bin_dir, Path(shell).name.lower())
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        original = path.read_text(encoding="utf-8") if path.exists() else ""
        updated = replace_managed_block(original, block)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
    return files


def main() -> int:
    if sys.version_info < (3, 10):
        raise RuntimeError("OpenSky setup requires Python 3.10 or newer")
    root = repository_root()
    bin_dir = root / "bin"
    bin_dir.mkdir(exist_ok=True)
    launcher = bin_dir / ("opensky.cmd" if os.name == "nt" else "opensky")
    launcher.write_text(launcher_text(os.name == "nt"), encoding="utf-8", newline="")
    if os.name != "nt":
        launcher.chmod(0o755)

    print(f"Setting up this OpenSky checkout: {root}")
    install_dependencies(root)
    files = configure_path(bin_dir)
    print("Setup complete. Restart your terminal, then run `opensky` to start this checkout.")
    if files:
        print("PATH was added to: " + ", ".join(str(path) for path in files))
        print("For this terminal, run: source " + shlex.quote(str(files[0])))
    else:
        print("The current Windows terminal must be restarted to pick up the updated user PATH.")
    print("The app uses the existing ~/.opensky configuration; setup does not overwrite it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
