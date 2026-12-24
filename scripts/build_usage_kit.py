#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build the small self-contained usage kit ZIP:

  AprilTag_ColorCal_Usage_Kit_2026-12-24.zip
    README.md            (= USAGE.md)
    AI_PROMPT.md
    VERSION.txt
    manifest/registry.json, colorcal_manifest.json, scene_tags.csv
    scripts/colorcal_sample.py, fit_color_correction.py, tag_detect_image.py, lookup.py, requirements.txt
    examples/tag/*, examples/colorcal/*
    verify/colorcal_selftest_summary.txt, fit_selftest_summary.txt

Also copies the ZIP to docs/downloads/ and to the external folder if it exists.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DOCS = BASE / "docs"
KIT_NAME = "AprilTag_ColorCal_Kit_2026-12-24"
ZIP_NAME = "AprilTag_ColorCal_Usage_Kit_2026-12-24.zip"
BUILD = BASE / "_kit_build" / KIT_NAME

FILES = [
    ("USAGE.md", "README.md"),
    ("AI_PROMPT.md", "AI_PROMPT.md"),
    ("manifest/registry.json", "manifest/registry.json"),
    ("manifest/colorcal_manifest.json", "manifest/colorcal_manifest.json"),
    ("manifest/print_compensation.json", "manifest/print_compensation.json"),
    ("manifest/scene_tags.csv", "manifest/scene_tags.csv"),
    ("scripts/print_compensation.py", "scripts/print_compensation.py"),
    ("scripts/colorcal_sample.py", "scripts/colorcal_sample.py"),
    ("scripts/fit_color_correction.py", "scripts/fit_color_correction.py"),
    ("scripts/tag_detect_image.py", "scripts/tag_detect_image.py"),
    ("scripts/lookup.py", "scripts/lookup.py"),
    ("scripts/requirements.txt", "scripts/requirements.txt"),
    ("verify/colorcal_selftest_summary.txt", "verify/colorcal_selftest_summary.txt"),
    ("verify/fit_selftest_summary.txt", "verify/fit_selftest_summary.txt"),
    ("verify/compensation_selftest_summary.txt", "verify/compensation_selftest_summary.txt"),
]


def main():
    if BUILD.exists():
        shutil.rmtree(BUILD)
    (BUILD / "examples").mkdir(parents=True)
    for src_rel, dst_rel in FILES:
        src = BASE / src_rel
        if not src.exists():
            raise SystemExit(f"missing {src}")
        dst = BUILD / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    for sub in ("tag", "colorcal", "compensation"):
        shutil.copytree(BASE / "examples" / sub, BUILD / "examples" / sub)
    version = """AprilTag + ColorCal Usage Kit
version : 2026-12-24
family  : tag36h11
repo    : https://github.com/Deeps-Touch/apriltag-print-pack
site    : https://deeps-touch.github.io/apriltag-print-pack/
readme  : README.md (= USAGE.md)
ai      : AI_PROMPT.md
note    : printed ColorCal boards are for relative colour consistency, not absolute colour accuracy.
"""
    (BUILD / "VERSION.txt").write_text(version, encoding="utf-8")

    out = BASE / ZIP_NAME
    if out.exists():
        out.unlink()
    files = sorted(p for p in BUILD.rglob("*") if p.is_file())
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, (Path(KIT_NAME) / p.relative_to(BUILD)).as_posix())

    DOCS.mkdir(exist_ok=True)
    (DOCS / "downloads").mkdir(exist_ok=True)
    shutil.copy2(out, DOCS / "downloads" / ZIP_NAME)
    ext = Path(r"E:\Blender All\工程\1224_AprilTag_Print_Pack")
    if ext.exists():
        shutil.copy2(out, ext / ZIP_NAME)
    print(f"{ZIP_NAME}: {out.stat().st_size} bytes, {len(files)} files")


if __name__ == "__main__":
    main()
