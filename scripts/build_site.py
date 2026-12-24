#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build the GitHub Pages site under docs/.

- renders every printable sheet as a one-page PDF: docs/sheets/<code>.pdf
- renders a thumbnail: docs/thumbs/<code>.png
- copies the four complete PDFs + full pack zip into docs/pdf and docs/downloads
- writes docs/data/sheets.js (window.APRILTAG_DATA = {...})
- docs/index.html / app.js / styles.css live next to it and consume that data
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import fitz

import generate_print_pack as gp
import build_guide_page

BASE = Path(__file__).resolve().parent.parent
DOCS = BASE / "docs"
for d in ("sheets", "thumbs", "pdf", "downloads", "data"):
    (DOCS / d).mkdir(parents=True, exist_ok=True)

FULL_PDF_FILES = [
    "01_A3_BW_Tags_30p.pdf",
    "02_A4_BW_Tags_52p.pdf",
    "03_A3_ColorCal_3p.pdf",
    "04_A4_ColorCal_5p.pdf",
    "00_Print_Shop_Instructions.pdf",
]
FULL_ZIP_NAME = "AprilTag_Print_Pack_2026-12-24.zip"


def code_variants(code: str) -> List[str]:
    out = set()
    low = code.lower()
    out.add(low)
    out.add(low.replace("-", ""))
    out.add(low.replace("-", " "))
    # remove leading zeros inside numeric groups, including S01 -> S1
    parts = []
    for p in re.split(r"[-]", code):
        q = re.sub(r"([A-Za-z])0+(\d+)", r"\1\2", p)
        if q.isdigit():
            q = str(int(q))
        parts.append(q.lower())
    out.add("-".join(parts))
    out.add("".join(parts))
    out.add(" ".join(parts))
    # also page-code variants for sub-codes
    if low.startswith("a4-s"):
        out.add("-".join(parts[:2]))
        out.add("".join(parts[:2]))
        out.add(" ".join(parts[:2]))
    return sorted(out)


def build_item_bw(page: Dict, pdf_rel: str, thumb_rel: str) -> Dict:
    ch = page["character"]
    code = page["code"]
    cut = page["layout"] == "cut12"
    kind = "bw_cut" if cut else "bw_single"
    if cut:
        subs = [f"{code}-{i + 1:02d}" for i in range(len(page["tag_ids"]))]
        id_label = f"12 枚 · ID {page['tag_ids'][0]:03d}–{page['tag_ids'][-1]:03d}"
        desc = "12 枚可裁剪小码 · 每枚 40 mm"
        search_bits = ["黑白", "单色", "小码", "拼版", "可裁剪", "12枚", "a4", "cut", "small"] + subs
    else:
        subs = []
        id_label = f"ID {page['tag_ids'][0]:03d}"
        desc = f"一页一码 · 黑边 {page['black_mm']:g} mm"
        search_bits = ["黑白", "单色", "单码", page["paper"] if "paper" in page else ("A3" if page["group"] == "A3单码" else "A4")]
    variants = code_variants(code)
    sub_parts = []
    for s in subs:
        variants += code_variants(s)
        for part in s.lower().split("-"):
            sub_parts.append(part)
            if part.isdigit():
                sub_parts.append(str(int(part)))
            elif re.fullmatch(r"s\d+", part):
                sub_parts.append("s" + str(int(part[1:])))
    id_bits = []
    for tid in page["tag_ids"]:
        id_bits += [f"{tid:03d}", f"#{tid}", f"id{tid}", f"id {tid}", f"id{tid:03d}"]
    bits = [
        code, code.lower(), ch["name"], ch["call"], ch["work"], *ch["aliases"],
        *gp.WORK_ALIASES.get(ch["work"], []), *variants, *sub_parts, *id_bits, *search_bits,
        "黑白" if not cut else "黑白 拼版", "A3" if page["group"] == "A3单码" else "A4",
    ]
    return {
        "uid": f"bw-{code}",
        "kind": kind,
        "paper": "A3" if page["group"] == "A3单码" else "A4",
        "code": code,
        "title": ch["name"],
        "subtitle": ch["call"],
        "work": ch["work"],
        "aliases": ch["aliases"],
        "categoryLabel": "黑白小码拼版" if cut else "黑白单码",
        "desc": desc,
        "idLabel": id_label,
        "tagIds": page["tag_ids"],
        "subCodes": subs,
        "pdf": pdf_rel,
        "thumb": thumb_rel,
        "fullPdf": page["pdf_file"],
        "fullPage": page["pdf_page"],
        "pageOrder": page["pdf_page"],
        "sortKey": f"{'0' if page['group'] == 'A3单码' else '1'}-{page['pdf_page']:03d}",
        "search": " ".join(bits).lower(),
    }


def build_item_color(board: Dict, pdf_rel: str, thumb_rel: str) -> Dict:
    code = board["board_id"]
    anchor_ids = [a["tag_id"] for a in board["anchors"]]
    paper = board["format"]
    variants = code_variants(code)
    id_bits = []
    for tid in anchor_ids:
        id_bits += [str(tid), f"#{tid}", f"id{tid}"]
    bits = [
        code, board["title"], board["subtitle"], board["kind"], "彩色", "色板", "校准", "colorcal",
        "24色", "灰阶", "饱和色", "锚点", "color", "calibration", paper, *variants, *id_bits,
    ]
    return {
        "uid": f"color-{code}",
        "kind": "color",
        "paper": paper,
        "code": code,
        "title": board["title"],
        "subtitle": "主色板" if paper == "A3" else "便携色板",
        "work": "24 色 + 12 灰阶 + 6 饱和色 · AprilTag 锚点自动识别",
        "aliases": [],
        "categoryLabel": "彩色校准板",
        "desc": "ColorCal 自动识别色板 · 4 锚点",
        "idLabel": f"锚点 {anchor_ids[0]}–{anchor_ids[-1]}",
        "tagIds": anchor_ids,
        "subCodes": [],
        "pdf": pdf_rel,
        "thumb": thumb_rel,
        "fullPdf": board["page_file"],
        "fullPage": board["page_no"],
        "pageOrder": board["page_no"],
        "sortKey": f"2-{0 if paper == 'A3' else 1}-{board['page_no']:03d}",
        "search": " ".join(bits).lower(),
    }


def write_one_page_pdf(page: Dict, path: Path):
    if page["group"] == "A3单码":
        c = gp._new_canvas(path, 297.0, 420.0, f"{page['code']} AprilTag 36h11")
        pg = gp.Page(c, 297.0, 420.0)
        gp.draw_a3_single(pg, page, total_pages=30)
    else:
        c = gp._new_canvas(path, 210.0, 297.0, f"{page['code']} AprilTag 36h11")
        pg = gp.Page(c, 210.0, 297.0)
        if page["layout"] == "single":
            gp.draw_a4_single(pg, page)
        else:
            gp.draw_a4_cut12(pg, page)
    c.showPage()
    c.save()


def write_one_color_pdf(board: Dict, path: Path):
    w, h = (297.0, 420.0) if board["format"] == "A3" else (210.0, 297.0)
    c = gp._new_canvas(path, w, h, f"{board['board_id']} ColorCal")
    pg = gp.Page(c, w, h)
    gp.draw_color_board(pg, board)
    c.showPage()
    c.save()


def make_thumb(pdf_path: Path, png_path: Path, color: bool):
    doc = fitz.open(str(pdf_path))
    page = doc[0]
    pix = page.get_pixmap(dpi=68, colorspace=(fitz.csRGB if color else fitz.csGRAY), alpha=False)
    pix.save(str(png_path))
    doc.close()


def main():
    pages, _tags = gp.build_pages_and_tags()
    boards = gp.build_color_boards()
    items: List[Dict] = []

    for page in pages:
        code = page["code"]
        pdf_path = DOCS / "sheets" / f"{code}.pdf"
        thumb_path = DOCS / "thumbs" / f"{code}.png"
        write_one_page_pdf(page, pdf_path)
        make_thumb(pdf_path, thumb_path, color=False)
        items.append(build_item_bw(page, f"sheets/{code}.pdf", f"thumbs/{code}.png"))

    for board in boards:
        code = board["board_id"]
        pdf_path = DOCS / "sheets" / f"{code}.pdf"
        thumb_path = DOCS / "thumbs" / f"{code}.png"
        write_one_color_pdf(board, pdf_path)
        make_thumb(pdf_path, thumb_path, color=True)
        items.append(build_item_color(board, f"sheets/{code}.pdf", f"thumbs/{code}.png"))

    for it in items:
        it["kb"] = round((DOCS / it["pdf"]).stat().st_size / 1024.0, 1)
    items.sort(key=lambda x: x["sortKey"])
    for i, it in enumerate(items, 1):
        it["n"] = i

    for fn in FULL_PDF_FILES:
        shutil.copy2(BASE / fn, DOCS / "pdf" / fn)
    zip_src = BASE / FULL_ZIP_NAME
    if not zip_src.exists():
        raise SystemExit(f"missing full pack zip: {zip_src}")
    shutil.copy2(zip_src, DOCS / "downloads" / FULL_ZIP_NAME)

    counts = {
        "total": len(items),
        "A3": sum(1 for x in items if x["paper"] == "A3"),
        "A4": sum(1 for x in items if x["paper"] == "A4"),
        "bw_single": sum(1 for x in items if x["kind"] == "bw_single"),
        "bw_cut": sum(1 for x in items if x["kind"] == "bw_cut"),
        "color": sum(1 for x in items if x["kind"] == "color"),
        "sceneTags": 192,
        "anchorTags": 32,
    }
    data = {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "family": "tag36h11",
        "counts": counts,
        "fullPdfs": [
            {"file": fn, "url": f"pdf/{fn}"} for fn in FULL_PDF_FILES
        ],
        "fullZip": f"downloads/{FULL_ZIP_NAME}",
        "items": items,
    }
    (DOCS / "data" / "sheets.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (DOCS / "data" / "sheets.js").write_text("window.APRILTAG_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False))
    print(f"sheets={len(list((DOCS/'sheets').glob('*.pdf')))} thumbs={len(list((DOCS/'thumbs').glob('*.png')))}")
    print(f"data.js={(DOCS/'data'/'sheets.js').stat().st_size} bytes")
    build_guide_page.main()


if __name__ == "__main__":
    main()
