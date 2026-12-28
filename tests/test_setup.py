from pathlib import Path
import os
import subprocess

import pytest

from scripts import setup


def test_launcher_is_relocatable_and_keeps_existing_cli_commands():
    shell = setup.launcher_text(False)
    windows = setup.launcher_text(True)

    assert '"$(dirname -- "$0")/.."' in shell
    assert 'exec npm start' in shell
    assert '"$ROOT/.venv/bin/opensky" "$@"' in shell
    assert "%~dp0.." in windows
    assert "call npm start" in windows
    assert r"\.venv\Scripts\opensky.exe" in windows
    assert "/Users/" not in shell and "C:\\Users\\" not in windows


@pytest.mark.skipif(os.name == "nt", reason="Exercises the POSIX launcher")
def test_posix_launcher_starts_desktop_without_args_and_forwards_cli_args(tmp_path):
    root = tmp_path / "clone with spaces"
    bin_dir = root / "bin"
    desktop = root / "desktop"
    python_bin = root / ".venv/bin"
    fake_path = tmp_path / "fake-path"
    for directory in (bin_dir, desktop, python_bin, fake_path):
        directory.mkdir(parents=True)
    launcher = bin_dir / "opensky"
    launcher.write_text(setup.launcher_text(False), encoding="utf-8")
    launcher.chmod(0o755)
    (python_bin / "opensky").write_text(
        '#!/bin/sh\nprintf "cli:%s\\n" "$*"\n', encoding="utf-8"
    )
    (python_bin / "opensky").chmod(0o755)
    npm = fake_path / "npm"
    npm.write_text('#!/bin/sh\nprintf "desktop:%s:%s\\n" "$PWD" "$*"\n', encoding="utf-8")
    npm.chmod(0o755)
    env = {**os.environ, "PATH": f"{fake_path}{os.pathsep}{os.environ['PATH']}"}

    desktop_run = subprocess.run([str(launcher)], env=env, capture_output=True, text=True, check=True)
    cli_run = subprocess.run([str(launcher), "doctor", "--ping"], env=env,
                             capture_output=True, text=True, check=True)

    assert desktop_run.stdout.strip() == f"desktop:{desktop}:start"
    assert cli_run.stdout.strip() == "cli:doctor --ping"


def test_setup_block_replaces_only_its_own_block_and_is_idempotent(tmp_path):
    profile = "# user config\nexport EDITOR=vim\n"
    block = setup.shell_path_block(tmp_path / "clone with spaces" / "bin", "zsh")

    once = setup.replace_managed_block(profile, block)
    twice = setup.replace_managed_block(once, block)

    assert twice == once
    assert twice.startswith(profile)
    assert twice.count(setup.BEGIN) == 1
    assert "clone with spaces" in twice
    assert "export EDITOR=vim" in twice


def test_unmatched_setup_marker_is_not_silently_overwritten():
    with pytest.raises(ValueError, match="without its matching"):
        setup.replace_managed_block(f"{setup.BEGIN}\ncustom user text", "replacement")


def test_shell_startup_files_match_supported_shells(tmp_path):
    assert setup.shell_startup_files(tmp_path, "/bin/zsh") == [
        tmp_path / ".zprofile", tmp_path / ".zshrc"
    ]
    assert setup.shell_startup_files(tmp_path, "/usr/bin/bash") == [
        tmp_path / ".profile", tmp_path / ".bashrc"
    ]
    assert setup.shell_startup_files(tmp_path, "/usr/bin/fish") == [
        tmp_path / ".config/fish/conf.d/opensky.fish"
    ]
    with pytest.raises(RuntimeError, match="supported shells"):
        setup.shell_startup_files(tmp_path, "/bin/tcsh")


def test_windows_path_prepend_preserves_existing_entries(monkeypatch):
    monkeypatch.setattr(setup.os, "pathsep", ";")
    bin_dir = Path("C:/Users/alex/OpenSky/bin")
    existing = r"C:\Windows\System32;C:\Tools"

    updated = setup.add_windows_user_path(bin_dir, existing)
    repeated = setup.add_windows_user_path(bin_dir, updated)

    assert updated == str(bin_dir) + ";" + existing
    assert repeated == updated


@pytest.mark.parametrize(
    ("version", "expected"),
    [("v22.18.0\n", (22, 18, 0)), ("23.1.2", (23, 1, 2))],
)
def test_node_version_check_accepts_supported_releases(monkeypatch, version, expected):
    class Result:
        stdout = version

    monkeypatch.setattr(setup.subprocess, "run", lambda *args, **kwargs: Result())
    assert setup.check_node_version() == expected


def test_node_version_check_rejects_old_release(monkeypatch):
    class Result:
        stdout = "v22.17.1"

    monkeypatch.setattr(setup.subprocess, "run", lambda *args, **kwargs: Result())
    with pytest.raises(RuntimeError, match="22.18 or newer"):
        setup.check_node_version()
