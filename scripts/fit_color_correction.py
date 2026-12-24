#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fit per-device colour correction from ColorCal sample JSON files.

Input : one or more JSON files produced by scripts/colorcal_sample.py
        (or a directory containing them).
Output: <out-dir>/<device>_ccm.json  - linear-RGB 3x3 matrix + bias
        <out-dir>/<device>_ccm.cube  - 17^3 .cube LUT (sRGB encoded in/out)
        <out-dir>/fit_summary.json   - before/after metrics for all devices

Usage:
  python scripts/fit_color_correction.py samples/ --out-dir calibrated/
  python scripts/fit_color_correction.py samples/ --out-dir calibrated/ --target first
  python scripts/fit_color_correction.py samples/ --out-dir calibrated/ --target nominal --lut-size 33

Model (applied in linear light):
    rgb_lin  = srgb_to_linear(rgb_srgb / 255)
    out_lin  = M @ rgb_lin + bias
    out_srgb = linear_to_srgb(clip(out_lin, 0, 1)) * 255

Targets:
  nominal (default) : map every device to the chart's nominal sRGB values
  first             : map every device to the FIRST input's measured RGB (reference camera look)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np


# ---------------------------------------------------------------------------
# colour maths
# ---------------------------------------------------------------------------
def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * (c ** (1.0 / 2.4)) - 0.055)


def rgb255_to_lab(rgb) -> np.ndarray:
    arr = np.array([[[int(round(float(v))) for v in rgb]]], dtype=np.uint8)
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)[0, 0].astype(np.float64)
    return np.array([lab[0] * 100.0 / 255.0, lab[1] - 128.0, lab[2] - 128.0])


def delta_e76(rgb_a, rgb_b) -> float:
    return float(np.linalg.norm(rgb255_to_lab(rgb_a) - rgb255_to_lab(rgb_b)))


def fit_affine(measured_rgb: np.ndarray, target_rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Least-squares fit target_lin ~= measured_lin @ M.T + bias."""
    X = srgb_to_linear(measured_rgb / 255.0)
    Y = srgb_to_linear(target_rgb / 255.0)
    A = np.hstack([X, np.ones((X.shape[0], 1), dtype=np.float64)])
    W, *_ = np.linalg.lstsq(A, Y, rcond=None)       # (4, 3)
    M = W[:3, :].T                                  # (3, 3)
    bias = W[3, :]                                  # (3,)
    return M, bias


def apply_ccm(rgb255: np.ndarray, M: np.ndarray, bias: np.ndarray) -> np.ndarray:
    lin = srgb_to_linear(np.asarray(rgb255, dtype=np.float64) / 255.0)
    out = np.clip(lin @ M.T + bias, 0.0, 1.0)
    return linear_to_srgb(out) * 255.0


def metrics(measured: np.ndarray, target: np.ndarray, M: np.ndarray, bias: np.ndarray) -> Dict[str, float]:
    pred = apply_ccm(measured, M, bias)
    rmse_before = float(np.sqrt(np.mean((measured - target) ** 2)))
    rmse_after = float(np.sqrt(np.mean((pred - target) ** 2)))
    de_before = [delta_e76(m, t) for m, t in zip(measured, target)]
    de_after = [delta_e76(p, t) for p, t in zip(pred, target)]
    return {
        "patch_count": int(len(measured)),
        "rmse_rgb_before": round(rmse_before, 3),
        "rmse_rgb_after": round(rmse_after, 3),
        "mean_delta_e76_before": round(float(np.mean(de_before)), 3),
        "mean_delta_e76_after": round(float(np.mean(de_after)), 3),
        "max_delta_e76_before": round(float(np.max(de_before)), 3),
        "max_delta_e76_after": round(float(np.max(de_after)), 3),
    }


def write_cube(path: Path, title: str, M: np.ndarray, bias: np.ndarray, size: int):
    """Write an Adobe .cube 3D LUT. Input/output are sRGB-encoded 0..1; R is slowest, B fastest."""
    lines = [f'TITLE "{title}"', f"LUT_3D_SIZE {size}", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    grid = np.linspace(0.0, 1.0, size)
    for r in grid:
        for g in grid:
            for b in grid:
                lin = srgb_to_linear(np.array([r, g, b]))
                out = np.clip(M @ lin + bias, 0.0, 1.0)
                srgb = linear_to_srgb(out)
                lines.append(f"{srgb[0]:.6f} {srgb[1]:.6f} {srgb[2]:.6f}")
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


# ---------------------------------------------------------------------------
# input handling
# ---------------------------------------------------------------------------
def expand_inputs(inputs: List[str]) -> List[Path]:
    out: List[Path] = []
    for s in inputs:
        p = Path(s)
        if p.is_dir():
            for f in sorted(p.glob("*.json")):
                if f.name == "fit_summary.json" or f.name.endswith("_ccm.json") or f.name.startswith("."):
                    continue
                out.append(f)
        elif p.is_file():
            out.append(p)
        else:
            raise SystemExit(f"找不到输入：{p}")
    if not out:
        raise SystemExit("没有可用的采样 JSON。先用 colorcal_sample.py 生成。")
    return out


def load_sample(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    boards = data.get("boards") or []
    if not boards:
        raise SystemExit(f"{path} 里没有 boards（不是 colorcal_sample.py 的输出？）")
    board = boards[0]          # one physical board per capture is expected
    patches = board.get("patches") or []
    if len(patches) < 6:
        raise SystemExit(f"{path} 的色块太少：{len(patches)}")
    by_code = {p["code"]: p for p in patches}
    return {
        "path": path,
        "device": str(data.get("device") or path.stem),
        "board_id": board.get("board_id"),
        "format": board.get("format"),
        "by_code": by_code,
        "codes": [p["code"] for p in patches],
    }


def safe_name(s: str) -> str:
    out = re.sub(r"[^A-Za-z0-9_.-]+", "_", s).strip("_")
    return out or "device"


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Fit per-device Colour Correction Matrix / LUT from ColorCal samples")
    ap.add_argument("inputs", nargs="+", help="colorcal_sample.py JSON 文件，或包含它们的目录")
    ap.add_argument("--out-dir", default="ccm_out", help="输出目录（默认 ccm_out）")
    ap.add_argument("--target", choices=["nominal", "first"], default="nominal",
                    help="nominal=统一到标称 sRGB；first=统一到第一个输入设备的实测 RGB（默认 nominal）")
    ap.add_argument("--lut-size", type=int, default=17, help=".cube LUT 边长（默认 17；设 0 可不生成 LUT）")
    ap.add_argument("--no-lut", action="store_true", help="不生成 .cube，只输出矩阵 JSON")
    args = ap.parse_args()

    paths = expand_inputs(args.inputs)
    samples = [load_sample(p) for p in paths]
    # disambiguate duplicate device labels
    seen: Dict[str, int] = {}
    for s in samples:
        base = s["device"]
        seen[base] = seen.get(base, 0) + 1
        if seen[base] > 1:
            s["device"] = f"{base}_{seen[base]}"
    for s in samples:
        s["file_stem"] = safe_name(s["device"])

    # common patch set (in the order of the first sample)
    codes_all: List[str] = []
    for c in samples[0]["codes"]:
        if all(c in s["by_code"] for s in samples):
            codes_all.append(c)
    if len(codes_all) < 6:
        raise SystemExit("这些采样文件的色块代码没有足够交集（是否拍了不同的板？请保持同一张实体色板与同一套代码）。")

    first = samples[0]
    if args.target == "nominal":
        target = np.array([first["by_code"][c]["nominal_rgb"] for c in codes_all], dtype=np.float64)
    else:
        target = np.array([first["by_code"][c]["measured_rgb"] for c in codes_all], dtype=np.float64)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_rows = []
    for s in samples:
        measured = np.array([s["by_code"][c]["measured_rgb"] for c in codes_all], dtype=np.float64)
        M, bias = fit_affine(measured, target)
        met = metrics(measured, target, M, bias)
        stem = s["file_stem"]
        lut_name = None
        if not args.no_lut and args.lut_size and args.lut_size >= 2:
            lut_path = out_dir / f"{stem}_ccm.cube"
            write_cube(lut_path, f"ColorCal CCM {s['device']} target={args.target}", M, bias, args.lut_size)
            lut_name = lut_path.name
        pred = apply_ccm(measured, M, bias)
        rec = {
            "device": s["device"],
            "source_sample": str(s["path"]),
            "board_id": s["board_id"],
            "board_format": s["format"],
            "target": args.target,
            "reference_device": first["device"] if args.target == "first" else None,
            "model": "linear_rgb_affine_3x3_bias",
            "input_encoding": "sRGB (0-255); linearize before applying the matrix",
            "apply_order": [
                "rgb_srgb = rgb / 255.0",
                "rgb_lin = srgb_to_linear(rgb_srgb)",
                "out_lin = matrix @ rgb_lin + bias",
                "out_srgb = linear_to_srgb(clip(out_lin, 0, 1)) * 255",
            ],
            "matrix": [[round(float(v), 8) for v in row] for row in M],
            "bias": [round(float(v), 8) for v in bias],
            "lut_file": lut_name,
            "lut_note": "Adobe .cube; sRGB-encoded input -> sRGB-encoded output; R slowest, B fastest. Matrix JSON is the source of truth.",
            "metrics": met,
            "fit_codes": codes_all,
            "patches": [
                {
                    "code": c,
                    "target_rgb": [round(float(v), 2) for v in t],
                    "measured_rgb": [int(v) for v in m],
                    "corrected_rgb": [round(float(v), 2) for v in p],
                    "delta_e76_before": round(delta_e76(m, t), 3),
                    "delta_e76_after": round(delta_e76(p, t), 3),
                }
                for c, t, m, p in zip(codes_all, target, measured, pred)
            ],
        }
        out_json = out_dir / f"{stem}_ccm.json"
        out_json.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        summary_rows.append({
            "device": s["device"], "json": out_json.name, "lut": lut_name, **met,
        })

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target": args.target,
        "reference_device": first["device"] if args.target == "first" else None,
        "model": "linear_rgb_affine_3x3_bias",
        "patch_count": len(codes_all),
        "devices": summary_rows,
    }
    (out_dir / "fit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"色块：{len(codes_all)} 个（{codes_all[0]} … {codes_all[-1]}）  target={args.target}"
          + (f"（reference = {first['device']}）" if args.target == "first" else ""))
    print("device                        ΔE76 before -> after     RMSE before -> after     LUT")
    for r in summary_rows:
        print(f"{r['device'][:28]:<28}  {r['mean_delta_e76_before']:8.3f} -> {r['mean_delta_e76_after']:<8.3f}  "
              f"{r['rmse_rgb_before']:8.2f} -> {r['rmse_rgb_after']:<8.2f}  {r['lut'] or '-'}")
    print(f"\n输出目录：{out_dir}  （每个设备一个 *_ccm.json / *_ccm.cube，另见 fit_summary.json）")
    print("提醒：这是相对一致性校正；target=nominal 也不是绝对色准，打印色板本身有打印色差。")


if __name__ == "__main__":
    main()
