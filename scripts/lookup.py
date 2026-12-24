#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Look up an AprilTag sheet / tag by code, character name, call name, alias, or work.

Examples:
  python scripts/lookup.py A301
  python scripts/lookup.py a3-1
  python scripts/lookup.py A4-S01-03
  python scripts/lookup.py 小祥
  python scripts/lookup.py 祥子
  python scripts/lookup.py sakiko
  python scripts/lookup.py mujica
  python scripts/lookup.py "#72"
  python scripts/lookup.py A3-01 --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Tuple

import print_compensation as pc

BASE = Path(__file__).resolve().parent.parent
REGISTRY = BASE / "manifest" / "registry.json"
_COMP_CFG: Dict[str, Any] = pc.identity_config()


def _size_text(group: str, tag_ids: List[int], black_mm: float, quiet_mm: float) -> str:
    """Human-readable size line; shows nominal -> effective when print compensation is active."""
    dims = pc.effective_dims({"group": group, "tag_ids": tag_ids, "tag_id": tag_ids[0],
                              "black_mm": black_mm, "quiet_mm": quiet_mm}, _COMP_CFG)
    if dims["compensation_applied"]:
        return (f"黑边 {dims['nominal_black_mm']:g} → {dims['black_mm']:g} mm（×{dims['scale']:.5f}，打印补偿）"
                f"  ·  白边 {dims['quiet_mm']:g} mm")
    return f"黑边 {black_mm:g} mm  ·  白边 {quiet_mm:g} mm"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    return "".join(ch for ch in s if ch.isalnum() or "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff")


def compact_code(s: str) -> str:
    return norm(s).replace("s", "s")


def canonical_code(q: str) -> str:
    s = unicodedata.normalize("NFKC", q).strip().upper()
    s = s.replace("－", "-").replace("—", "-").replace("_", "-").replace(" ", "")
    m = re.fullmatch(r"A3-?(\d{1,2})", s)
    if m:
        return f"A3-{int(m.group(1)):02d}"
    m = re.fullmatch(r"A4-?S(\d{2})(\d{2})", s)
    if m:
        return f"A4-S{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"A4-S-?(\d{1,2})(?:-?(\d{1,2}))?", s)
    if m:
        base = f"A4-S{int(m.group(1)):02d}"
        return f"{base}-{int(m.group(2)):02d}" if m.group(2) else base
    m = re.fullmatch(r"S-?(\d{1,2})(?:-?(\d{1,2}))?", s)
    if m:
        base = f"A4-S{int(m.group(1)):02d}"
        return f"{base}-{int(m.group(2)):02d}" if m.group(2) else base
    m = re.fullmatch(r"A4-(\d{1,2})", s)
    if m:
        return f"A4-{int(m.group(1)):02d}"
    return s


def page_fields(page: Dict[str, Any], work_aliases: Dict[str, List[str]]) -> List[Tuple[str, str]]:
    ch = page["character"]
    fields: List[Tuple[str, str]] = [
        ("code", page["code"]),
        ("name", ch["name"]),
        ("call", ch["call"]),
        ("work", ch["work"]),
    ]
    for a in ch["aliases"]:
        fields.append(("alias", a))
    for wa in work_aliases.get(ch["work"], []):
        fields.append(("work_alias", wa))
    return fields


def _score_text(q: str, page: Dict[str, Any], work_aliases: Dict[str, List[str]]) -> Tuple[int, str, str]:
    qn = norm(q)
    if not qn:
        return 0, "", ""
    best = (0, "", "")
    for kind, val in page_fields(page, work_aliases):
        vn = norm(val)
        if not vn:
            continue
        if qn == vn:
            sc = 112 if kind == "code" else 105
            cand = (sc, kind, val)
        elif len(qn) >= 2 and vn.startswith(qn):
            cand = (91, kind, val)
        elif len(qn) >= 2 and qn in vn:
            cand = (84, kind, val)
        else:
            ratio = SequenceMatcher(None, qn, vn).ratio()
            if ratio >= 0.62 and len(qn) >= 2:
                cand = (int(62 * ratio), kind, val)
            else:
                continue
        if cand[0] > best[0]:
            best = cand
    return best


def _score_code(q: str, page: Dict[str, Any]) -> Tuple[int, str, str]:
    qc = canonical_code(q)
    qcc = compact_code(q)
    pcc = compact_code(page["code"])
    # exact code / compact code
    if qc == page["code"]:
        return 120, "code", page["code"]
    if qcc and pcc and qcc == pcc:
        return 118, "code", page["code"]
    # exact sub-code on cut sheets
    for i, _tid in enumerate(page["tag_ids"]):
        sub = page["code"] if page["layout"] == "single" else f"{page['code']}-{i + 1:02d}"
        if qc == sub or (qcc and qcc == compact_code(sub)):
            return 120, "sub_code", sub
    return 0, "", ""


def score_page(q: str, page: Dict[str, Any], work_aliases: Dict[str, List[str]]) -> Tuple[int, str, str]:
    # 1) exact code / sub-code, including spaced forms like "A3 01"
    hit = _score_code(q, page)
    if hit[0]:
        return hit
    # 2) multi-token query: every token must hit (e.g. "mujica 祥子" or "A3 祥子")
    tokens = [t for t in re.split(r"[\s,，/|]+", q.strip()) if t]
    if len(tokens) >= 2:
        hits = []
        for tok in tokens:
            h = _score_code(tok, page)
            if not h[0]:
                h = _score_text(tok, page, work_aliases)
            if not h[0]:
                return 0, "", ""
            hits.append(h)
        return min(h[0] for h in hits), "multi", " + ".join(h[2] for h in hits)
    # 3) single text token
    return _score_text(q, page, work_aliases)


def tag_by_id(registry: Dict[str, Any], tid: int) -> Dict[str, Any] | None:
    for t in registry["tags"]:
        if t["tag_id"] == tid:
            return t
    return None


def print_page_hit(page: Dict[str, Any], score: int, kind: str, matched: str, rank: int) -> None:
    ch = page["character"]
    tag_ids = page["tag_ids"]
    if page["layout"] == "single":
        tag_text = f"Tag ID {tag_ids[0]:03d}"
    else:
        tag_text = f"12 枚小码  ·  ID {tag_ids[0]:03d}–{tag_ids[-1]:03d}"
    print(f"{rank}) [{score}分 · {kind}: {matched}]  {page['code']}  |  {ch['name']}（{ch['call']}）  |  {tag_text}")
    print(f"   作品：{ch['work']}")
    print(f"   打印：{page['pdf_file']}  第 {page['pdf_page']} 页  ·  " + _size_text(page["group"], page["tag_ids"], page["black_mm"], page["quiet_mm"]))
    if ch["aliases"]:
        print("   别名：" + " / ".join(ch["aliases"]))
    if page["layout"] == "cut12":
        subs = [f"{page['code']}-{i + 1:02d}(#{tag_ids[i]:03d})" for i in range(len(tag_ids))]
        print("   子码：" + "  ".join(subs))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="按编号 / 角色名 / 别名 / 作品模糊查找 AprilTag 纸页")
    ap.add_argument("query", help="例如 A301、A3-1、A4-S01-03、小祥、祥子、sakiko、mujica、#72")
    ap.add_argument("--limit", type=int, default=8, help="最多显示多少条（默认 8）")
    ap.add_argument("--json", action="store_true", help="输出 JSON，方便脚本调用")
    args = ap.parse_args()

    global _COMP_CFG
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    _COMP_CFG, _ = pc.load_config()
    q = args.query.strip()
    results: List[Dict[str, Any]] = []

    # 1) explicit Tag ID: "#72" or "id:72"
    m = re.fullmatch(r"(?:#|id[:：]?)\s*(\d{1,3})", q, flags=re.IGNORECASE)
    if m:
        tid = int(m.group(1))
        t = tag_by_id(registry, tid)
        if t:
            results.append({"type": "tag", "score": 999, "kind": "tag_id", "matched": f"#{tid}", "tag": t})
    else:
        # 2) page / subcode / name matching
        scored = []
        for page in registry["pages"]:
            sc, kind, matched = score_page(q, page, registry.get("work_aliases", {}))
            if sc > 0:
                scored.append((sc, page, kind, matched))
        scored.sort(key=lambda x: (-x[0], x[1]["pdf_file"], x[1]["pdf_page"]))
        if scored and scored[0][0] >= 100:
            # An exact code / character / alias / work hit should not be diluted by fuzzy neighbours.
            scored = [x for x in scored if x[0] >= 100]
        for sc, page, kind, matched in scored[: max(0, args.limit)]:
            # if the exact query is a sub-code, emit only that sub tag
            qc = canonical_code(q)
            if page["layout"] == "cut12" and kind == "sub_code" and qc.startswith(page["code"] + "-"):
                idx = int(qc.rsplit("-", 1)[1]) - 1
                tid = page["tag_ids"][idx]
                t = tag_by_id(registry, tid)
                if t:
                    results.append({"type": "tag", "score": sc, "kind": kind, "matched": matched, "tag": t})
                    continue
            results.append({"type": "page", "score": sc, "kind": kind, "matched": matched, "page": page})

        # 3) fallback: bare number as tag ID if nothing matched
        if not results and re.fullmatch(r"\d{1,3}", q):
            tid = int(q)
            t = tag_by_id(registry, tid)
            if t:
                results.append({"type": "tag", "score": 80, "kind": "tag_id_fallback", "matched": f"#{tid}", "tag": t})

    if args.json:
        print(json.dumps({"query": q, "results": results}, ensure_ascii=False, indent=2))
        return

    if not results:
        print(f"没有找到「{q}」。")
        print("可试：A3-01 / A301 / A4-S01-03 / 小祥 / 祥子 / sakiko / mujica / #72")
        return

    print(f"查询：{q}    命中 {len(results)} 条")
    print("-" * 78)
    for i, r in enumerate(results, 1):
        if r["type"] == "page":
            print_page_hit(r["page"], r["score"], r["kind"], r["matched"], i)
        else:
            t = r["tag"]
            ch = t["character"]
            print(f"{i}) [{r['score']}分 · {r['kind']}: {r['matched']}]  Tag ID {t['tag_id']:03d}  |  {t['sub_code']}  |  {ch['name']}（{ch['call']}）")
            print(f"   作品：{ch['work']}")
            print(f"   打印：{t['pdf_file']}  第 {t['pdf_page']} 页  ·  " + _size_text(t["group"], [t["tag_id"]], t["black_mm"], t["quiet_mm"]))
            print(f"   纸页：{t['page_code']}  ·  " + ("单码" if not t["is_sub"] else f"该页第 {t['sub_index']} 枚小码"))
        if i != len(results):
            print()


if __name__ == "__main__":
    main()
