"""A small, private, linked Markdown knowledge base for OpenSky tasks."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

MAX_PAGE_CHARS = 20_000
MAX_CONTEXT_CHARS = 32_000

INDEX = """# OpenSky knowledge

Keep durable, confirmed facts concise. Never store secrets, credentials, or highly sensitive personal details.

## User
- [Profile](user.md)
- [Preferences](preferences.md)

## Projects and tools
- [Projects](projects.md)
- [Tools](tools.md)
- [Other useful facts](other.md)
"""

SEED_PAGES = {
    "user.md": "# User profile\n\nNo confirmed profile details retained yet.\n",
    "preferences.md": (
        "# Preferences\n\n"
        "- Prefers implementation work to include appropriate tests and validation.\n"
        "- Wants routine recoverable terminal changes to proceed directly, with approval for destructive or uncertain operations.\n"
    ),
    "projects.md": (
        "# Projects\n\n"
        "- OpenSky is the active project: a Python agent/engine with an Electron desktop shell.\n"
        "- Recent work includes a structured model task plan, a guarded integrated terminal, and press-and-hold microphone capture.\n"
    ),
    "tools.md": (
        "# Tools\n\n"
        "- OpenSky's integrated terminal passes argv directly without a shell; uncertain or destructive operations require approval.\n"
    ),
    "other.md": "# Other useful facts\n\nNo additional confirmed facts retained yet.\n",
}


class KnowledgeBase:
    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or Path.home() / ".opensky" / "knowledge").expanduser()

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.root.is_symlink():
            raise ValueError("knowledge directory cannot be a symbolic link")
        self.root.chmod(0o700)
        self._create_if_missing("index.md", INDEX)
        for name, body in SEED_PAGES.items():
            self._create_if_missing(name, body)

    def _path(self, name: str) -> Path:
        if (not isinstance(name, str) or not name.endswith(".md") or name in {".", ".."}
                or Path(name).name != name or "/" in name or "\\" in name):
            raise ValueError("knowledge files must be Markdown files directly inside the knowledge directory")
        return self.root / name

    def _create_if_missing(self, name: str, text: str) -> None:
        path = self._path(name)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"knowledge path {name!r} is not a regular file")
            path.chmod(0o600)
            return
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)

    def read(self, name: str) -> str:
        self.ensure()
        path = self._path(name)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"knowledge file {name!r} does not exist as a regular file")
        return path.read_text(encoding="utf-8")

    def write(self, name: str, text: str) -> str:
        self.ensure()
        if not isinstance(text, str) or len(text) > MAX_PAGE_CHARS:
            raise ValueError(f"knowledge content must be text no longer than {MAX_PAGE_CHARS} characters")
        path = self._path(name)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"knowledge path {name!r} is not a regular file")
        if path.exists():
            backup = path.with_name(path.name + ".bak")
            if backup.is_symlink():
                raise ValueError(f"backup path for {name!r} is unsafe")
            shutil.copyfile(path, backup)
            backup.chmod(0o600)
        fd, temp_name = tempfile.mkstemp(prefix=".knowledge-", dir=self.root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        return f"Updated {name}. Previous content is kept in {name}.bak when it existed."

    def context(self) -> str:
        self.ensure()
        index = self.read("index.md")
        linked = re.findall(r"\[[^\]]+\]\(([^)]+\.md)\)", index)
        sections = ["[Persistent knowledge base; index.md]", index]
        seen = {"index.md"}
        for name in linked:
            if name in seen:
                continue
            seen.add(name)
            try:
                text = self.read(name)
            except (OSError, ValueError):
                continue
            sections.extend([f"\n[{name}]", text])
        rendered = "\n".join(sections)
        if len(rendered) > MAX_CONTEXT_CHARS:
            rendered = rendered[:MAX_CONTEXT_CHARS] + "\n[knowledge context truncated]"
        return rendered

    def terminal_command(self, parts: list[str]) -> str:
        """Small internal terminal command family for safe, direct knowledge maintenance."""
        if parts == ["list"]:
            self.ensure()
            names = sorted(path.name for path in self.root.glob("*.md") if not path.is_symlink())
            return "Knowledge files:\n" + "\n".join(names)
        if len(parts) == 2 and parts[0] == "read":
            return self.read(parts[1])
        if len(parts) == 3 and parts[0] == "write":
            return self.write(parts[1], parts[2])
        raise ValueError("use opensky-knowledge list, read <file.md>, or write <file.md> <full Markdown text>")

    @staticmethod
    def terminal_command_is_safe(parts: list[str]) -> bool:
        if parts == ["list"]:
            return True
        if len(parts) == 2 and parts[0] == "read":
            try:
                KnowledgeBase._check_name(parts[1])
                return True
            except ValueError:
                return False
        if len(parts) == 3 and parts[0] == "write" and len(parts[2]) <= MAX_PAGE_CHARS:
            try:
                KnowledgeBase._check_name(parts[1])
                return True
            except ValueError:
                return False
        return False

    @staticmethod
    def _check_name(name: str) -> None:
        if (not isinstance(name, str) or not name.endswith(".md") or name in {".", ".."}
                or Path(name).name != name or "/" in name or "\\" in name):
            raise ValueError("knowledge files must be Markdown files directly inside the knowledge directory")
