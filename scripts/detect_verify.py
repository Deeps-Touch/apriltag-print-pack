#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Render every PDF page, decode all AprilTags with TWO independent detectors
(pupil-apriltags = official AprilTag 3 C library, and OpenCV ArUco/AprilTag),
and compare against the manifest.

Outputs:
  verify/verification_report.json
  verify/verification_summary.txt
  updates manifest/AprilTag_Manifest.xlsx  ->  sheet "校验报告"
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import fitz  # PyMuPDF
import numpy as np
from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from pupil_apriltags import Detector

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "manifest"
VERIFY = BASE / "verify"
VERIFY.mkdir(exist_ok=True)
XLSX = MANIFEST / "AprilTag_Manifest.xlsx"

SCENE_FILES = {
    "01_A3_BW_Tags_30p.pdf": {"dpi": 100, "kind": "A3 黑白单码"},
    "02_A4_BW_Tags_52p.pdf": {"dpi": 140, "kind": "A4 黑白（单码 + 小码拼版）"},
}
COLOR_FILES = {
    "03_A3_ColorCal_3p.pdf": {"dpi": 150, "kind": "A3 彩色校准板"},
    "04_A4_ColorCal_5p.pdf": {"dpi": 180, "kind": "A4 便携色板"},
}


def render_gray(pdf_path: Path, page_index: int, dpi: int) -> Tuple[np.ndarray, Tuple[float, float]]:
    doc = fitz.open(str(pdf_path))
    page = doc[page_index]
    w_mm = page.rect.width / 72.0 * 25.4
    h_mm = page.rect.height / 72.0 * 25.4
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()
    doc.close()
    return arr, (round(w_mm, 2), round(h_mm, 2))


def make_detectors():
    pt = Detector(families="tag36h11", nthreads=4, quad_decimate=1.0, quad_sigma=0.0,
                  refine_edges=1, decode_sharpening=0.25, debug=0)
    cv_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    cv_det = cv2.aruco.ArucoDetector(cv_dict)
    return pt, cv_det


def decode_both(img: np.ndarray, pt, cv_det) -> Tuple[List[int], List[int], float]:
    t0 = time.time()
    pres = pt.detect(img, estimate_tag_pose=False)
    p_ids = sorted(int(r.tag_id) for r in pres)
    _corners, ids, _rejected = cv_det.detectMarkers(img)
    c_ids = sorted(int(x) for x in np.asarray(ids).ravel().tolist()) if ids is not None else []
    return p_ids, c_ids, (time.time() - t0) * 1000.0


def main():
    registry = json.loads((MANIFEST / "registry.json").read_text(encoding="utf-8"))
    color_manifest = json.loads((MANIFEST / "colorcal_manifest.json").read_text(encoding="utf-8"))
    pt, cv_det = make_detectors()

    # ---- expected pages ----
    tasks = []
    pages_a3 = [p for p in registry["pages"] if p["group"] == "A3单码"]
    pages_a4 = [p for p in registry["pages"] if p["group"] in ("A4单码", "A4小码")]
    pages_a4.sort(key=lambda p: p["pdf_page"])
    for p in pages_a3:
        tasks.append({
            "file": "01_A3_BW_Tags_30p.pdf", "page_index": p["pdf_page"] - 1, "page_no": p["pdf_page"],
            "kind": "A3 黑白单码", "label": p["code"], "expected": p["tag_ids"],
            "expected_size": [297.0, 420.0], "dpi": 100,
        })
    for p in pages_a4:
        tasks.append({
            "file": "02_A4_BW_Tags_52p.pdf", "page_index": p["pdf_page"] - 1, "page_no": p["pdf_page"],
            "kind": "A4 黑白单码" if p["layout"] == "single" else "A4 小码拼版", "label": p["code"],
            "expected": p["tag_ids"], "expected_size": [210.0, 297.0], "dpi": 140,
        })
    for b in color_manifest["boards"]:
        tasks.append({
            "file": b["page_file"], "page_index": b["page_no"] - 1, "page_no": b["page_no"],
            "kind": "A3 彩色校准板" if b["format"] == "A3" else "A4 便携色板",
            "label": b["board_id"], "expected": [a["tag_id"] for a in b["anchors"]],
            "expected_size": b["page_size_mm"], "dpi": 150 if b["format"] == "A3" else 180,
        })

    # open docs once for speed
    docs = {}
    for fn in ["01_A3_BW_Tags_30p.pdf", "02_A4_BW_Tags_52p.pdf", "03_A3_ColorCal_3p.pdf", "04_A4_ColorCal_5p.pdf"]:
        docs[fn] = fitz.open(str(BASE / fn))

    rows = []
    for i, t in enumerate(tasks, 1):
        pdf = BASE / t["file"]
        page = docs[t["file"]][t["page_index"]]
        w_mm = round(page.rect.width / 72.0 * 25.4, 2)
        h_mm = round(page.rect.height / 72.0 * 25.4, 2)
        pix = page.get_pixmap(dpi=t["dpi"], colorspace=fitz.csGRAY, alpha=False)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()
        p_ids, c_ids, ms = decode_both(img, pt, cv_det)
        exp = sorted(t["expected"])
        p_ok = p_ids == exp
        c_ok = c_ids == exp
        size_ok = abs(w_mm - t["expected_size"][0]) <= 0.05 and abs(h_mm - t["expected_size"][1]) <= 0.05
        rows.append({
            "index": i, "file": t["file"], "page_no": t["page_no"], "label": t["label"], "kind": t["kind"],
            "dpi": t["dpi"], "expected_ids": exp, "pupil_ids": p_ids, "opencv_ids": c_ids,
            "pupil_ok": p_ok, "opencv_ok": c_ok, "size_mm": [w_mm, h_mm],
            "expected_size_mm": t["expected_size"], "size_ok": size_ok,
            "passed": bool(p_ok and c_ok and size_ok), "decode_ms": round(ms, 1),
        })
        flag = "OK " if rows[-1]["passed"] else "FAIL"
        print(f"[{i:02d}/{len(tasks)}] {flag} {t['file']} p{t['page_no']:02d} {t['label']}: "
              f"pupil={p_ids} opencv={c_ids} size={w_mm}x{h_mm} ({ms:.0f} ms)")

    for d in docs.values():
        d.close()

    # ---- consistency checks outside the PDFs ----
    scene_ids = sorted(t["tag_id"] for t in registry["tags"])
    anchor_ids = sorted(a for b in color_manifest["boards"] for a in [x["tag_id"] for x in b["anchors"]])
    scene_dupes = sorted({x for x in scene_ids if scene_ids.count(x) > 1})
    anchor_dupes = sorted({x for x in anchor_ids if anchor_ids.count(x) > 1})
    overlap = sorted(set(scene_ids) & set(anchor_ids))

    scene_checks = {
        "scene_tag_count": len(scene_ids),
        "scene_unique": len(set(scene_ids)),
        "scene_range": [min(scene_ids), max(scene_ids)],
        "scene_contiguous": scene_ids == list(range(192)),
        "scene_dupes": scene_dupes,
        "anchor_tag_count": len(anchor_ids),
        "anchor_unique": len(set(anchor_ids)),
        "anchor_range": [min(anchor_ids), max(anchor_ids)] if anchor_ids else [],
        "anchor_dupes": anchor_dupes,
        "scene_anchor_overlap": overlap,
        "character_count": len({p["character"]["name"] for p in registry["pages"]}),
    }

    total_expected = sum(len(r["expected_ids"]) for r in rows)
    total_decoded_pupil = sum(len(r["pupil_ids"]) for r in rows)
    total_decoded_opencv = sum(len(r["opencv_ids"]) for r in rows)
    all_passed = all(r["passed"] for r in rows) and not scene_dupes and not anchor_dupes and not overlap and scene_checks["scene_contiguous"]

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "all_passed": bool(all_passed),
        "summary": {
            "pdf_files": 4, "pages": len(rows), "expected_tag_detections": total_expected,
            "pupil_decoded": total_decoded_pupil, "opencv_decoded": total_decoded_opencv,
            "passed_pages": sum(1 for r in rows if r["passed"]), "failed_pages": sum(1 for r in rows if not r["passed"]),
            "detectors": ["pupil-apriltags (official AprilTag 3)", "OpenCV aruco (DICT_APRILTAG_36h11)"],
        },
        "registry_checks": scene_checks,
        "pages": rows,
    }
    (VERIFY / "verification_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = []
    lines.append("AprilTag 打印包 · PDF 渲染解码校验")
    lines.append(f"时间：{report['generated_at']}")
    lines.append(f"总体结果：{'全部通过' if all_passed else '存在失败项'}（{report['summary']['passed_pages']} / {len(rows)} 页）")
    lines.append(f"PDF：{report['summary']['pdf_files']} 个；打印页：{len(rows)}；应检出 Tag 次数：{total_expected}")
    lines.append(f"pupil-apriltags 解码：{total_decoded_pupil}；OpenCV 解码：{total_decoded_opencv}")
    lines.append(f"场景 Tag：{scene_checks['scene_tag_count']} 个，唯一 {scene_checks['scene_unique']}，范围 {scene_checks['scene_range']}，连续：{scene_checks['scene_contiguous']}")
    lines.append(f"色板锚点：{scene_checks['anchor_tag_count']} 个，唯一 {scene_checks['anchor_unique']}，范围 {scene_checks['anchor_range']}")
    lines.append(f"角色数：{scene_checks['character_count']}；重号：场景 {scene_dupes or '无'}，锚点 {anchor_dupes or '无'}，交叉 {overlap or '无'}")
    failed = [r for r in rows if not r["passed"]]
    if failed:
        lines.append("失败页：")
        for r in failed:
            lines.append(f"  - {r['file']} p{r['page_no']} {r['label']} expected={r['expected_ids']} pupil={r['pupil_ids']} opencv={r['opencv_ids']} size_ok={r['size_ok']}")
    else:
        lines.append("失败页：无")
        lines.append("说明：每一页均用两种独立解码器逐页渲染验证；ID 集合与预期完全一致，PDF 页面物理尺寸误差 ≤ 0.05 mm。")
    (VERIFY / "verification_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---- update XLSX ----
    if XLSX.exists():
        wb = load_workbook(XLSX)
        ws = wb["校验报告"]
        for rng in list(ws.merged_cells.ranges):
            ws.unmerge_cells(str(rng))
        for row in ws.iter_rows(min_row=3, max_row=ws.max_row, min_col=1, max_col=11):
            for cell in row:
                if not isinstance(cell, MergedCell):
                    cell.value = None
        FONT_CN = "Microsoft YaHei"
        title_font = Font(name=FONT_CN, size=16, bold=True, color="111111")
        body_font = Font(name=FONT_CN, size=9, color="222222")
        small_font = Font(name=FONT_CN, size=8.5, color="555555")
        header_font = Font(name=FONT_CN, size=9, bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="111111")
        ok_fill = PatternFill("solid", fgColor="E8F5E9")
        fail_fill = PatternFill("solid", fgColor="FFEBEE")
        thin = Side(style="thin", color="D0D0D0")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        ws["A1"] = "PDF 渲染解码校验（双解码器：pupil-apriltags + OpenCV）"
        ws["A1"].font = title_font
        ws.merge_cells("A1:K1")
        ws["A2"] = (f"{'全部通过' if all_passed else '存在失败项'}：{report['summary']['passed_pages']} / {len(rows)} 页；"
                    f"应检出 {total_expected} 次，pupil 解码 {total_decoded_pupil} 次，OpenCV 解码 {total_decoded_opencv} 次；"
                    f"场景 {scene_checks['scene_unique']} 个唯一 ID，锚点 {scene_checks['anchor_unique']} 个唯一 ID。")
        ws["A2"].font = small_font
        ws.merge_cells("A2:K2")
        headers = ["序号", "PDF 文件", "页码", "纸页 / 板号", "内容", "DPI", "期望 ID", "pupil 解码", "OpenCV 解码", "页面尺寸 mm", "结果"]
        for j, h in enumerate(headers, 1):
            c = ws.cell(row=4, column=j, value=h)
            c.font = header_font
            c.fill = header_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws.row_dimensions[4].height = 28
        for k, r in enumerate(rows, 5):
            vals = [r["index"], r["file"], r["page_no"], r["label"], r["kind"], r["dpi"],
                    ", ".join(str(x) for x in r["expected_ids"]),
                    ", ".join(str(x) for x in r["pupil_ids"]),
                    ", ".join(str(x) for x in r["opencv_ids"]),
                    f"{r['size_mm'][0]} × {r['size_mm'][1]}", "通过" if r["passed"] else "失败"]
            for j, v in enumerate(vals, 1):
                c = ws.cell(row=k, column=j, value=v)
                c.font = body_font
                c.border = border
                c.alignment = Alignment(vertical="center", wrap_text=(j in (2, 5, 7, 8, 9, 10)))
                if j == 11:
                    c.fill = ok_fill if r["passed"] else fail_fill
        ws.column_dimensions["A"].width = 6
        ws.column_dimensions["B"].width = 29
        ws.column_dimensions["C"].width = 6
        ws.column_dimensions["D"].width = 14
        ws.column_dimensions["E"].width = 24
        ws.column_dimensions["F"].width = 6
        ws.column_dimensions["G"].width = 20
        ws.column_dimensions["H"].width = 20
        ws.column_dimensions["I"].width = 20
        ws.column_dimensions["J"].width = 14
        ws.column_dimensions["K"].width = 8
        ws.freeze_panes = "A5"
        ws.auto_filter.ref = f"A4:K{4 + len(rows)}"
        wb.save(XLSX)

    print("\n" + "\n".join(lines))
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
