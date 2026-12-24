#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Detect AprilTags in a photo / video frame and map each ID to the manifest.

Usage:
  python scripts/tag_detect_image.py photo.jpg
  python scripts/tag_detect_image.py photo.jpg --out photo_tags.json --debug photo_debug.jpg

This script only does 2D detection + ID/name/size lookup.  Pose/scale estimation is
done downstream with the camera intrinsics and the black_mm of each detected ID.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from pupil_apriltags import Detector

import print_compensation as pc

BASE = Path(__file__).resolve().parent.parent
REGISTRY = BASE / "manifest" / "registry.json"
COLORCAL = BASE / "manifest" / "colorcal_manifest.json"


def build_maps():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    colorcal = json.loads(COLORCAL.read_text(encoding="utf-8"))
    tags = {int(t["tag_id"]): t for t in registry["tags"]}
    anchors = {}
    for b in colorcal["boards"]:
        for a in b["anchors"]:
            anchors[int(a["tag_id"])] = {"board_id": b["board_id"], "format": b["format"], "role": a["role"],
                                         "anchor_black_mm": float(b["anchor_black_mm"])}
    return tags, anchors


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Detect AprilTags in an image and resolve IDs via the manifest")
    ap.add_argument("image", help="photo / frame path")
    ap.add_argument("--out", default="", help="output JSON (default: <image>_tags.json)")
    ap.add_argument("--debug", default="", help="optional annotated image")
    ap.add_argument("--quad-decimate", type=float, default=1.0, help="pupil detector quad_decimate (default 1.0)")
    ap.add_argument("--compensation", default=None, help="print compensation JSON (default: manifest/print_compensation.json if present)")
    ap.add_argument("--no-compensation", action="store_true", help="ignore print compensation and use nominal sizes")
    args = ap.parse_args()

    if args.no_compensation:
        comp_cfg, comp_path = pc.identity_config(), None
    else:
        comp_cfg, comp_path = pc.load_config(args.compensation or None)
    comp_summary = pc.summary(comp_cfg, comp_path)

    img_path = Path(args.image)
    img = cv2.imdecode(np.fromfile(str(img_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"无法读取图片：{img_path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    tags_map, anchor_map = build_maps()

    detector = Detector(families="tag36h11", nthreads=4, quad_decimate=args.quad_decimate,
                        quad_sigma=0.0, refine_edges=1, decode_sharpening=0.25, debug=0)
    results = detector.detect(gray, estimate_tag_pose=False)
    vis = img.copy()
    records = []
    for r in results:
        tid = int(r.tag_id)
        corners = np.asarray(r.corners, dtype=np.float64).reshape(4, 2)
        center = corners.mean(axis=0)
        xs, ys = corners[:, 0], corners[:, 1]
        rec = {
            "tag_id": tid,
            "family": "tag36h11",
            "role": "unknown",
            "mapped": False,
            "center_px": [round(float(center[0]), 2), round(float(center[1]), 2)],
            "corners_px": [[round(float(x), 2), round(float(y), 2)] for x, y in corners],
            "bbox_px": [round(float(xs.min()), 2), round(float(ys.min()), 2), round(float(xs.max()), 2), round(float(ys.max()), 2)],
            "hamming": int(getattr(r, "hamming", 0)),
            "decision_margin": round(float(getattr(r, "decision_margin", 0.0)), 2),
            "black_mm": None,
            "nominal_black_mm": None,
            "black_w_mm": None,
            "black_h_mm": None,
            "quiet_mm": None,
            "nominal_quiet_mm": None,
            "scale_x": 1.0,
            "scale_y": 1.0,
            "compensation_applied": False,
            "compensation_source": "unknown",
            "code": None,
            "sub_code": None,
            "character": None,
            "call": None,
            "work": None,
            "board_id": None,
        }
        if tid in tags_map:
            t = tags_map[tid]
            dims = pc.effective_dims(t, comp_cfg)
            rec.update({
                "role": "scene",
                "mapped": True,
                "code": t["page_code"],
                "sub_code": t["sub_code"],
                "character": t["character"]["name"],
                "call": t["character"]["call"],
                "work": t["character"]["work"],
                # black_mm / quiet_mm are EFFECTIVE printed sizes (compensation applied if enabled).
                "black_mm": dims["black_mm"],
                "black_w_mm": dims["black_w_mm"],
                "black_h_mm": dims["black_h_mm"],
                "quiet_mm": dims["quiet_mm"],
                "nominal_black_mm": dims["nominal_black_mm"],
                "nominal_quiet_mm": dims["nominal_quiet_mm"],
                "scale_x": dims["scale_x"],
                "scale_y": dims["scale_y"],
                "compensation_applied": dims["compensation_applied"],
                "compensation_source": dims["source_level"],
                "anisotropic": dims["anisotropic"],
                "pdf_file": t["pdf_file"],
                "pdf_page": t["pdf_page"],
            })
            color = (0, 160, 0)
            # OpenCV text is ASCII-only; the full Chinese name is in the JSON output.
            label = f"ID {tid:03d}  {t['page_code']}"
        elif tid in anchor_map:
            a = anchor_map[tid]
            dims = pc.effective_for_nominal(a["anchor_black_mm"], 0.0, paper=a["format"], tag_id=tid, cfg=comp_cfg)
            rec.update({"role": "colorcal_anchor", "mapped": True, "board_id": a["board_id"],
                        "anchor_role": a["role"], "code": a["board_id"], "sub_code": a["board_id"],
                        "nominal_black_mm": dims["nominal_black_mm"], "black_mm": dims["black_mm"],
                        "black_w_mm": dims["black_w_mm"], "black_h_mm": dims["black_h_mm"],
                        "scale_x": dims["scale_x"], "scale_y": dims["scale_y"],
                        "compensation_applied": dims["compensation_applied"], "compensation_source": dims["source_level"]})
            color = (220, 120, 0)
            label = f"ID {tid} {a['board_id']} anchor"
        else:
            color = (0, 0, 220)
            label = f"ID {tid} (not in manifest)"
        records.append(rec)

        pts = corners.astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(vis, [pts], True, color, 2, cv2.LINE_AA)
        tx, ty = int(center[0]) - 60, max(18, int(center[1]) - 10)
        cv2.putText(vis, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(vis, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)

    records.sort(key=lambda x: x["tag_id"])
    scene_n = sum(1 for x in records if x["role"] == "scene")
    anchor_n = sum(1 for x in records if x["role"] == "colorcal_anchor")
    unknown_n = sum(1 for x in records if x["role"] == "unknown")
    payload = {
        "source_image": str(img_path),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "image_size_px": [int(img.shape[1]), int(img.shape[0])],
        "family": "tag36h11",
        "count": len(records), "scene_count": scene_n, "anchor_count": anchor_n, "unknown_count": unknown_n,
        "compensation": comp_summary,
        "notes": [
            "2D corners only; use black_mm (effective printed size) + camera intrinsics for pose/scale.",
            "black_mm = effective size after print compensation; nominal_black_mm keeps the design value.",
            "If print_compensation is enabled, black_mm already includes the batch scale (check compensation_applied / scale_x / scale_y).",
            "colorcal_anchor IDs (500-531) are for colour boards only; never add them to the scene coordinate table.",
            "For A3/A4 mixed scenes use each tag's own black_mm (nominal 200 / 140 / 40 mm).",
        ],
        "tags": records,
    }
    out_path = Path(args.out) if args.out else img_path.with_name(img_path.stem + "_tags.json")
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.debug:
        cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), 92])[1].tofile(str(args.debug))

    print(f"图片：{img_path}  ({img.shape[1]}×{img.shape[0]})")
    print(f"检测到 {len(records)} 个 tag36h11：场景 {scene_n} · 色板锚点 {anchor_n} · 未知 {unknown_n}")
    if comp_summary["enabled"]:
        print(f"打印补偿：已启用（{comp_path or 'built-in config'}）")
    else:
        print("打印补偿：未启用（按标称尺寸）")
    print("-" * 78)
    for x in records:
        if x["role"] == "scene":
            if x["compensation_applied"]:
                size_txt = f"黑边 {x['nominal_black_mm']:g} → {x['black_mm']:g} mm（×{x['scale_x']:.5f}）"
            else:
                size_txt = f"黑边 {x['black_mm']:g} mm"
            print(f"ID {x['tag_id']:03d}  {x['sub_code']:<12}  {x['character']}（{x['call']}）  {size_txt}  中心 ({x['center_px'][0]:.0f}, {x['center_px'][1]:.0f})")
        elif x["role"] == "colorcal_anchor":
            print(f"ID {x['tag_id']:03d}  {x['board_id']} 锚点 {x['anchor_role']}（色板用，不要录入场景坐标表）")
        else:
            print(f"ID {x['tag_id']:03d}  未登记（可能是误检、补印码或其它 family）")
    if anchor_n:
        print("\n注意：检测到色板锚点（500–531）。它们只用于色彩校准，不属于场景 Tag。")
    print(f"\n结果 JSON：{out_path}")
    if args.debug:
        print(f"调试图：{args.debug}")


if __name__ == "__main__":
    main()
