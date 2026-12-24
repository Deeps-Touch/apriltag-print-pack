#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the downloadable full pack ZIP (excludes docs/ site assets and temp logs)."""

from __future__ import annotations

import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "AprilTag_Print_Pack_2026-12-24.zip"

ROOT_FILES = [
    "README.md",
    "USAGE.md",
    "AI_PROMPT.md",
    "00_Print_Shop_Instructions.pdf",
    "01_A3_BW_Tags_30p.pdf",
    "02_A4_BW_Tags_52p.pdf",
    "03_A3_ColorCal_3p.pdf",
    "04_A4_ColorCal_5p.pdf",
    "AprilTag_ColorCal_Usage_Kit_2026-12-24.zip",
]
DIRS = ["manifest", "scripts", "verify", "preview", "examples"]
EXCLUDE_NAMES = {"run_log.txt"}
EXCLUDE_PREFIXES = ("site_test_",)


def wanted(p: Path) -> bool:
    if not p.is_file():
        return False
    if p == OUT or "__pycache__" in p.parts:
        return False
    if p.name in EXCLUDE_NAMES or p.name.startswith(EXCLUDE_PREFIXES):
        return False
    if p.suffix.lower() in {".zip", ".log", ".pyc"}:
        return False
    return True


def main():
    files = []
    for name in ROOT_FILES:
        p = BASE / name
        if not p.exists():
            raise SystemExit(f"missing required file: {p}")
        files.append(p)
    for d in DIRS:
        for p in sorted((BASE / d).rglob("*")):
            if wanted(p):
                files.append(p)

    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            # Keep the pack self-contained at the ZIP root (not nested under a folder).
            z.write(p, p.relative_to(BASE).as_posix())
    print(f"{OUT.name}: {OUT.stat().st_size} bytes, {len(files)} files")


if __name__ == "__main__":
    main()
