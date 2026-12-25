"""Persistent, exact-scope approvals for actions the user chose to always allow."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path

from opensky.config import config_dir

MAX_ENTRIES = 500


def _action_fingerprint(name: str, args: dict, control: str | None, window: str | None, scene: str | None) -> str:
    action = {key: value for key, value in args.items() if key not in {"sensitive", "reason"}}
    encoded = json.dumps(
        {"action": name, "arguments": action, "control": control, "window": window, "scene": scene},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _scope_label(name: str, control: str | None, window: str | None, scene: str | None) -> str:
    parts = [f"exact {name} arguments"]
    if control:
        parts.append(f"on {control}")
    if window:
        parts.append(f'in "{window[:100]}"')
    if scene:
        parts.append("on the same screen")
    return " ".join(parts)


class PermissionAllowList:
    """Stores exact action signatures; changing the tool, args, control or window misses the grant."""

    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "allowed-actions.json"
        self._lock = threading.RLock()

    @staticmethod
    def scope(
        name: str,
        args: dict,
        control: str | None = None,
        window: str | None = None,
        scene: str | None = None,
    ) -> dict[str, str]:
        return {
            "type": name,
            "fingerprint": _action_fingerprint(name, args, control, window, scene),
            "scope": _scope_label(name, control, window, scene),
        }

    def _read(self) -> list[dict[str, str]]:
        if self.path.is_symlink():
            raise ValueError(f"permission allow list must not be a symlink: {self.path}")
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError(f"permission allow list is unreadable: {self.path}") from error
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("allowed"), list):
            raise ValueError(f"permission allow list has an unsupported format: {self.path}")
        entries = data["allowed"]
        if len(entries) > MAX_ENTRIES:
            raise ValueError(f"permission allow list has more than {MAX_ENTRIES} entries")
        valid = []
        for entry in entries:
            if (isinstance(entry, dict) and isinstance(entry.get("type"), str) and
                    isinstance(entry.get("fingerprint"), str) and
                    len(entry["fingerprint"]) == 64 and
                    all(character in "0123456789abcdef" for character in entry["fingerprint"]) and
                    isinstance(entry.get("scope"), str)):
                valid.append({"type": entry["type"], "fingerprint": entry["fingerprint"], "scope": entry["scope"]})
            else:
                raise ValueError(f"permission allow list contains an invalid entry: {self.path}")
        return valid

    def allows(self, scope: dict[str, str]) -> bool:
        with self._lock:
            try:
                return any(entry["fingerprint"] == scope["fingerprint"] for entry in self._read())
            except (OSError, ValueError):
                return False  # an unreadable list never grants an action

    def add(self, scope: dict[str, str]) -> bool:
        if set(scope) != {"type", "fingerprint", "scope"} or len(scope.get("fingerprint", "")) != 64:
            raise ValueError("invalid permission scope")
        with self._lock:
            entries = self._read()
            if any(entry["fingerprint"] == scope["fingerprint"] for entry in entries):
                return False
            if len(entries) >= MAX_ENTRIES:
                raise ValueError(f"permission allow list is limited to {MAX_ENTRIES} entries")
            entries.append(dict(scope))
            self._write(entries)
            return True

    def context(self) -> str:
        with self._lock:
            try:
                entries = self._read()
            except (OSError, ValueError):
                return "Persistent allow list is unreadable; no saved permissions apply."
        if not entries:
            return "No persistent action permissions are saved."
        return "\n".join(
            f"- {entry['type']}: {entry['scope']} (exact-scope match only)"
            for entry in entries
        )

    def _write(self, entries: list[dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        payload = json.dumps({"version": 1, "allowed": entries}, indent=2, ensure_ascii=False) + "\n"
        fd, name = tempfile.mkstemp(prefix=".allowed-actions-", dir=self.path.parent)
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            try:
                os.unlink(name)
            except FileNotFoundError:
                pass
