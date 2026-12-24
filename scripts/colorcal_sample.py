#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auto-detect a printed ColorCal board (4 AprilTag anchors), perspective-rectify it,
and sample every colour / gray / saturated patch.

Usage:
  python scripts/colorcal_sample.py photo.jpg
  python scripts/colorcal_sample.py photo.jpg --out my_colors.json --debug my_debug.jpg

The 4 anchor IDs determine WHICH board it is (CC-A3-01 ... CC-A4-05) and its orientation.
Sampling uses the central 50% x 50% of each patch and takes the per-channel median.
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

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "manifest" / "colorcal_manifest.json"


def rgb_to_lab(rgb):
    arr = np.array([[[int(rgb[0]), int(rgb[1]), int(rgb[2])]]], dtype=np.uint8)
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)[0, 0].astype(np.float64)
    return [round(float(lab[0] * 100.0 / 255.0), 2), round(float(lab[1] - 128.0), 2), round(float(lab[2] - 128.0), 2)]


def delta_e_76(lab1, lab2):
    return round(float(np.linalg.norm(np.array(lab1) - np.array(lab2))), 2)


def process_board(img_bgr, found, board, sample_fraction, debug=None, scale_px_per_mm=4.0):
    anchor_ids = [a["tag_id"] for a in board["anchors"]]
    if not all(tid in found for tid in anchor_ids):
        return None
    # Output image coordinates are (mm * scale_px_per_mm), so build the homography
    # from scaled board coordinates to source-image pixels.
    src_for_warp = np.float32([a["center_mm"] for a in board["anchors"]]) * scale_px_per_mm
    dst_px = np.float32([found[a["tag_id"]]["center"] for a in board["anchors"]])
    # cv2.warpPerspective applies M forward (source pixels -> output pixels).
    H_px_to_mm = cv2.getPerspectiveTransform(dst_px, src_for_warp)
    W, H = board["page_size_mm"]
    out_w, out_h = int(round(W * scale_px_per_mm)), int(round(H * scale_px_per_mm))
    warped = cv2.warpPerspective(img_bgr, H_px_to_mm, (out_w, out_h), flags=cv2.INTER_LINEAR)

    patch_results = []
    for p in board["patches"]:
        cx, cy = p["center_mm"]
        pw, ph = p["size_mm"]
        half_w = max(1.0, pw * sample_fraction / 2.0)
        half_h = max(1.0, ph * sample_fraction / 2.0)
        x0 = int(round((cx - half_w) * scale_px_per_mm))
        x1 = int(round((cx + half_w) * scale_px_per_mm))
        y0 = int(round((cy - half_h) * scale_px_per_mm))
        y1 = int(round((cy + half_h) * scale_px_per_mm))
        roi = warped[max(0, y0):min(out_h, y1), max(0, x0):min(out_w, x1)]
        med_bgr = np.median(roi.reshape(-1, 3), axis=0)
        mr, mg, mb = [int(round(v)) for v in (med_bgr[2], med_bgr[1], med_bgr[0])]
        nominal_lab = rgb_to_lab(p["rgb"])
        measured_lab = rgb_to_lab((mr, mg, mb))
        patch_results.append({
            "code": p["code"], "name": p["name"], "name_en": p["name_en"], "group": p["group"],
            "nominal_rgb": p["rgb"], "measured_rgb": [mr, mg, mb],
            "nominal_hex": p["hex"], "measured_hex": "#%02X%02X%02X" % (mr, mg, mb),
            "nominal_lab": nominal_lab, "measured_lab": measured_lab,
            "delta_e76": delta_e_76(nominal_lab, measured_lab),
            "center_mm": p["center_mm"], "size_mm": p["size_mm"],
        })

    if debug is not None:
        vis = warped.copy()
        for a in board["anchors"]:
            cx, cy = [int(round(v * scale_px_per_mm)) for v in a["center_mm"]]
            cv2.drawMarker(vis, (cx, cy), (0, 255, 0), cv2.MARKER_CROSS, 28, 2)
            cv2.putText(vis, f"anchor {a['tag_id']}", (cx - 50, max(20, cy - 18)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 110, 0), 1, cv2.LINE_AA)
        for pr in patch_results:
            cx, cy = [int(round(v * scale_px_per_mm)) for v in pr["center_mm"]]
            pw, ph = pr["size_mm"]
            x0 = int(round((pr["center_mm"][0] - pw * sample_fraction / 2.0) * scale_px_per_mm))
            y0 = int(round((pr["center_mm"][1] - ph * sample_fraction / 2.0) * scale_px_per_mm))
            x1 = int(round((pr["center_mm"][0] + pw * sample_fraction / 2.0) * scale_px_per_mm))
            y1 = int(round((pr["center_mm"][1] + ph * sample_fraction / 2.0) * scale_px_per_mm))
            cv2.rectangle(vis, (x0, y0), (x1, y1), (0, 0, 0), 2)
            cv2.rectangle(vis, (x0 + 2, y0 + 2), (x1 - 2, y1 - 2), (255, 255, 255), 1)
            cv2.putText(vis, pr["code"], (x0 + 4, max(15, y0 - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.48, (0, 0, 0), 2, cv2.LINE_AA)
            cv2.putText(vis, pr["code"], (x0 + 4, max(15, y0 - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.48, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imwrite(str(debug), vis)

    return {
        "board_id": board["board_id"], "format": board["format"], "kind": board["kind"],
        "anchor_ids": anchor_ids,
        "detected_anchors": {str(a["tag_id"]): [round(float(v), 2) for v in found[a["tag_id"]]["center"]] for a in board["anchors"]},
        "note": "detected_anchors are pixel centres in the input image; patches are sampled in rectified mm coordinates",
        "patches": patch_results,
    }


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="自动识别并采样 ColorCal 色板")
    ap.add_argument("image", help="色板照片路径（jpg/png）")
    ap.add_argument("--out", default="", help="输出 JSON 路径（默认 <图片名>_colorcal.json）")
    ap.add_argument("--debug", default="", help="可选：输出带采样框的校正图")
    ap.add_argument("--sample-fraction", type=float, default=0.50, help="每个色块中心采样比例（默认 0.50）")
    ap.add_argument("--device", default="", help="设备/模式标签，写入 JSON 的 device 字段（如 iPhone15_1x、A7M4_Sigma35）")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    img_path = Path(args.image)
    img = cv2.imdecode(np.fromfile(str(img_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"无法读取图片：{img_path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    pt = Detector(families="tag36h11", nthreads=4, quad_decimate=1.0, quad_sigma=0.0,
                  refine_edges=1, decode_sharpening=0.25, debug=0)
    res = pt.detect(gray, estimate_tag_pose=False)
    found = {}
    for r in res:
        c = np.asarray(r.corners, dtype=np.float64).mean(axis=0)
        found[int(r.tag_id)] = {"center": c, "corners": np.asarray(r.corners, dtype=np.float64)}
    print(f"检测到 {len(found)} 个 AprilTag：{sorted(found)}")

    boards_out = []
    debug_saved = False
    for b in manifest["boards"]:
        out = process_board(img, found, b, args.sample_fraction,
                            debug=(Path(args.debug) if args.debug and not debug_saved else None))
        if out is not None:
            boards_out.append(out)
            if args.debug and not debug_saved:
                debug_saved = True

    if not boards_out:
        raise SystemExit("没有找到任何一张完整色板的 4 个锚点。请确认：4 个锚点都在画面内、对焦清晰、没有反光遮挡。")

    if args.out:
        out_path = Path(args.out)
    else:
        out_path = img_path.with_name(img_path.stem + "_colorcal.json")
    payload = {
        "source_image": str(img_path), "generated_at": datetime.now().isoformat(timespec="seconds"),
        "device": args.device or img_path.stem,
        "sample_fraction": args.sample_fraction, "boards": boards_out,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    for b in boards_out:
        print(f"\n板号：{b['board_id']}（{b['format']}，{len(b['patches'])} 个色块）")
        print("  code  name      nominal RGB     measured RGB    ΔE76")
        for p in b["patches"]:
            print(f"  {p['code']:<4} {p['name']:<8} {str(tuple(p['nominal_rgb'])):<16} {str(tuple(p['measured_rgb'])):<16} {p['delta_e76']:.2f}")
    print(f"\n结果 JSON：{out_path}")
    if args.debug and debug_saved:
        print(f"调试图：{args.debug}")


if __name__ == "__main__":
    main()
