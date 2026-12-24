#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Print-size compensation for whole-batch printer scaling.

Problem: a print shop prints an A3/A4 PDF at 99.2% (or 100.8%), so the black side
of every AprilTag is slightly smaller/larger than nominal.  Small uniform errors do
not need a reprint: measure the printed BLACK side once, store the factor, and let
the tools use the effective physical size.

Default behaviour
-----------------
* manifest/print_compensation.json missing  -> nominal sizes (scale = 1.0), nothing changes.
* file exists and enabled != false         -> applied automatically by
  tag_detect_image.py / lookup.py / this module.
* file exists but "enabled": false         -> nominal sizes.
* --no-compensation (in callers)           -> ignore the file and use nominal sizes.

Precedence for a tag: tag_overrides[tag_id] > group_overrides[group] > paper[paper] > 1.0
Each section may use "scale" (uniform) or "sx"/"sy" (separate horizontal/vertical).

CLI examples
------------
  python scripts/print_compensation.py show
  python scripts/print_compensation.py set --a3-actual 198.5 --a4-single-actual 139.2
  python scripts/print_compensation.py set --a3-scale 0.9925 --a4-single-scale 0.994
  python scripts/print_compensation.py clear
  python scripts/print_compensation.py export --out manifest/registry_effective.json

The "actual" numbers are measured BLACK-EDGE lengths in millimetres, not including
the white quiet zone.  Nominal black edges: A3 = 200 mm, A4 single = 140 mm,
A4 small cut tag = 40 mm.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

BASE = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = BASE / "manifest" / "print_compensation.json"
REGISTRY = BASE / "manifest" / "registry.json"

NOMINAL_BLACK_MM = {"A3单码": 200.0, "A4单码": 140.0, "A4小码": 40.0}
GROUP_PAPER = {"A3单码": "A3", "A4单码": "A4", "A4小码": "A4"}
NOMINAL_ANCHOR_MM = {"A3": 32.0, "A4": 24.0}
SCHEMA = "print_compensation/v1"


def identity_config() -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "enabled": False,
        "note": "默认不启用。整批打印偏大/偏小时，用 scripts/print_compensation.py set ... 写入实际黑边；启用后工具会自动使用 effective 尺寸。",
        "paper": {},
        "group_overrides": {},
        "tag_overrides": {},
    }


def load_config(path: Optional[str | Path] = None) -> Tuple[Dict[str, Any], Optional[Path]]:
    """Load the compensation config. Missing file -> identity (nominal)."""
    p = Path(path) if path else DEFAULT_CONFIG
    if not p.exists():
        return identity_config(), None
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"invalid compensation config: {p}")
    base = identity_config()
    base.update(data)
    # If a user hand-writes a file without "enabled", presence of the file means apply.
    base["enabled"] = bool(base.get("enabled", True))
    for key in ("paper", "group_overrides", "tag_overrides"):
        if not isinstance(base.get(key), dict):
            base[key] = {}
    return base, p


def _section_factors(sec: Optional[Dict[str, Any]]) -> Tuple[float, float]:
    if not sec:
        return 1.0, 1.0
    scale = float(sec.get("scale", 1.0))
    if "sx" in sec and "sy" in sec:
        sx, sy = float(sec["sx"]), float(sec["sy"])
    elif "sx" in sec:
        sx = float(sec["sx"])
        sy = float(sec.get("sy", sx))
    elif "sy" in sec:
        sy = float(sec["sy"])
        sx = float(sec.get("sx", sy))
    else:
        sx = sy = scale
    if sx <= 0 or sy <= 0:
        raise ValueError(f"scale must be > 0: {sec}")
    return sx, sy


def _infer_paper(tag_or_page: Dict[str, Any]) -> str:
    if tag_or_page.get("paper") in ("A3", "A4"):
        return str(tag_or_page["paper"])
    group = str(tag_or_page.get("group", ""))
    if group in GROUP_PAPER:
        return GROUP_PAPER[group]
    code = str(tag_or_page.get("code") or tag_or_page.get("page_code") or "")
    if code.startswith("A3"):
        return "A3"
    if code.startswith("A4"):
        return "A4"
    return "A4"


def _resolve_factors(cfg: Optional[Dict[str, Any]], paper: str, group: Optional[str] = None,
                     tag_id: Any = None) -> Tuple[float, float, str, bool]:
    if not cfg or not cfg.get("enabled", False):
        return 1.0, 1.0, "disabled", False
    if tag_id is not None:
        sec = cfg.get("tag_overrides", {}).get(str(tag_id))
        if sec:
            sx, sy = _section_factors(sec)
            return sx, sy, f"tag:{tag_id}", True
    if group:
        sec = cfg.get("group_overrides", {}).get(group)
        if sec:
            sx, sy = _section_factors(sec)
            return sx, sy, f"group:{group}", True
    sec = cfg.get("paper", {}).get(paper)
    if sec:
        sx, sy = _section_factors(sec)
        return sx, sy, f"paper:{paper}", True
    return 1.0, 1.0, "default", True


def effective_for_nominal(nominal_black_mm: float, nominal_quiet_mm: float = 0.0, *,
                          paper: str = "A3", group: Optional[str] = None, tag_id: Any = None,
                          cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return effective printed dimensions for a nominal black edge on a given paper/group."""
    sx, sy, level, enabled = _resolve_factors(cfg, paper, group, tag_id)
    nominal_black_mm = float(nominal_black_mm)
    nominal_quiet_mm = float(nominal_quiet_mm)
    return {
        "nominal_black_mm": round(nominal_black_mm, 4),
        "black_w_mm": round(nominal_black_mm * sx, 4),
        "black_h_mm": round(nominal_black_mm * sy, 4),
        "black_mm": round(nominal_black_mm * math.sqrt(sx * sy), 4),
        "nominal_quiet_mm": round(nominal_quiet_mm, 4),
        "quiet_w_mm": round(nominal_quiet_mm * sx, 4),
        "quiet_h_mm": round(nominal_quiet_mm * sy, 4),
        "quiet_mm": round(nominal_quiet_mm * math.sqrt(sx * sy), 4),
        "scale_x": round(sx, 8),
        "scale_y": round(sy, 8),
        "scale": round(math.sqrt(sx * sy), 8),
        "source_level": level,
        "compensation_enabled": enabled,
        "compensation_applied": enabled and (abs(sx - 1.0) > 1e-12 or abs(sy - 1.0) > 1e-12),
        "anisotropic": abs(sx - sy) > 1e-9,
    }


def effective_dims(tag_or_page: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Effective dimensions for a registry tag / page record."""
    paper = _infer_paper(tag_or_page)
    group = tag_or_page.get("group")
    tid = tag_or_page.get("tag_id")
    if tid is None and tag_or_page.get("tag_ids"):
        tid = tag_or_page["tag_ids"][0]
    return effective_for_nominal(float(tag_or_page.get("black_mm", 0.0)),
                                 float(tag_or_page.get("quiet_mm", 0.0)),
                                 paper=paper, group=group, tag_id=tid, cfg=cfg)


def _display_path(path: Optional[str | Path]) -> Optional[str]:
    """Prefer a repo-relative path in JSON output (no local absolute paths)."""
    if not path:
        return None
    try:
        return Path(path).resolve().relative_to(BASE.resolve()).as_posix()
    except Exception:
        return str(path)


def summary(cfg: Optional[Dict[str, Any]], path: Optional[str | Path] = None) -> Dict[str, Any]:
    cfg = cfg or identity_config()
    return {
        "schema": cfg.get("schema", SCHEMA),
        "enabled": bool(cfg.get("enabled", False)),
        "source": _display_path(path),
        "note": cfg.get("note", ""),
        "paper": cfg.get("paper", {}),
        "group_overrides": cfg.get("group_overrides", {}),
        "tag_overrides": cfg.get("tag_overrides", {}),
    }


def effective_table(cfg: Optional[Dict[str, Any]], cfg_path: Optional[str | Path] = None) -> list[Dict[str, Any]]:
    rows = []
    for group, nominal in NOMINAL_BLACK_MM.items():
        paper = GROUP_PAPER[group]
        d = effective_for_nominal(nominal, 0.0, paper=paper, group=group, cfg=cfg)
        rows.append({"kind": "tag", "group": group, "paper": paper, **d})
    for paper, nominal in NOMINAL_ANCHOR_MM.items():
        d = effective_for_nominal(nominal, 0.0, paper=paper, group=None, cfg=cfg)
        rows.append({"kind": "color_anchor", "group": f"色板锚点 {paper}", "paper": paper, **d})
    return rows


def apply_to_registry(registry: Dict[str, Any], cfg: Optional[Dict[str, Any]],
                      cfg_path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Deep-copy the registry and replace black/quiet sizes with effective values.

    Keeps the original values as nominal_black_mm / nominal_quiet_mm.  Coordinates and
    IDs are untouched.
    """
    out = copy.deepcopy(registry)
    for t in out.get("tags", []):
        d = effective_dims(t, cfg)
        t["nominal_black_mm"] = d["nominal_black_mm"]
        t["nominal_quiet_mm"] = d["nominal_quiet_mm"]
        t["black_mm"] = d["black_mm"]
        t["quiet_mm"] = d["quiet_mm"]
        t["black_w_mm"] = d["black_w_mm"]
        t["black_h_mm"] = d["black_h_mm"]
        t["quiet_w_mm"] = d["quiet_w_mm"]
        t["quiet_h_mm"] = d["quiet_h_mm"]
        t["scale_x"] = d["scale_x"]
        t["scale_y"] = d["scale_y"]
        t["compensation_applied"] = d["compensation_applied"]
        t["compensation_source"] = d["source_level"]
        t["anisotropic"] = d["anisotropic"]
    for p in out.get("pages", []):
        d = effective_dims(p, cfg)
        p["nominal_black_mm"] = d["nominal_black_mm"]
        p["nominal_quiet_mm"] = d["nominal_quiet_mm"]
        p["black_mm"] = d["black_mm"]
        p["quiet_mm"] = d["quiet_mm"]
        p["black_w_mm"] = d["black_w_mm"]
        p["black_h_mm"] = d["black_h_mm"]
        p["scale_x"] = d["scale_x"]
        p["scale_y"] = d["scale_y"]
        p["compensation_applied"] = d["compensation_applied"]
        p["compensation_source"] = d["source_level"]
        p["anisotropic"] = d["anisotropic"]
    out["print_compensation"] = summary(cfg, cfg_path)
    return out


def _scale_from_actual(actual: float, nominal: float, label: str) -> float:
    if actual <= 0:
        raise SystemExit(f"{label} 实际黑边必须 > 0 mm")
    s = actual / nominal
    if abs(s - 1.0) > 0.02 + 1e-9:
        print(f"警告：{label} 缩放 {s:.4f}（偏差 {abs(s-1)*100:.2f}%）较大，优先检查打印设置/重印；仍按你的输入写入。", file=sys.stderr)
    return s


def _write_config(cfg: Dict[str, Any], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_show(cfg, cfg_path):
    sm = summary(cfg, cfg_path)
    print(f"配置文件：{cfg_path if cfg_path else '（不存在）'}")
    print(f"状态：{'已启用' if sm['enabled'] else '未启用（按标称尺寸）'}")
    if sm["note"]:
        print(f"备注：{sm['note']}")
    print("\n类型            标称黑边   有效黑边    比例       来源")
    for r in effective_table(cfg):
        print(f"{r['group']:<14}  {r['nominal_black_mm']:7.1f}  → {r['black_mm']:8.3f}   ×{r['scale']:.6f}   {r['source_level']}")
    print("\n说明：有效黑边 = 标称黑边 × 比例；白边也会按同一比例缩放。实物实测的位置/间距不要乘这个比例。")


def cmd_set(args):
    cfg, existing_path = load_config(args.config)
    path = Path(args.config) if args.config else DEFAULT_CONFIG
    cfg = copy.deepcopy(cfg)
    cfg.setdefault("paper", {})
    cfg.setdefault("group_overrides", {})
    cfg.setdefault("tag_overrides", {})

    def pick(actual, scale, nominal, label):
        if actual is not None and scale is not None:
            raise SystemExit(f"{label}: 不要同时给 actual 和 scale")
        if actual is not None:
            return _scale_from_actual(float(actual), nominal, label), f"nominal {nominal:g} mm -> measured {float(actual):g} mm"
        if scale is not None:
            if float(scale) <= 0:
                raise SystemExit(f"{label}: scale 必须 > 0")
            return float(scale), f"manual scale {float(scale):g}"
        return None, None

    s_a3, m_a3 = pick(args.a3_actual, args.a3_scale, 200.0, "A3")
    s_a4, m_a4 = pick(args.a4_single_actual, args.a4_single_scale, 140.0, "A4 单码")
    s_small, m_small = pick(args.a4_small_actual, args.a4_small_scale, 40.0, "A4 小码")

    if s_a3 is not None:
        cfg["paper"]["A3"] = {"scale": round(s_a3, 8), "sx": round(s_a3, 8), "sy": round(s_a3, 8),
                              "source": m_a3, "updated_at": datetime.now().isoformat(timespec="seconds")}
    if s_a4 is not None:
        cfg["paper"]["A4"] = {"scale": round(s_a4, 8), "sx": round(s_a4, 8), "sy": round(s_a4, 8),
                              "source": m_a4, "updated_at": datetime.now().isoformat(timespec="seconds")}
        # if the separate small-tag measurement is absent, A4 small inherits paper:A4 automatically
        if s_small is None:
            cfg["group_overrides"].pop("A4小码", None)
    if s_small is not None:
        cfg["group_overrides"]["A4小码"] = {"scale": round(s_small, 8), "sx": round(s_small, 8), "sy": round(s_small, 8),
                                             "source": m_small, "updated_at": datetime.now().isoformat(timespec="seconds")}
    if s_a3 is None and s_a4 is None and s_small is None:
        raise SystemExit("至少给一个 --a3-actual / --a4-single-actual / --a4-small-actual（或对应 --*-scale）")
    cfg["enabled"] = True
    cfg["schema"] = SCHEMA
    cfg["note"] = args.note or cfg.get("note") or ""
    _write_config(cfg, path)
    print(f"已写入：{path}")
    cmd_show(cfg, path)


def cmd_clear(args):
    path = Path(args.config) if args.config else DEFAULT_CONFIG
    cfg = identity_config()
    _write_config(cfg, path)
    print(f"已重置为未启用（按标称尺寸）：{path}")


def cmd_export(args):
    cfg, cfg_path = load_config(args.config)
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    out = apply_to_registry(reg, cfg, cfg_path)
    out_path = Path(args.out)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已导出有效尺寸总表：{out_path}（compensation enabled={cfg.get('enabled', False)}）")
    for t in out["tags"][:3]:
        print(f"  ID {t['tag_id']:03d} {t['sub_code']}: {t['nominal_black_mm']:g} -> {t['black_mm']:g} mm （{t['compensation_source']}）")
    print("  … 共", len(out["tags"]), "个场景 Tag")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=str(DEFAULT_CONFIG), help="补偿配置文件路径（默认 manifest/print_compensation.json）")
    ap = argparse.ArgumentParser(description="AprilTag 打印尺寸补偿（整批偏大/偏小）")
    sub = ap.add_subparsers(dest="cmd")
    p_show = sub.add_parser("show", parents=[common], help="查看当前生效的补偿")
    p_set = sub.add_parser("set", parents=[common], help="用实测黑边（mm）或比例写入补偿")
    p_set.add_argument("--a3-actual", type=float, default=None, help="A3 实测黑边 mm（标称 200）")
    p_set.add_argument("--a4-single-actual", type=float, default=None, help="A4 单码实测黑边 mm（标称 140）")
    p_set.add_argument("--a4-small-actual", type=float, default=None, help="A4 小码实测黑边 mm（标称 40）；不给则沿用 A4 纸比例")
    p_set.add_argument("--a3-scale", type=float, default=None, help="A3 缩放比例，如 0.9925")
    p_set.add_argument("--a4-single-scale", type=float, default=None, help="A4 单码缩放比例")
    p_set.add_argument("--a4-small-scale", type=float, default=None, help="A4 小码缩放比例")
    p_set.add_argument("--note", default="", help="备注，如测量工具/日期")
    p_clear = sub.add_parser("clear", parents=[common], help="清空补偿，恢复标称尺寸")
    p_export = sub.add_parser("export", parents=[common], help="导出应用补偿后的 registry JSON")
    p_export.add_argument("--out", default=str(BASE / "manifest" / "registry_effective.json"), help="输出 JSON 路径")
    args = ap.parse_args()
    if args.cmd in (None, "show"):
        cfg, cfg_path = load_config(getattr(args, "config", str(DEFAULT_CONFIG)))
        cmd_show(cfg, cfg_path)
    elif args.cmd == "set":
        cmd_set(args)
    elif args.cmd == "clear":
        cmd_clear(args)
    elif args.cmd == "export":
        cmd_export(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
