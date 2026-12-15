"""Immutable, content-addressed multi-module Python source genomes."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re

MAX_FILES = 32
MAX_SOURCE = 128 * 1024
MAX_FILE = 64 * 1024
MAX_WIRE = 1024 * 1024
MODULE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

@dataclass(frozen=True, slots=True)
class Genome:
    files: tuple[tuple[str, str], ...]

    def __post_init__(self):
        if type(self.files) is not tuple or not 1 <= len(self.files) <= MAX_FILES:
            raise ValueError("invalid source bundle")
        names = set()
        total = 0
        for item in self.files:
            if type(item) is not tuple or len(item) != 2:
                raise ValueError("invalid source entry")
            path, source = item
            if type(path) is not str or len(path) > 160 or not path.endswith(".py"):
                raise ValueError("invalid Python module path")
            if not all(MODULE.fullmatch(part) for part in path[:-3].split("/")):
                raise ValueError("invalid Python module path")
            if path in names:
                raise ValueError("duplicate module")
            if type(source) is not str or not source or "\x00" in source:
                raise ValueError("invalid source")
            size = len(source.encode("utf-8"))
            if size > MAX_FILE:
                raise ValueError("module too large")
            total += size
            names.add(path)
        if "agent.py" not in names or total > MAX_SOURCE:
            raise ValueError("agent.py required; source budget exceeded")
        if tuple(sorted(self.files)) != self.files:
            raise ValueError("genome entries must be canonical")

    @classmethod
    def from_data(cls, data: object) -> Genome:
        if type(data) is not dict or not 1 <= len(data) <= MAX_FILES:
            raise ValueError("expected module-to-source mapping")
        if any(type(key) is not str for key in data):
            raise ValueError("invalid module key")
        return cls(tuple(sorted(data.items())))

    def data(self) -> dict[str, str]:
        return dict(self.files)

    @property
    def canonical(self) -> str:
        return json.dumps(self.data(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.canonical.encode()).hexdigest()

    @property
    def byte_size(self) -> int:
        return sum(len(s.encode()) for _, s in self.files)
