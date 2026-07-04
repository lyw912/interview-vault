from __future__ import annotations

from pathlib import Path


def read_secret_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig").strip()


def read_header_file(path: Path) -> dict[str, str]:
    headers: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition(":")
        if not separator:
            continue
        headers[key.strip().lstrip("\ufeff").lower()] = value.strip().lstrip("\ufeff")
    return headers
