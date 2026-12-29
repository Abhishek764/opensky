"""A small, private, linked Markdown knowledge base for OpenSky tasks."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

MAX_PAGE_CHARS = 20_000
MAX_CONTEXT_CHARS = 32_000
MAX_FACT_CHARS = 600
MAX_FACTS_PER_REVIEW = 8

FACT_PAGES = {
    "user": "user.md",
    "preference": "preferences.md",
    "project": "projects.md",
    "tool": "tools.md",
    "other": "other.md",
}

_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.IGNORECASE),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,})\b"),
    re.compile(r"\b(?:password|passphrase|api[ _-]?key|access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|private[ _-]?key)\b\s*(?:is|=|:)\s*\S+", re.IGNORECASE),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{20,}", re.IGNORECASE),
)
_SENSITIVE_PATTERNS = (
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    re.compile(r"\b(?:\+?\d{1,3}[ .-]?)?(?:\(\d{2,4}\)[ .-]?)?\d{3}[ .-]?\d{4}\b"),
    re.compile(r"\b(?:home|street|mailing|residential) address\b", re.IGNORECASE),
    re.compile(r"\b(?:diagnos(?:is|ed)|medication|medical history|health condition|social security number|ssn|credit card number|bank account number|religious belief|political affiliation|sexual orientation|immigration status)\b", re.IGNORECASE),
)
_TRANSIENT_PATTERNS = (
    re.compile(r"\b(?:this task|this session|right now|today|tomorrow|temporary|one[- ]time|pending|in progress|currently|current tab|current page|current screen)\b", re.IGNORECASE),
)
_STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "before", "does", "from", "have", "into",
    "just", "more", "need", "open", "please", "that", "the", "their", "them", "then", "there", "this",
    "through", "with", "would", "your", "you",
}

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
        text = path.read_text(encoding="utf-8")
        try:
            self._check_safe_text(text)
        except ValueError:
            raise ValueError(f"knowledge file {name!r} contains content that is not safe to share") from None
        return text

    def write(self, name: str, text: str) -> str:
        self.ensure()
        if not isinstance(text, str) or len(text) > MAX_PAGE_CHARS:
            raise ValueError(f"knowledge content must be text no longer than {MAX_PAGE_CHARS} characters")
        self._check_safe_text(text)
        path = self._path(name)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"knowledge path {name!r} is not a regular file")
        if path.exists():
            backup = path.with_name(path.name + ".bak")
            if backup.is_symlink():
                raise ValueError(f"backup path for {name!r} is unsafe")
            previous = path.read_text(encoding="utf-8")
            try:
                self._check_safe_text(previous)
            except ValueError:
                pass  # do not preserve an unsafe previous page in a backup
            else:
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

    def context(self, query: str | None = None) -> str:
        self.ensure()
        index = self.read("index.md")
        linked = re.findall(r"\[[^\]]+\]\(([^)]+\.md)\)", index)
        sections = ["[Persistent knowledge base; index.md]", index]
        query_terms = self._terms(query or "")
        ranked: list[tuple[int, int, str, str]] = []
        for order, name in enumerate(linked):
            if name == "index.md":
                continue
            try:
                text = self.read(name)
            except (OSError, ValueError):
                continue
            terms = self._terms(name.replace(".md", " ") + " " + text)
            score = sum(1 for term in query_terms if any(self._related(term, candidate) for candidate in terms))
            if query is None or name == "preferences.md" or score:
                ranked.append((score, order, name, text))
        if query is not None:
            ranked.sort(key=lambda item: (-item[0], item[1]))
        seen = {"index.md"}
        for _score, _order, name, text in ranked:
            if name in seen:
                continue
            seen.add(name)
            sections.extend([f"\n[{name}]", text])
        if query is not None:
            sections.insert(0, "[Relevant persistent knowledge; check whether each fact still applies before acting]")
        rendered = "\n".join(sections)
        if len(rendered) > MAX_CONTEXT_CHARS:
            rendered = rendered[:MAX_CONTEXT_CHARS] + "\n[knowledge context truncated]"
        return rendered

    def remember(self, category: str, fact: str, source: str, evidence: str) -> str:
        """Append one durable fact only when the model identifies a concrete confirmation source."""
        if not isinstance(category, str) or category not in FACT_PAGES:
            raise ValueError("choose a supported knowledge category")
        if not isinstance(source, str) or source not in {"user_stated", "tool_verified"}:
            raise ValueError("knowledge source must be user_stated or tool_verified")
        if not isinstance(fact, str) or not fact.strip() or len(fact) > MAX_FACT_CHARS or "\n" in fact:
            raise ValueError(f"a knowledge fact must be one line of at most {MAX_FACT_CHARS} characters")
        if not isinstance(evidence, str) or not evidence.strip() or len(evidence) > MAX_FACT_CHARS:
            raise ValueError("a short confirmation source is required")
        fact = " ".join(fact.split())
        self._check_safe_text(fact + "\n" + evidence)

        name = FACT_PAGES[category]
        current = self.read(name)
        normalized = fact.casefold()
        for line in current.splitlines():
            stored = line.strip().removeprefix("- ").split(" [source:", 1)[0].strip()
            if stored.casefold() == normalized:
                return f"Knowledge already contains this fact in {name}; no duplicate was added."
        source_label = "user-stated" if source == "user_stated" else "verified by tool output"
        self.write(name, current.rstrip() + f"\n- {fact} [source: {source_label}]\n")
        return f"Saved a confirmed, reusable fact to {name}."

    @staticmethod
    def _check_safe_text(text: str) -> None:
        if any(pattern.search(text) for pattern in _SECRET_PATTERNS):
            raise ValueError("knowledge was not saved because it may contain a secret or credential")
        if any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS):
            raise ValueError("knowledge was not saved because it may contain sensitive personal information")
        if any(pattern.search(text) for pattern in _TRANSIENT_PATTERNS):
            raise ValueError("knowledge was not saved because it looks like temporary task state")

    @staticmethod
    def _terms(text: str) -> set[str]:
        return {term for term in re.findall(r"[a-z0-9]+", text.casefold()) if len(term) > 2 and term not in _STOP_WORDS}

    @staticmethod
    def _related(left: str, right: str) -> bool:
        return left == right or (min(len(left), len(right)) >= 4 and (left.startswith(right) or right.startswith(left)))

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
