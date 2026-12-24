#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AprilTag 36h11 + ColorCal print-pack generator.

Outputs:
  01_A3_BW_Tags_30p.pdf
  02_A4_BW_Tags_52p.pdf
  03_A3_ColorCal_3p.pdf
  04_A4_ColorCal_5p.pdf
  00_Print_Shop_Instructions.pdf
  manifest/AprilTag_Manifest.xlsx
  manifest/registry.json
  manifest/colorcal_manifest.json
  manifest/scene_tags.csv

All geometry is specified in millimetres.  ReportLab maps 1 mm to 72/25.4 pt,
so a page printed at "Actual size / 100%" has the exact physical dimensions.
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from reportlab.lib.colors import CMYKColor, Color
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.pdfgen.canvas import FILL_NON_ZERO

# ---------------------------------------------------------------------------
# Paths / fonts
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST_DIR = BASE_DIR / "manifest"
PREVIEW_DIR = BASE_DIR / "preview"
VERIFY_DIR = BASE_DIR / "verify"
for _d in (MANIFEST_DIR, PREVIEW_DIR, VERIFY_DIR):
    _d.mkdir(parents=True, exist_ok=True)

FONT_REG = "MSYH"
FONT_BOLD = "MSYHB"
FONT_CANDIDATES = {
    FONT_REG: [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/NotoSansSC-VF.ttf",
    ],
    FONT_BOLD: [
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/NotoSansSC-VF.ttf",
    ],
}
for _name, _paths in FONT_CANDIDATES.items():
    for _p in _paths:
        if Path(_p).exists():
            pdfmetrics.registerFont(TTFont(_name, _p, subfontIndex=0))
            break

# Pure process black (C=0 M=0 Y=0 K=1).  Used for all B&W pages and tags.
K100 = CMYKColor(0, 0, 0, 1)
K70 = CMYKColor(0, 0, 0, 0.70)
K45 = CMYKColor(0, 0, 0, 0.45)
K15 = CMYKColor(0, 0, 0, 0.15)
K08 = CMYKColor(0, 0, 0, 0.08)
WHITE = CMYKColor(0, 0, 0, 0)

# ---------------------------------------------------------------------------
# AprilTag helpers
# ---------------------------------------------------------------------------
TAG_FAMILY = "tag36h11"
TAG_GRID = 8            # 1-cell black border + 6x6 data + 1-cell black border
TAG_BITS = 8
_DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)


@lru_cache(maxsize=None)
def marker_matrix(tag_id: int) -> np.ndarray:
    """Return an 8x8 boolean matrix (True = black) for tag36h11 ID."""
    n, px = TAG_BITS, 40
    img = cv2.aruco.generateImageMarker(_DICT, int(tag_id), n * px, borderBits=1)
    mat = np.zeros((n, n), dtype=bool)
    for r in range(n):
        for c in range(n):
            mat[r, c] = img[r * px + px // 2, c * px + px // 2] < 128
    # AprilTag 36h11 has a solid black 1-cell border.
    assert mat[0, :].all() and mat[-1, :].all() and mat[:, 0].all() and mat[:, -1].all()
    return mat


def check_marker_id(tag_id: int) -> None:
    """Sanity check: the matrix decodes back to the same ID with OpenCV."""
    mat = marker_matrix(tag_id)
    big = np.repeat(np.repeat(mat, 40, axis=0), 40, axis=1).astype(np.uint8) * 255
    big = 255 - big
    canvas_img = np.full((big.shape[0] + 160, big.shape[1] + 160), 255, np.uint8)
    canvas_img[80:80 + big.shape[0], 80:80 + big.shape[1]] = big
    det = cv2.aruco.ArucoDetector(_DICT)
    _corners, ids, _rej = det.detectMarkers(canvas_img)
    if ids is None or int(ids.ravel()[0]) != int(tag_id):
        raise RuntimeError(f"marker self-check failed for ID {tag_id}: {ids}")


# ---------------------------------------------------------------------------
# Character roster (82 sheets, in page order)
# ---------------------------------------------------------------------------
# (character name, call name, work, aliases)
RAW_ROSTER: List[Tuple[str, str, str, Tuple[str, ...]]] = [
    # 30 x A3: Ave Mujica first, then MyGO!!!!!, Girls Band Cry, Bocchi, PJSK
    ("丰川祥子", "小祥", "BanG Dream! Ave Mujica",
     ("祥子", "大祥", "小祥", "Sakiko", "Toyokawa Sakiko", "Oblivionis", "忘却")),
    ("若叶睦", "小睦", "BanG Dream! Ave Mujica",
     ("睦", "睦头人", "木头", "Mutsumi", "Wakaba Mutsumi", "Mortis", "死亡")),
    ("八幡海铃", "海铃", "BanG Dream! Ave Mujica",
     ("海铃铃", "海铃酱", "Umiri", "Yahata Umiri", "Timoris", "恐惧")),
    ("祐天寺若麦", "喵梦", "BanG Dream! Ave Mujica",
     ("若麦", "大喵", "喵梦亲", "Nyamu", "Yatagarasu Nyamu", "Amoris", "爱")),
    ("三角初华", "初华", "BanG Dream! Ave Mujica",
     ("初华酱", "Uika", "Misumi Uika", "Doloris", "悲伤")),
    ("高松灯", "小灯", "BanG Dream! MyGO!!!!!",
     ("灯", "灯灯", "Tomori", "Takamatsu Tomori")),
    ("千早爱音", "爱音", "BanG Dream! MyGO!!!!!",
     ("爱音酱", "圣爱音", "Anon", "Chihaya Anon")),
    ("要乐奈", "乐奈", "BanG Dream! MyGO!!!!!",
     ("猫猫", "乐奈猫", "Rana", "Kaname Rana")),
    ("长崎素世", "素世", "BanG Dream! MyGO!!!!!",
     ("Soyo", "Nagasaki Soyo", "爽世")),
    ("椎名立希", "立希", "BanG Dream! MyGO!!!!!",
     ("立希酱", "Taki", "Shiina Taki")),
    ("井芹仁菜", "仁菜", "Girls Band Cry",
     ("Nina", "Iseri Nina", "仁菜酱")),
    ("河原木桃香", "桃香", "Girls Band Cry",
     ("Momoka", "Kawaragi Momoka", "桃香姐")),
    ("安和昴", "昴", "Girls Band Cry",
     ("Subaru", "Awa Subaru", "486", "昴昴")),
    ("海老冢智", "小智", "Girls Band Cry",
     ("智", "海老塚智", "Tomo", "Ebizuka Tomo")),
    ("鲁帕", "鲁帕", "Girls Band Cry",
     ("Rupa", "ルパ", "露帕")),
    ("后藤一里", "波奇", "孤独摇滚！",
     ("波奇酱", "Bocchi", "小孤独", "Hitori", "Gotoh Hitori")),
    ("伊地知虹夏", "虹夏", "孤独摇滚！",
     ("Nijika", "Ijichi Nijika", "虹夏姐")),
    ("山田凉", "凉", "孤独摇滚！",
     ("Ryo", "Yamada Ryo", "凉前辈")),
    ("喜多郁代", "喜多", "孤独摇滚！",
     ("郁代", "Ikuyo", "Kita Ikuyo", "喜多酱")),
    ("星乃一歌", "一歌", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Ichika", "Hoshino Ichika")),
    ("天马咲希", "咲希", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Saki", "Tenma Saki")),
    ("望月穗波", "穗波", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Honami", "Mochizuki Honami")),
    ("日野森志步", "志步", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Shiho", "Hinomori Shiho")),
    ("花里实乃理", "实乃理", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Minori", "Hanasato Minori")),
    ("桐谷遥", "遥", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Haruka", "Kiritani Haruka")),
    ("桃井爱莉", "爱莉", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Airi", "Momoi Airi")),
    ("日野森雫", "雫", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Shizuku", "Hinomori Shizuku")),
    ("小豆泽心羽", "心羽", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Kohane", "Azusawa Kohane")),
    ("白石杏", "杏", "世界计划 缤纷舞台！ feat. 初音未来",
     ("An", "Shiraishi An")),
    ("东云彰人", "彰人", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Akito", "Shinonome Akito")),
    # 42 x A4 singles: remaining BanG Dream! + 7 VTubers
    ("户山香澄", "香澄", "BanG Dream! Poppin'Party",
     ("Kasumi", "Toyama Kasumi", "香澄酱")),
    ("花园多惠", "多惠", "BanG Dream! Poppin'Party",
     ("Tae", "Hanazono Tae", "多惠酱")),
    ("牛込里美", "里美", "BanG Dream! Poppin'Party",
     ("Rimi", "Ushigome Rimi")),
    ("山吹沙绫", "沙绫", "BanG Dream! Poppin'Party",
     ("Saaya", "Yamabuki Saaya")),
    ("市谷有咲", "有咲", "BanG Dream! Poppin'Party",
     ("Arisa", "Ichigaya Arisa", "有咲酱")),
    ("凑友希那", "友希那", "BanG Dream! Roselia",
     ("Yukina", "Minato Yukina")),
    ("冰川纱夜", "纱夜", "BanG Dream! Roselia",
     ("Sayo", "Hikawa Sayo")),
    ("今井莉莎", "莉莎", "BanG Dream! Roselia",
     ("Lisa", "Imai Lisa")),
    ("宇田川亚子", "亚子", "BanG Dream! Roselia",
     ("Ako", "Udagawa Ako")),
    ("白金燐子", "燐子", "BanG Dream! Roselia",
     ("Rinko", "Shirokane Rinko")),
    ("美竹兰", "兰", "BanG Dream! Afterglow",
     ("Ran", "Mitake Ran")),
    ("青叶摩卡", "摩卡", "BanG Dream! Afterglow",
     ("Moca", "Aoba Moca")),
    ("上原绯玛丽", "绯玛丽", "BanG Dream! Afterglow",
     ("Himari", "Uehara Himari")),
    ("宇田川巴", "巴", "BanG Dream! Afterglow",
     ("Tomoe", "Udagawa Tomoe", "巴姐")),
    ("羽泽鸫", "鸫", "BanG Dream! Afterglow",
     ("Tsugumi", "Hazawa Tsugumi")),
    ("丸山彩", "彩", "BanG Dream! Pastel*Palettes",
     ("Aya", "Maruyama Aya")),
    ("冰川日菜", "日菜", "BanG Dream! Pastel*Palettes",
     ("Hina", "Hikawa Hina")),
    ("白鹭千圣", "千圣", "BanG Dream! Pastel*Palettes",
     ("Chisato", "Shirasagi Chisato")),
    ("大和麻弥", "麻弥", "BanG Dream! Pastel*Palettes",
     ("Maya", "Yamato Maya")),
    ("若宫伊芙", "伊芙", "BanG Dream! Pastel*Palettes",
     ("Eve", "Wakamiya Eve")),
    ("弦卷心", "心", "BanG Dream! Hello, Happy World!",
     ("Kokoro", "Tsurumaki Kokoro", "心心")),
    ("濑田薰", "薰", "BanG Dream! Hello, Happy World!",
     ("Kaoru", "Seta Kaoru")),
    ("北泽育美", "育美", "BanG Dream! Hello, Happy World!",
     ("Hagumi", "Kitazawa Hagumi")),
    ("松原花音", "花音", "BanG Dream! Hello, Happy World!",
     ("Kanon", "Matsubara Kanon")),
    ("奥泽美咲", "美咲", "BanG Dream! Hello, Happy World!",
     ("Misaki", "Okusawa Misaki")),
    ("仓田真白", "真白", "BanG Dream! Morfonica",
     ("Mashiro", "Kurata Mashiro")),
    ("桐谷透子", "透子", "BanG Dream! Morfonica",
     ("Touko", "Kiritani Touko")),
    ("广町七深", "七深", "BanG Dream! Morfonica",
     ("Nanami", "Hiromachi Nanami")),
    ("二叶筑紫", "筑紫", "BanG Dream! Morfonica",
     ("Tsukushi", "Futaba Tsukushi")),
    ("八潮瑠唯", "瑠唯", "BanG Dream! Morfonica",
     ("Rui", "Yashio Rui")),
    ("和奏瑞依", "瑞依", "BanG Dream! RAISE A SUILEN",
     ("Layer", "Wakana Rei", "レイヤ")),
    ("朝日六花", "六花", "BanG Dream! RAISE A SUILEN",
     ("Lock", "Asahi Rokka", "ロック")),
    ("佐藤益木", "益木", "BanG Dream! RAISE A SUILEN",
     ("Masking", "Sato Masuki", "マスキング")),
    ("鳰原令王那", "令王那", "BanG Dream! RAISE A SUILEN",
     ("Pareo", "Nyubara Reona", "パレオ")),
    ("珠手知由", "知由", "BanG Dream! RAISE A SUILEN",
     ("CHU2", "CHU²", "Chiyu", "Tamade Chiyu", "チュチュ")),
    ("绊爱", "爱酱", "VTuber · Kizuna AI",
     ("Kizuna AI", "Kizuna", "AI-chan", "KizunaAI")),
    ("噶呜·古拉", "古拉", "VTuber · Hololive English",
     ("Gawr Gura", "Gura", "鲨鱼", "小鲨鱼")),
    ("星街彗星", "彗星", "VTuber · Hololive",
     ("Hoshimachi Suisei", "Suisei", "星街")),
    ("兔田佩克拉", "佩克拉", "VTuber · Hololive",
     ("Usada Pekora", "Pekora", "兔田", "兔兔")),
    ("白上吹雪", "吹雪", "VTuber · Hololive",
     ("Shirakami Fubuki", "Fubuki", "狐狸", "白上")),
    ("宝钟玛琳", "玛琳", "VTuber · Hololive",
     ("Houshou Marine", "Marine", "船长", "宝钟")),
    ("葛叶", "葛叶", "VTuber · Nijisanji",
     ("Kuzuha", "吸血鬼")),
    # 10 x A4 cut sheets: remaining PJSK + 嘉然
    ("青柳冬弥", "冬弥", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Toya", "Aoyagi Toya")),
    ("天马司", "司", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Tsukasa", "Tenma Tsukasa", "司君")),
    ("凤笑梦", "笑梦", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Emu", "Otori Emu", "姆", "笑梦酱")),
    ("草薙宁宁", "宁宁", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Nene", "Kusanagi Nene")),
    ("神代类", "类", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Rui", "Kamishiro Rui", "类君")),
    ("宵崎奏", "奏", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Kanade", "Yoisaki Kanade")),
    ("朝比奈真冬", "真冬", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Mafuyu", "Asahina Mafuyu", "真冬酱")),
    ("东云绘名", "绘名", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Ena", "Shinonome Ena", "绘名酱")),
    ("晓山瑞希", "瑞希", "世界计划 缤纷舞台！ feat. 初音未来",
     ("Mizuki", "Akiyama Mizuki", "瑞希酱")),
    ("嘉然", "然然", "虚拟偶像 · A-SOUL",
     ("Diana", "Jia Ran", "嘉然今天吃什么", "小然")),
]

WORK_ALIASES = {
    "BanG Dream! Ave Mujica": ["Ave Mujica", "Mujica", "母鸡卡", "阿贝母鸡卡"],
    "BanG Dream! MyGO!!!!!": ["MyGO", "MyGO!!!!!", "迷子", "春日影"],
    "Girls Band Cry": ["GBC", "ガールズバンドクライ", "少女乐队哭泣", "哭泣少女乐队"],
    "孤独摇滚！": ["Bocchi the Rock", "Bocchi", "ぼっち・ざ・ろっく", "孤独摇滚"],
    "世界计划 缤纷舞台！ feat. 初音未来": ["PJSK", "ProSekai", "プロセカ", "世界计划", "初音未来"],
    "BanG Dream! Poppin'Party": ["Poppin'Party", "PPP", "破琵琶"],
    "BanG Dream! Roselia": ["Roselia", "萝莉组"],
    "BanG Dream! Afterglow": ["Afterglow", "AG"],
    "BanG Dream! Pastel*Palettes": ["Pastel*Palettes", "PasPale", "帕斯帕雷"],
    "BanG Dream! Hello, Happy World!": ["Hello, Happy World!", "HHW", "ハロハピ"],
    "BanG Dream! Morfonica": ["Morfonica", "Morf", "モニカ"],
    "BanG Dream! RAISE A SUILEN": ["RAISE A SUILEN", "RAS", "拉丝"],
    "VTuber · Kizuna AI": ["VTuber", "Kizuna AI", "绊爱"],
    "VTuber · Hololive English": ["VTuber", "Hololive", "hololive EN", "Myth"],
    "VTuber · Hololive": ["VTuber", "Hololive", "hololive"],
    "VTuber · Nijisanji": ["VTuber", "Nijisanji", "彩虹社", "にじさんじ"],
    "虚拟偶像 · A-SOUL": ["VTuber", "A-SOUL", "ASOUL", "虚拟偶像", "嘉然"],
}


def build_pages_and_tags():
    assert len(RAW_ROSTER) == 82, len(RAW_ROSTER)
    names = [r[0] for r in RAW_ROSTER]
    assert len(set(names)) == 82, "duplicate character names"
    chars = []
    for name, call, work, aliases in RAW_ROSTER:
        clean_aliases = []
        for a in (call, *aliases):
            if a and a != name and a not in clean_aliases:
                clean_aliases.append(a)
        chars.append({"name": name, "call": call, "work": work, "aliases": clean_aliases})

    pages = []
    # A3 singles: IDs 0-29, PDF pages 1-30
    for i in range(30):
        pages.append({
            "group": "A3单码", "code": f"A3-{i + 1:02d}", "pdf_file": "01_A3_BW_Tags_30p.pdf",
            "pdf_page": i + 1, "tag_ids": [i], "black_mm": 200.0, "quiet_mm": 25.0,
            "outer_mm": 250.0, "character": chars[i], "layout": "single",
            "page_w": 297.0, "page_h": 420.0, "sheet_no": i + 1,
        })
    # A4 singles: IDs 30-71, PDF pages 1-42
    for j in range(42):
        idx = 30 + j
        pages.append({
            "group": "A4单码", "code": f"A4-{j + 1:02d}", "pdf_file": "02_A4_BW_Tags_52p.pdf",
            "pdf_page": j + 1, "tag_ids": [30 + j], "black_mm": 140.0, "quiet_mm": 17.5,
            "outer_mm": 175.0, "character": chars[idx], "layout": "single",
            "page_w": 210.0, "page_h": 297.0, "sheet_no": j + 1,
        })
    # A4 cut sheets: 10 pages x 12 tags, IDs 72-191, PDF pages 43-52
    next_id = 72
    for s in range(10):
        idx = 72 + s
        ids = list(range(next_id, next_id + 12))
        next_id += 12
        pages.append({
            "group": "A4小码", "code": f"A4-S{s + 1:02d}", "pdf_file": "02_A4_BW_Tags_52p.pdf",
            "pdf_page": 43 + s, "tag_ids": ids, "black_mm": 40.0, "quiet_mm": 5.0,
            "outer_mm": 50.0, "character": chars[idx], "layout": "cut12",
            "page_w": 210.0, "page_h": 297.0, "sheet_no": 43 + s,
            "cut_cell_mm": [52.0, 58.0], "gutter_mm": 1.0, "label_strip_mm": 6.0,
        })
    assert next_id - 1 == 191
    tags = []
    for p in pages:
        for k, tid in enumerate(p["tag_ids"]):
            sub_code = p["code"] if p["layout"] == "single" else f"{p['code']}-{k + 1:02d}"
            tags.append({
                "tag_id": tid, "group": p["group"], "page_code": p["code"], "sub_code": sub_code,
                "pdf_file": p["pdf_file"], "pdf_page": p["pdf_page"],
                "character": p["character"], "black_mm": p["black_mm"],
                "quiet_mm": p["quiet_mm"], "outer_mm": p["outer_mm"],
                "layout": p["layout"], "is_sub": p["layout"] == "cut12", "sub_index": k + 1 if p["layout"] == "cut12" else None,
            })
    assert len(tags) == 192
    assert sorted(t["tag_id"] for t in tags) == list(range(192))
    return pages, tags


# ---------------------------------------------------------------------------
# ColorCal definitions
# ---------------------------------------------------------------------------
CHECKER24 = [
    ("C01", "深肤", "dark skin", (115, 82, 68)),
    ("C02", "浅肤", "light skin", (194, 150, 130)),
    ("C03", "天蓝", "blue sky", (98, 122, 157)),
    ("C04", "叶绿", "foliage", (87, 108, 67)),
    ("C05", "蓝花", "blue flower", (133, 128, 177)),
    ("C06", "蓝绿", "bluish green", (103, 189, 170)),
    ("C07", "橙", "orange", (214, 126, 44)),
    ("C08", "蓝紫", "purplish blue", (80, 91, 166)),
    ("C09", "中红", "moderate red", (193, 90, 99)),
    ("C10", "紫", "purple", (94, 60, 108)),
    ("C11", "黄绿", "yellow green", (157, 188, 64)),
    ("C12", "橙黄", "orange yellow", (224, 163, 46)),
    ("C13", "蓝", "blue", (56, 61, 150)),
    ("C14", "绿", "green", (70, 148, 73)),
    ("C15", "红", "red", (175, 54, 60)),
    ("C16", "黄", "yellow", (231, 199, 31)),
    ("C17", "品红", "magenta", (187, 86, 149)),
    ("C18", "青", "cyan", (8, 133, 161)),
    ("C19", "白", "white", (243, 243, 242)),
    ("C20", "灰8", "neutral 8", (200, 200, 200)),
    ("C21", "灰6.5", "neutral 6.5", (160, 160, 160)),
    ("C22", "灰5", "neutral 5", (122, 122, 121)),
    ("C23", "灰3.5", "neutral 3.5", (85, 85, 85)),
    ("C24", "黑", "black", (52, 52, 52)),
]
GRAY_LEVELS = [95, 87, 79, 71, 62, 54, 46, 38, 29, 21, 13, 5]
SAT6 = [
    ("S01", "红", "red", (220, 32, 38)),
    ("S02", "绿", "green", (24, 158, 72)),
    ("S03", "蓝", "blue", (32, 74, 198)),
    ("S04", "黄", "yellow", (246, 214, 40)),
    ("S05", "青", "cyan", (0, 168, 208)),
    ("S06", "品红", "magenta", (208, 42, 142)),
]


def _patch(code, name, name_en, group, cx, cy, w, h, rgb):
    return {
        "code": code, "name": name, "name_en": name_en, "group": group,
        "center_mm": [round(cx, 3), round(cy, 3)],
        "size_mm": [w, h], "rgb": list(rgb),
        "hex": "#%02X%02X%02X" % tuple(rgb),
    }


def build_color_boards():
    boards = []
    # ---- A3 master boards x3 ----
    for i in range(3):
        base = 500 + 4 * i
        anchors = [
            {"role": "TL", "tag_id": base + 0, "center_mm": [30.0, 30.0]},
            {"role": "TR", "tag_id": base + 1, "center_mm": [267.0, 30.0]},
            {"role": "BR", "tag_id": base + 2, "center_mm": [267.0, 390.0]},
            {"role": "BL", "tag_id": base + 3, "center_mm": [30.0, 390.0]},
        ]
        patches = []
        # 24 colors: 6 x 4, 40 mm, gap 6
        for idx, (code, name, en, rgb) in enumerate(CHECKER24):
            r, c = divmod(idx, 6)
            cx = 13.5 + c * 46.0 + 20.0
            cy = 58.0 + r * 48.0 + 20.0
            patches.append(_patch(code, name, en, "color24", cx, cy, 40.0, 40.0, rgb))
        # 12 gray steps: 19 x 30, gap 3
        for idx, lv in enumerate(GRAY_LEVELS):
            cx = 18.0 + idx * 22.0 + 9.5
            cy = 258.0 + 15.0
            v = round(255 * lv / 100.0)
            patches.append(_patch(f"G{idx + 1:02d}", f"{lv}%", f"gray {lv}%", "gray12", cx, cy, 19.0, 30.0, (v, v, v)))
        # 6 saturated colors: 40 x 40, gap 6
        for idx, (code, name, en, rgb) in enumerate(SAT6):
            cx = 13.5 + idx * 46.0 + 20.0
            cy = 302.0 + 20.0
            patches.append(_patch(code, name, en, "sat6", cx, cy, 40.0, 40.0, rgb))
        boards.append({
            "board_id": f"CC-A3-{i + 1:02d}", "format": "A3", "kind": "master",
            "page_file": "03_A3_ColorCal_3p.pdf", "page_no": i + 1,
            "page_size_mm": [297.0, 420.0], "anchor_black_mm": 32.0, "anchor_quiet_mm": 4.0,
            "anchors": anchors, "patches": patches,
            "title": f"A3 主色板 {i + 1:02d} / 03", "subtitle": "4 锚点 · 24 色 · 12 灰阶 · 6 饱和色",
        })

    # ---- A4 portable boards x5 ----
    for i in range(5):
        base = 512 + 4 * i
        anchors = [
            {"role": "TL", "tag_id": base + 0, "center_mm": [23.0, 21.0]},
            {"role": "TR", "tag_id": base + 1, "center_mm": [187.0, 21.0]},
            {"role": "BR", "tag_id": base + 2, "center_mm": [187.0, 276.0]},
            {"role": "BL", "tag_id": base + 3, "center_mm": [23.0, 276.0]},
        ]
        patches = []
        for idx, (code, name, en, rgb) in enumerate(CHECKER24):
            r, c = divmod(idx, 6)
            cx = 19.5 + c * 29.0 + 12.5
            cy = 44.0 + r * 30.5 + 12.5
            patches.append(_patch(code, name, en, "color24", cx, cy, 25.0, 25.0, rgb))
        for idx, lv in enumerate(GRAY_LEVELS):
            cx = 19.0 + idx * 14.5 + 6.25
            cy = 171.0 + 8.0
            v = round(255 * lv / 100.0)
            patches.append(_patch(f"G{idx + 1:02d}", f"{lv}%", f"gray {lv}%", "gray12", cx, cy, 12.5, 16.0, (v, v, v)))
        for idx, (code, name, en, rgb) in enumerate(SAT6):
            cx = 17.0 + idx * 30.0 + 13.0
            cy = 196.0 + 14.0
            patches.append(_patch(code, name, en, "sat6", cx, cy, 26.0, 28.0, rgb))
        boards.append({
            "board_id": f"CC-A4-{i + 1:02d}", "format": "A4", "kind": "portable",
            "page_file": "04_A4_ColorCal_5p.pdf", "page_no": i + 1,
            "page_size_mm": [210.0, 297.0], "anchor_black_mm": 24.0, "anchor_quiet_mm": 3.0,
            "anchors": anchors, "patches": patches,
            "title": f"A4 便携色板 {i + 1:02d} / 05", "subtitle": "4 锚点 · 24 色 · 12 灰阶 · 6 饱和色",
        })
    return boards


# ---------------------------------------------------------------------------
# ReportLab drawing helpers (coordinates are mm, origin TOP-LEFT)
# ---------------------------------------------------------------------------
class Page:
    def __init__(self, c: canvas.Canvas, w_mm: float, h_mm: float):
        self.c = c
        self.W = w_mm
        self.H = h_mm

    def _y(self, y_top: float) -> float:
        return (self.H - y_top) * mm

    def rect(self, x: float, y_top: float, w: float, h: float, *, fill=False, stroke=False,
             color=K100, lw: float = 0.2, dash: Optional[Sequence[float]] = None, radius: float = 0.0):
        c = self.c
        c.saveState()
        if fill:
            c.setFillColor(color)
        if stroke:
            c.setStrokeColor(color)
            c.setLineWidth(lw * mm)
        if dash:
            c.setDash([d * mm for d in dash])
        if radius > 0:
            c.roundRect(x * mm, self._y(y_top + h), w * mm, h * mm, radius * mm,
                        stroke=int(stroke), fill=int(fill))
        else:
            c.rect(x * mm, self._y(y_top + h), w * mm, h * mm, stroke=int(stroke), fill=int(fill))
        c.restoreState()

    def line(self, x1: float, y1_top: float, x2: float, y2_top: float, *, color=K100,
             lw: float = 0.2, dash: Optional[Sequence[float]] = None):
        c = self.c
        c.saveState()
        c.setStrokeColor(color)
        c.setLineWidth(lw * mm)
        if dash:
            c.setDash([d * mm for d in dash])
        c.line(x1 * mm, self._y(y1_top), x2 * mm, self._y(y2_top))
        c.restoreState()

    def text(self, x: float, y_baseline: float, s: str, *, font=FONT_REG, size: float = 10,
             color=K100, align: str = "left"):
        c = self.c
        w_mm = pdfmetrics.stringWidth(s, font, size) / mm
        if align == "center":
            x -= w_mm / 2.0
        elif align == "right":
            x -= w_mm
        c.saveState()
        c.setFillColor(color)
        c.setFont(font, size)
        c.drawString(x * mm, self._y(y_baseline), s)
        c.restoreState()
        return w_mm

    def text_width(self, s: str, font: str, size: float) -> float:
        return pdfmetrics.stringWidth(s, font, size) / mm

    def fit_size(self, s: str, font: str, max_w_mm: float, size: float, min_size: float = 6.0) -> float:
        while size > min_size and self.text_width(s, font, size) > max_w_mm:
            size -= 0.5
        return size

    def text_block(self, x: float, y_top: float, w: float, h: float, s: str, *, font=FONT_REG,
                   size: float = 10, color=K100, align: str = "left"):
        """Single-line text vertically centered in a box (approx. optical centering)."""
        baseline = y_top + h / 2.0 + size * 0.3528 * 0.34
        return self.text(x, baseline, s, font=font, size=size, color=color, align=align)


def draw_tag(pg: Page, x_left: float, y_top: float, black_mm: float, tag_id: int):
    """Draw an AprilTag 36h11 as one vector path. x/y are the BLACK square edges."""
    mat = marker_matrix(tag_id)
    cell = black_mm / TAG_GRID
    c = pg.c
    path = c.beginPath()
    for r in range(TAG_GRID):
        # merge horizontal runs of black cells to keep the PDF small
        c0 = None
        for col in range(TAG_GRID + 1):
            black = col < TAG_GRID and bool(mat[r, col])
            if black and c0 is None:
                c0 = col
            elif not black and c0 is not None:
                x = (x_left + c0 * cell) * mm
                w = ((col - c0) * cell) * mm
                y_bottom = (pg.H - (y_top + (r + 1) * cell)) * mm
                h = cell * mm
                path.rect(x, y_bottom, w, h)
                c0 = None
    c.saveState()
    c.setFillColor(K100)
    c.drawPath(path, stroke=0, fill=1, fillMode=FILL_NON_ZERO)
    c.restoreState()


def draw_ruler(pg: Page, x: float, y: float, *, total: float = 100.0, seg: float = 10.0,
               height: float = 4.4, label_size: float = 6.2, color=K100):
    """Top-origin. Alternating 10 mm blocks, outer edges exactly 0..total mm."""
    c = pg.c
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(0.22 * mm)
    for i in range(int(round(total / seg))):
        c.rect((x + i * seg) * mm, pg._y(y + height), seg * mm, height * mm,
               stroke=1, fill=1 if i % 2 == 0 else 0)
    c.restoreState()
    # labels
    pg.text(x, y + height + 3.6, "0", font=FONT_REG, size=label_size, color=color, align="center")
    pg.text(x + total / 2.0, y + height + 3.6, f"{total / 2:.0f}", font=FONT_REG, size=label_size, color=color, align="center")
    pg.text(x + total, y + height + 3.6, f"{total:.0f} mm", font=FONT_REG, size=label_size, color=color, align="right")


# ---------------------------------------------------------------------------
# B&W A3 single pages
# ---------------------------------------------------------------------------
def draw_a3_single(pg: Page, page: dict, total_pages: int = 30):
    c = pg.c
    code = page["code"]
    ch = page["character"]
    tid = page["tag_ids"][0]
    black, quiet = page["black_mm"], page["quiet_mm"]
    outer = black + 2 * quiet
    W, H = pg.W, pg.H
    ox = (W - outer) / 2.0
    oy = 65.0
    bx, by = ox + quiet, oy + quiet

    # corner identifiers, outside the quiet zone
    for tx, ty, al in ((5.0, 8.2, "left"), (W - 5.0, 8.2, "right"), (5.0, H - 4.5, "left"), (W - 5.0, H - 4.5, "right")):
        pg.text(tx, ty, code, size=6.5, color=K70, align=al)

    # header
    pg.text(23.5, 21.5, "APRILTAG 36H11  ·  SHEET", size=7.2, color=K70)
    pg.text(23.5, 43.5, code, font=FONT_BOLD, size=40, color=K100)
    # right side: character + work
    pg.text(273.5, 39.5, ch["name"], font=FONT_BOLD, size=27, color=K100, align="right")
    pg.text(273.5, 51.0, ch["work"], size=8.0, color=K70, align="right")
    pg.line(23.5, 58.0, 273.5, 58.0, color=K100, lw=0.55)
    pg.text(W / 2.0, 63.4, "▲  TOP  ·  正放  ▲", size=6.8, color=K70, align="center")

    # tag block
    draw_tag(pg, bx, by, black, tid)

    # footer
    fy = 326.0
    pg.line(23.5, fy, 273.5, fy, color=K100, lw=0.55)
    pg.text(23.5, fy + 12.0, "CALL NAME  /  现场称呼", size=7.0, color=K70)
    call_size = pg.fit_size(ch["call"], FONT_BOLD, 115.0, 34)
    pg.text(23.5, fy + 38.0, ch["call"], font=FONT_BOLD, size=call_size, color=K100)
    pg.text(23.5, fy + 50.0, f"{ch['name']}  ·  {ch['work']}", size=8.5, color=K70)
    pg.text(23.5, fy + 62.0, f"Tag ID {tid:03d}  ·  黑边 {black:.1f} mm  ·  白边 {quiet:.1f} mm", size=8.0, color=K70)

    # ruler block (right)
    rx = 158.5
    pg.text(rx, fy + 12.0, "PRINT CHECK  /  打印校验", size=7.0, color=K70)
    draw_ruler(pg, rx, fy + 21.0, total=100.0, seg=10.0, height=4.6, label_size=6.2)
    pg.text(rx, fy + 45.0, "打印后实测应为 100.0 mm；不是则关闭“适应页面”重印。", size=6.4, color=K70)
    pg.text(rx, fy + 55.0, "100% 实际大小  ·  单面  ·  哑光纸", size=6.4, color=K70)
    pg.text(273.5, fy + 70.0, f"PAGE {page['pdf_page']:02d} / {total_pages:02d}", size=6.6, color=K70, align="right")


# ---------------------------------------------------------------------------
# B&W A4 single pages
# ---------------------------------------------------------------------------
def draw_a4_single(pg: Page, page: dict):
    code = page["code"]
    ch = page["character"]
    tid = page["tag_ids"][0]
    black, quiet = page["black_mm"], page["quiet_mm"]
    outer = black + 2 * quiet
    W, H = pg.W, pg.H
    ox = (W - outer) / 2.0      # 17.5
    oy = 52.0
    bx, by = ox + quiet, oy + quiet

    # corner identifiers
    for tx, ty, al in ((4.5, 7.6, "left"), (W - 4.5, 7.6, "right"), (4.5, H - 4.5, "left"), (W - 4.5, H - 4.5, "right")):
        pg.text(tx, ty, code, size=6.0, color=K70, align=al)

    # header
    pg.text(17.5, 17.0, "APRILTAG 36H11", size=6.2, color=K70)
    pg.text(17.5, 36.0, code, font=FONT_BOLD, size=30, color=K100)
    pg.text(192.5, 31.0, ch["name"], font=FONT_BOLD, size=19, color=K100, align="right")
    pg.text(192.5, 41.5, ch["work"], size=6.8, color=K70, align="right")
    pg.line(17.5, 45.0, 192.5, 45.0, color=K100, lw=0.5)
    pg.text(W / 2.0, 50.2, "▲  TOP  ·  正放  ▲", size=5.8, color=K70, align="center")

    draw_tag(pg, bx, by, black, tid)

    # footer
    fy = 236.0
    pg.line(17.5, fy, 192.5, fy, color=K100, lw=0.5)
    pg.text(17.5, fy + 10.0, "CALL NAME  /  现场称呼", size=5.8, color=K70)
    call_size = pg.fit_size(ch["call"], FONT_BOLD, 62.0, 26)
    pg.text(17.5, fy + 29.5, ch["call"], font=FONT_BOLD, size=call_size, color=K100)
    pg.text(17.5, fy + 38.5, f"{ch['name']}  ·  {ch['work']}", size=6.2, color=K70)
    pg.text(17.5, fy + 47.0, f"ID {tid:03d}  ·  黑边 {black:.1f} mm  ·  白边 {quiet:.1f} mm", size=6.2, color=K70)

    rx = 98.0
    pg.text(rx, fy + 10.0, "PRINT CHECK  /  打印校验", size=5.8, color=K70)
    draw_ruler(pg, rx, fy + 17.5, total=100.0, seg=10.0, height=3.8, label_size=5.4)
    pg.text(rx, fy + 35.0, "打印后实测应为 100.0 mm；不是则关闭“适应页面”重印。", size=5.25, color=K70)
    pg.text(rx, fy + 43.5, "100% 实际大小  ·  单面  ·  哑光纸", size=5.25, color=K70)
    pg.text(192.5, fy + 51.0, f"PAGE {page['pdf_page']:02d} / 52", size=5.6, color=K70, align="right")


# ---------------------------------------------------------------------------
# B&W A4 cut sheets (12 small tags per page)
# ---------------------------------------------------------------------------
def draw_a4_cut12(pg: Page, page: dict):
    W, H = pg.W, pg.H
    code = page["code"]
    ch = page["character"]
    black, quiet = page["black_mm"], page["quiet_mm"]   # 40, 5
    gutter = page["gutter_mm"]                           # 1
    label_h = page["label_strip_mm"]                     # 6
    cell_w, cell_h = page["cut_cell_mm"]                 # 52, 58
    grid_x, grid_y = 27.0, 44.0
    ncols, nrows = 3, 4
    outer = black + 2 * quiet                            # 50

    # corner identifiers
    for tx, ty, al in ((4.5, 7.6, "left"), (W - 4.5, 7.6, "right"), (4.5, H - 4.5, "left"), (W - 4.5, H - 4.5, "right")):
        pg.text(tx, ty, code, size=6.0, color=K70, align=al)

    # header
    pg.text(27.0, 16.5, "APRILTAG 36H11  ·  CUT-OUT SMALL TAGS", size=6.0, color=K70)
    pg.text(27.0, 33.5, code, font=FONT_BOLD, size=23, color=K100)
    pg.text(183.0, 28.0, f"{ch['name']} / {ch['call']}", font=FONT_BOLD, size=16, color=K100, align="right")
    pg.text(183.0, 37.5, "12 枚小码  ·  黑边 40 mm  ·  沿虚线裁剪，保留白边", size=6.2, color=K70, align="right")
    pg.line(27.0, 39.5, 183.0, 39.5, color=K100, lw=0.5)

    for i in range(12):
        r, cidx = divmod(i, ncols)
        x0 = grid_x + cidx * cell_w
        y0 = grid_y + r * cell_h
        tid = page["tag_ids"][i]
        sub_code = f"{code}-{i + 1:02d}"
        # tag outer quiet box starts after 1 mm gutter
        ox = x0 + gutter
        oy = y0 + gutter
        bx = ox + quiet
        by = oy + quiet
        draw_tag(pg, bx, by, black, tid)
        # label strip below the quiet zone (with 1 mm gutter between)
        ly = oy + outer + gutter
        lh = label_h - gutter
        pg.text(x0 + cell_w / 2.0, ly + lh * 0.5 + 2.05, f"{sub_code}  {ch['name']}", size=6.25, color=K100, align="center")
        # dashed cut line at the cell boundary
        pg.rect(x0, y0, cell_w, cell_h, fill=False, stroke=True, color=K45, lw=0.22, dash=(2.2, 1.4))

    # footer
    pg.text(27.0, 286.0, "每枚小码含 5 mm 白边 + 1 mm 裁切余量；虚线只作裁剪参考，请勿由印厂代裁。", size=6.0, color=K70)
    pg.text(183.0, 286.0, f"IDS {page['tag_ids'][0]:03d}–{page['tag_ids'][-1]:03d}  ·  PAGE {page['pdf_page']:02d} / 52", size=6.0, color=K70, align="right")


# ---------------------------------------------------------------------------
# ColorCal pages
# ---------------------------------------------------------------------------
def _draw_color_panel(pg: Page, patch: dict, label_size: float, label_offset: float = 3.6, outline=K45):
    cx, cy = patch["center_mm"]
    w, h = patch["size_mm"]
    x, y = cx - w / 2.0, cy - h / 2.0
    r, g, b = patch["rgb"]
    pg.rect(x, y, w, h, fill=True, stroke=False, color=Color(r / 255.0, g / 255.0, b / 255.0))
    pg.rect(x, y, w, h, fill=False, stroke=True, color=outline, lw=0.22)
    # label below the patch; offset is tuned per row so it never collides with the next row
    label = f"{patch['code']} {patch['name']}"
    ly = y + h + label_offset
    pg.text(cx, ly, label, size=label_size, color=K100, align="center")


def draw_color_board(pg: Page, board: dict):
    W, H = pg.W, pg.H
    fmt = board["format"]
    # anchors
    ab = board["anchor_black_mm"]
    aq = board["anchor_quiet_mm"]
    outer = ab + 2 * aq
    for a in board["anchors"]:
        cx, cy = a["center_mm"]
        draw_tag(pg, cx - ab / 2.0, cy - ab / 2.0, ab, a["tag_id"])

    # header / footer text between top and bottom anchors
    if fmt == "A3":
        x0, x1 = 56.0, 241.0
        pg.text((x0 + x1) / 2.0, 22.0, "COLORCAL  ·  " + board["title"], font=FONT_BOLD, size=17, color=K100, align="center")
        pg.text((x0 + x1) / 2.0, 32.5, f"{board['board_id']}  ·  {board['subtitle']}", size=7.6, color=K70, align="center")
        pg.text((x0 + x1) / 2.0, 42.0, "4 个 AprilTag 锚点用于自动识别板号 / 方向；请勿裁切锚点白边", size=6.8, color=K70, align="center")
        # footer
        pg.text((x0 + x1) / 2.0, 377.0, f"锚点 ID {board['anchors'][0]['tag_id']}–{board['anchors'][-1]['tag_id']}  ·  单面  ·  100% 实际大小  ·  哑光纸", size=6.8, color=K70, align="center")
        draw_ruler(pg, 98.5, 384.0, total=100.0, seg=10.0, height=4.0, label_size=5.8)
        pg.text(183.0, 404.0, f"{board['board_id']}  ·  PAGE {board['page_no']:02d} / 03", size=6.6, color=K70, align="right")
        # labels
        lsize = 7.2
    else:
        x0, x1 = 42.0, 168.0
        pg.text((x0 + x1) / 2.0, 17.0, "COLORCAL  ·  " + board["title"], font=FONT_BOLD, size=10.8, color=K100, align="center")
        pg.text((x0 + x1) / 2.0, 25.0, f"{board['board_id']}  ·  {board['subtitle']}", size=5.7, color=K70, align="center")
        pg.text((x0 + x1) / 2.0, 32.5, "AprilTag 锚点自动识别板号 / 方向", size=5.5, color=K70, align="center")
        pg.text((x0 + x1) / 2.0, 267.5, f"锚点 ID {board['anchors'][0]['tag_id']}–{board['anchors'][-1]['tag_id']}  ·  单面  ·  100% 实际大小  ·  哑光纸", size=5.4, color=K70, align="center")
        draw_ruler(pg, 55.0, 274.0, total=100.0, seg=10.0, height=3.2, label_size=5.0)
        pg.text(168.0, 290.0, f"{board['board_id']}  ·  PAGE {board['page_no']:02d} / 05", size=5.2, color=K70, align="right")
        lsize = 5.35

    # patches
    if fmt == "A3":
        for p in board["patches"]:
            _draw_color_panel(pg, p, lsize, 3.6)
    else:
        for p in board["patches"]:
            offset = {"color24": 2.1, "gray12": 1.9, "sat6": 2.2}.get(p["group"], 2.0)
            _draw_color_panel(pg, p, lsize, offset)


# ---------------------------------------------------------------------------
# Print shop instructions (A4, 1 page)
# ---------------------------------------------------------------------------
def wrap_text(pg: Page, text: str, font: str, size: float, max_w: float) -> List[str]:
    """Simple CJK-aware wrap: break at any character, keep ASCII words together when possible."""
    lines = []
    cur = ""
    tokens = re.findall(r"[A-Za-z0-9_./:%+–—\-]+|\s+|.", text)
    for tok in tokens:
        trial = cur + tok
        if pg.text_width(trial, font, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur.rstrip())
            cur = tok.lstrip() if tok.isspace() else tok
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def draw_print_guide(pg: Page):
    c = pg.c
    W, H = pg.W, pg.H
    pg.text(16.0, 15.0, "PRINT SHOP INSTRUCTIONS  /  给商家的打印说明", size=7.5, color=K70)
    pg.text(16.0, 32.0, "AprilTag 打印包 · 请按 100% 实际大小输出", font=FONT_BOLD, size=21, color=K100)
    pg.text(16.0, 42.5, "共 4 个打印 PDF、90 个 A3/A4 单面页；请勿缩放、勿拼版、勿加边框、勿改色。", size=8.4, color=K70)
    pg.line(16.0, 47.0, 194.0, 47.0, color=K100, lw=0.7)

    # order table
    cols = [16.0, 94.0, 112.0, 130.0, 194.0]
    y = 55.0
    pg.rect(16.0, y, 178.0, 8.0, fill=True, color=K100)
    headers = ["文件名（直接打印）", "纸张", "页数", "内容与处理"]
    for x, t in zip(cols[:-1], headers):
        pg.text(x + 2.0, y + 5.4, t, font=FONT_BOLD, size=7.4, color=WHITE)
    rows = [
        ("01_A3_BW_Tags_30p.pdf", "A3", "30", "黑白 AprilTag，1 页 1 码；单面"),
        ("02_A4_BW_Tags_52p.pdf", "A4", "52", "前 42 页 1 页 1 码；后 10 页每页 12 枚小码（虚线勿裁）"),
        ("03_A3_ColorCal_3p.pdf", "A3", "3", "彩色校准板，每页 4 个黑白锚点 + 色块；单面"),
        ("04_A4_ColorCal_5p.pdf", "A4", "5", "彩色便携校准板，每页 4 个黑白锚点 + 色块；单面"),
    ]
    yy = y + 8.0
    for i, (fn, paper, pages, desc) in enumerate(rows):
        rh = 12.5
        pg.rect(16.0, yy, 178.0, rh, fill=True, color=K08 if i % 2 == 0 else WHITE)
        pg.line(16.0, yy + rh, 194.0, yy + rh, color=K45, lw=0.3)
        pg.text(cols[0] + 2.0, yy + 7.8, fn, font=FONT_BOLD, size=7.1, color=K100)
        pg.text(cols[1] + 2.0, yy + 7.8, paper, font=FONT_BOLD, size=7.6, color=K100)
        pg.text(cols[2] + 2.0, yy + 7.8, pages, font=FONT_BOLD, size=7.6, color=K100)
        # desc may wrap
        if pg.text_width(desc, FONT_REG, 6.9) > 62.0:
            lines = wrap_text(pg, desc, FONT_REG, 6.6, 60.0)
            pg.text(cols[3] + 2.0, yy + 5.4, lines[0], size=6.6, color=K100)
            if len(lines) > 1:
                pg.text(cols[3] + 2.0, yy + 10.0, lines[1], size=6.6, color=K100)
        else:
            pg.text(cols[3] + 2.0, yy + 7.8, desc, size=6.9, color=K100)
        yy += rh
    pg.rect(16.0, y, 178.0, 8.0 + 4 * 12.5, fill=False, stroke=True, color=K100, lw=0.5)

    # rules
    ry = 121.0
    pg.text(16.0, ry, "五条铁律", font=FONT_BOLD, size=11.5, color=K100)
    rules = [
        ("01", "100% 实际大小 / Actual size", "关闭“适应页面 / 缩小过大 / Fit to page / Scale to fit”。页面已经是精确 A3 / A4；任何缩放都会让所有 Tag 的物理尺寸出错。"),
        ("02", "单面，不拼版，不裁切，不折叠，不装订", "按每个 PDF 的页序输出。A4 黑白后 10 页的虚线是给客户自己裁剪的，印厂不要代裁；不要重新拼版或加页边。"),
        ("03", "黑白页只出黑版；彩色页才用彩色", "01 / 02 两个 PDF 是纯黑 K 版，请按灰度/黑版输出，不要四色叠黑、不要加网点或纹理。03 / 04 才彩色输出。"),
        ("04", "纸张：哑光 / 无光，优先 160–200g", "首选 160–200g 哑光白卡、哑粉纸或米白卡纸；不要亮面铜版、不要覆膜、不要加 PVC 膜。若只有 70–80g 普通纸，请先告知客户。"),
        ("05", "彩色校准板不要自动调色", "03 / 04 请按文件原样一次印完，关闭自动对比度、自动锐化、自动白平衡；3 张 A3 与 5 张 A4 用同一批纸、同一台机连续输出。"),
    ]
    y = ry + 7.0
    for num, title, body in rules:
        pg.rect(16.0, y, 178.0, 26.0, fill=False, stroke=True, color=K45, lw=0.35)
        pg.rect(16.0, y, 12.0, 26.0, fill=True, color=K100)
        pg.text(22.0, y + 16.0, num, font=FONT_BOLD, size=10.5, color=WHITE, align="center")
        pg.text(32.0, y + 9.0, title, font=FONT_BOLD, size=9.2, color=K100)
        lines = wrap_text(pg, body, FONT_REG, 7.3, 158.0)
        for li, line in enumerate(lines[:2]):
            pg.text(32.0, y + 16.4 + li * 5.4, line, size=7.3, color=K70)
        y += 28.0

    # checks
    cy = 265.0
    pg.rect(16.0, cy, 178.0, 22.0, fill=True, color=K08)
    pg.text(20.0, cy + 6.2, "开机 / 出货前请核对", font=FONT_BOLD, size=8.6, color=K100)
    checks = [
        "□ 4 个 PDF 页数：30 / 52 / 3 / 5，合计 90 页",
        "□ 每份首张 100 mm 校验尺实测 100±0.5 mm（A3 / A4 都是 100 mm）",
        "□ A3 黑边 200 mm；A4 单码 140 mm；A4 小码 40 mm；色板锚点 32 / 24 mm",
    ]
    for i, t in enumerate(checks):
        pg.text(20.0, cy + 11.6 + i * 4.5, t, size=6.8, color=K100)

    pg.text(16.0, 291.5, "如果任何尺寸不对：不要继续批量打印，先调整打印驱动为“实际大小 / 100%”。本说明页无需打印。", size=6.6, color=K70)


# ---------------------------------------------------------------------------
# PDF builders
# ---------------------------------------------------------------------------
def _new_canvas(path: Path, w_mm: float, h_mm: float, title: str) -> canvas.Canvas:
    c = canvas.Canvas(str(path), pagesize=(w_mm * mm, h_mm * mm), pageCompression=1)
    c.setTitle(title)
    c.setAuthor("WorkBuddy · AprilTag Print Pack")
    c.setSubject("AprilTag 36h11 + ColorCal printable targets")
    c.setCreator("generate_print_pack.py")
    return c


def build_a3_bw(pages: List[dict], path: Path):
    c = _new_canvas(path, 297.0, 420.0, "A3 AprilTag 36h11 - 30 sheets")
    for p in pages:
        pg = Page(c, 297.0, 420.0)
        draw_a3_single(pg, p, total_pages=30)
        c.showPage()
    c.save()


def build_a4_bw(pages: List[dict], path: Path):
    c = _new_canvas(path, 210.0, 297.0, "A4 AprilTag 36h11 - 42 single + 10 cut sheets")
    for p in pages:
        pg = Page(c, 210.0, 297.0)
        if p["layout"] == "single":
            draw_a4_single(pg, p)
        else:
            draw_a4_cut12(pg, p)
        c.showPage()
    c.save()


def build_color_pdf(boards: List[dict], path: Path, fmt: str):
    w, h = (297.0, 420.0) if fmt == "A3" else (210.0, 297.0)
    c = _new_canvas(path, w, h, f"{fmt} ColorCal calibration boards")
    for b in boards:
        pg = Page(c, w, h)
        draw_color_board(pg, b)
        c.showPage()
    c.save()


def build_guide_pdf(path: Path):
    c = _new_canvas(path, 210.0, 297.0, "Print shop instructions - AprilTag pack")
    pg = Page(c, 210.0, 297.0)
    draw_print_guide(pg)
    c.showPage()
    c.save()


# ---------------------------------------------------------------------------
# Manifest / registry / CSV
# ---------------------------------------------------------------------------
def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def registry_obj(pages: List[dict], tags: List[dict], boards: List[dict]):
    pages_public = []
    for p in pages:
        pages_public.append({
            "code": p["code"], "group": p["group"], "layout": p["layout"],
            "pdf_file": p["pdf_file"], "pdf_page": p["pdf_page"],
            "character": p["character"], "tag_ids": p["tag_ids"],
            "black_mm": p["black_mm"], "quiet_mm": p["quiet_mm"], "outer_mm": p["outer_mm"],
            "cut_cell_mm": p.get("cut_cell_mm"),
        })
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "family": TAG_FAMILY,
        "tag_id_range": [0, 586],
        "scene_id_range": [0, 191],
        "anchor_id_range": [500, 531],
        "counts": {"pages": len(pages), "scene_tags": len(tags), "color_boards": len(boards),
                   "a3_single": 30, "a4_single": 42, "a4_cut_pages": 10, "a4_small_tags": 120},
        "work_aliases": WORK_ALIASES,
        "pages": pages_public,
        "tags": tags,
        "color_boards": [{"board_id": b["board_id"], "format": b["format"], "page_file": b["page_file"],
                          "page_no": b["page_no"], "anchor_ids": [a["tag_id"] for a in b["anchors"]]} for b in boards],
    }


def write_scene_csv(tags: List[dict], path: Path):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["tag_id", "group", "page_code", "sub_code", "pdf_file", "pdf_page", "character", "call_name",
                    "work", "black_mm", "quiet_mm", "outer_mm", "planned_location", "status"])
        for t in tags:
            ch = t["character"]
            w.writerow([t["tag_id"], t["group"], t["page_code"], t["sub_code"], t["pdf_file"], t["pdf_page"],
                        ch["name"], ch["call"], ch["work"], t["black_mm"], t["quiet_mm"], t["outer_mm"], "", "未贴"])


def write_xlsx(pages: List[dict], tags: List[dict], boards: List[dict], path: Path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    wb = Workbook()
    ws = wb.active
    ws.title = "总览"
    FONT_CN = "Microsoft YaHei"
    title_font = Font(name=FONT_CN, size=16, bold=True, color="111111")
    h2_font = Font(name=FONT_CN, size=11, bold=True, color="111111")
    body_font = Font(name=FONT_CN, size=9.5, color="222222")
    small_font = Font(name=FONT_CN, size=8.5, color="555555")
    header_font = Font(name=FONT_CN, size=9, bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="111111")
    accent_fill = PatternFill("solid", fgColor="EFEFEF")
    thin = Side(style="thin", color="D0D0D0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_header(ws_, row, ncols):
        for col in range(1, ncols + 1):
            cell = ws_.cell(row=row, column=col)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        ws_.row_dimensions[row].height = 30

    def style_body(ws_, first_row, last_row, ncols, wrap_cols=()):
        for r in range(first_row, last_row + 1):
            for col in range(1, ncols + 1):
                cell = ws_.cell(row=r, column=col)
                cell.font = body_font
                cell.border = border
                cell.alignment = Alignment(vertical="center", wrap_text=(col in wrap_cols))

    def add_table(ws_, name, ref):
        tab = Table(displayName=name, ref=ref)
        tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True, showColumnStripes=False)
        ws_.add_table(tab)

    ws.sheet_view.showGridLines = False
    ws["A1"] = "AprilTag 36h11 打印包 · 总表"
    ws["A1"].font = title_font
    ws.merge_cells("A1:F1")
    ws["A2"] = f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}　|　Tag family：tag36h11（0–586）　|　所有尺寸单位：mm"
    ws["A2"].font = small_font
    ws.merge_cells("A2:F2")

    ws["A4"] = "一、这套包里有什么"
    ws["A4"].font = h2_font
    summary_rows = [
        ("A3 黑白单码", "01_A3_BW_Tags_30p.pdf", "30 页 × 1 码", "黑边 200 / 白边 25", "ID 000–029", "A3-01 ～ A3-30"),
        ("A4 黑白单码", "02_A4_BW_Tags_52p.pdf（第 1–42 页）", "42 页 × 1 码", "黑边 140 / 白边 17.5", "ID 030–071", "A4-01 ～ A4-42"),
        ("A4 可裁剪小码", "02_A4_BW_Tags_52p.pdf（第 43–52 页）", "10 页 × 12 码", "黑边 40 / 白边 5 / 外框 50", "ID 072–191", "A4-S01-01 ～ A4-S10-12"),
        ("A3 彩色校准板", "03_A3_ColorCal_3p.pdf", "3 页 × 4 锚点", "锚点黑边 32 / 外框 40", "锚点 ID 500–511", "CC-A3-01 ～ CC-A3-03"),
        ("A4 便携色板", "04_A4_ColorCal_5p.pdf", "5 页 × 4 锚点", "锚点黑边 24 / 外框 30", "锚点 ID 512–531", "CC-A4-01 ～ CC-A4-05"),
    ]
    headers = ["类别", "打印文件 / 页码", "页数与数量", "标签尺寸（mm）", "Tag ID 段", "纸页编号"]
    for j, h in enumerate(headers, 1):
        ws.cell(row=5, column=j, value=h)
    style_header(ws, 5, 6)
    for i, row in enumerate(summary_rows, 6):
        for j, v in enumerate(row, 1):
            ws.cell(row=i, column=j, value=v)
    style_body(ws, 6, 10, 6, wrap_cols=(2, 3, 4))
    ws.auto_filter.ref = "A5:F10"

    ws["A12"] = "二、ID 与命名规则"
    ws["A12"].font = h2_font
    notes = [
        "1. 场景 Tag 每个 ID 只用一次：0–191 共 192 个；色板锚点单独占用 500–531 共 32 个；532–586 预留给测试/补印。",
        "2. 纸页编号（A3-07 / A4-12 / A4-S03）和角色名（丰川祥子 / 小祥）都可以用来查表；scripts/lookup.py 支持编号、角色名、称呼、别名和罗马音模糊匹配。",
        "3. A4 小码每页 12 枚，子码 A4-Sxx-01 ～ -12 共用该页的角色名；裁剪线在 1 mm 裁切余量外，沿虚线剪开即可保留 5 mm 白边。",
        "4. 色板每张的 4 个锚点 ID 唯一，检测脚本据此识别板号和朝向；3 张 A3 是主色板，5 张 A4 是便携色板。",
        "5. A3 / A4 可以混用，但软件里必须按每个 ID 的真实黑边尺寸（200 / 140 / 40）填，不能只填一个全局 tag_size。",
    ]
    r = 13
    for n in notes:
        ws.cell(row=r, column=1, value=n).font = body_font
        ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        ws.row_dimensions[r].height = 30
        r += 1

    ws["A20"] = "三、打印与使用要点"
    ws["A20"].font = h2_font
    notes2 = [
        "• 打印：单面、100% 实际大小、关闭“适应页面”；A3/A4 页边已留足 ≥ 10 mm，不要加边框或再次缩放。",
        "• 黑白 PDF 是纯 K 版，按黑版/灰度输出；彩色 PDF 才彩色输出，色板关闭自动调色。",
        "• 纸张：哑光、优先 160–200g；薄纸务必贴 KT 板 / 泡沫板 / 硬卡纸再上墙；不要覆亮膜。",
        "• 现场：先按 16–24 张 A3 布点（A3-01～04 可作主基准墙候选），其余作补点/备份；每贴一张，在「全部Tag_192」里登记位置与状态。",
        "• 色板：所有设备拍同一张实体色板；不要 A3 / A4 混着校同一组数据；拍 RAW、避免反光、固定曝光与白平衡。",
    ]
    r = 21
    for n in notes2:
        ws.cell(row=r, column=1, value=n).font = body_font
        ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        ws.row_dimensions[r].height = 28
        r += 1
    widths = [22, 42, 23, 27, 20, 26]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A4"

    # ---- 打印页_82 ----
    ws2 = wb.create_sheet("打印页_82")
    ws2.sheet_view.showGridLines = False
    ws2["A1"] = "打印页总表（82 张纸：30 A3 + 42 A4 单码 + 10 A4 拼版）"
    ws2["A1"].font = title_font
    ws2.merge_cells("A1:N1")
    heads2 = ["序号", "组别", "打印文件", "PDF页码", "纸页编号", "角色名", "现场称呼", "作品", "Tag ID 范围 / 子码",
              "标签数", "黑边 mm", "白边 mm", "贴放位置（自己填）", "状态"]
    for j, h in enumerate(heads2, 1):
        ws2.cell(row=3, column=j, value=h)
    style_header(ws2, 3, len(heads2))
    for i, p in enumerate(pages, 4):
        ch = p["character"]
        id_text = f"{p['tag_ids'][0]:03d}" if len(p["tag_ids"]) == 1 else f"{p['tag_ids'][0]:03d}–{p['tag_ids'][-1]:03d}（12 枚）"
        vals = [i - 3, p["group"], p["pdf_file"], p["pdf_page"], p["code"], ch["name"], ch["call"], ch["work"],
                id_text, len(p["tag_ids"]), p["black_mm"], p["quiet_mm"], "", "未贴"]
        for j, v in enumerate(vals, 1):
            ws2.cell(row=i, column=j, value=v)
    last2 = 3 + len(pages)
    style_body(ws2, 4, last2, len(heads2), wrap_cols=(3, 8, 9, 13))
    add_table(ws2, "T_Pages", f"A3:N{last2}")
    ws2.freeze_panes = "C4"
    ws2.auto_filter.ref = f"A3:N{last2}"
    for col, w in zip("ABCDEFGHIJKLMN", [6, 10, 26, 8, 10, 12, 9, 34, 18, 7, 8, 8, 28, 8]):
        ws2.column_dimensions[col].width = w

    # ---- 全部Tag_192 ----
    ws3 = wb.create_sheet("全部Tag_192")
    ws3.sheet_view.showGridLines = False
    ws3["A1"] = "全部场景 Tag（192 枚；可按组别 / 角色 / ID 筛选）"
    ws3["A1"].font = title_font
    ws3.merge_cells("A1:R1")
    heads3 = ["序号", "Tag ID", "组别", "纸页编号", "子码", "打印文件", "PDF页码", "角色名", "现场称呼", "作品",
              "别名（模糊搜索用）", "黑边 mm", "白边 mm", "外框 mm", "贴放位置（自己填）", "状态", "备注", "角色名/编号可查"]
    for j, h in enumerate(heads3, 1):
        ws3.cell(row=3, column=j, value=h)
    style_header(ws3, 3, len(heads3))
    for i, t in enumerate(tags, 4):
        ch = t["character"]
        note = "主基准墙候选" if t["tag_id"] in (0, 1, 2, 3) else ""
        vals = [i - 3, t["tag_id"], t["group"], t["page_code"], "" if t["sub_code"] == t["page_code"] else t["sub_code"],
                t["pdf_file"], t["pdf_page"], ch["name"], ch["call"], ch["work"], " / ".join(ch["aliases"]),
                t["black_mm"], t["quiet_mm"], t["outer_mm"], "", "未贴", note, "是"]
        for j, v in enumerate(vals, 1):
            ws3.cell(row=i, column=j, value=v)
    last3 = 3 + len(tags)
    style_body(ws3, 4, last3, len(heads3), wrap_cols=(6, 10, 11, 15))
    add_table(ws3, "T_Tags", f"A3:R{last3}")
    ws3.freeze_panes = "D4"
    ws3.auto_filter.ref = f"A3:R{last3}"
    for col, w in zip("ABCDEFGHIJKLMNOPQR", [6, 8, 10, 10, 12, 26, 8, 12, 9, 34, 46, 9, 9, 9, 28, 8, 16, 12]):
        ws3.column_dimensions[col].width = w

    # ---- 色板_8 ----
    ws4 = wb.create_sheet("色板_8")
    ws4.sheet_view.showGridLines = False
    ws4["A1"] = "彩色校准板（3 张 A3 主色板 + 5 张 A4 便携色板）"
    ws4["A1"].font = title_font
    ws4.merge_cells("A1:L1")
    heads4 = ["序号", "板号", "类型", "打印文件", "PDF页码", "纸张", "锚点 ID（TL/TR/BR/BL）", "锚点黑边 mm",
              "色块布局", "用途", "建议拍摄方式", "状态"]
    for j, h in enumerate(heads4, 1):
        ws4.cell(row=3, column=j, value=h)
    style_header(ws4, 3, len(heads4))
    for i, b in enumerate(boards, 4):
        ids = "/".join(str(a["tag_id"]) for a in b["anchors"])
        vals = [i - 3, b["board_id"], "A3 主色板" if b["format"] == "A3" else "A4 便携色板", b["page_file"],
                b["page_no"], b["format"], ids, b["anchor_black_mm"], "24 色 + 12 灰阶 + 6 饱和色",
                "多设备相对色彩校准（CCM/LUT）" if b["format"] == "A3" else "房间内便携拍摄 / 辅校",
                "正面、充满画面、避免反光、固定曝光与白平衡、RAW", "未用"]
        for j, v in enumerate(vals, 1):
            ws4.cell(row=i, column=j, value=v)
    last4 = 3 + len(boards)
    style_body(ws4, 4, last4, len(heads4), wrap_cols=(4, 9, 10, 11))
    add_table(ws4, "T_ColorBoards", f"A3:L{last4}")
    for col, w in zip("ABCDEFGHIJKL", [6, 12, 14, 26, 8, 7, 22, 11, 26, 30, 40, 8]):
        ws4.column_dimensions[col].width = w
    ws4["A15"] = "提示：同一组数据只用同一张实体色板拍完所有设备；A3 与 A4 色板之间可能有打印色差，不要混用。色块的 sRGB 标称值只是参考，自动采样脚本见 scripts/colorcal_sample.py。"
    ws4["A15"].font = small_font
    ws4["A15"].alignment = Alignment(wrap_text=True)
    ws4.merge_cells("A15:L15")
    ws4.row_dimensions[15].height = 32

    # ---- 校验报告 placeholder ----
    ws5 = wb.create_sheet("校验报告")
    ws5.sheet_view.showGridLines = False
    ws5["A1"] = "PDF 渲染解码校验（由 scripts/detect_verify.py 写入）"
    ws5["A1"].font = title_font
    ws5.merge_cells("A1:I1")
    ws5["A3"] = "尚未运行校验。生成后执行：python scripts/detect_verify.py"
    ws5["A3"].font = body_font
    ws5.merge_cells("A3:I3")

    wb.save(path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    pages, tags = build_pages_and_tags()
    boards = build_color_boards()

    # self-check every ID we use
    for tid in list(range(192)) + list(range(500, 532)):
        check_marker_id(tid)

    p_a3 = [p for p in pages if p["group"] == "A3单码"]
    p_a4 = [p for p in pages if p["group"] in ("A4单码", "A4小码")]
    c_a3 = [b for b in boards if b["format"] == "A3"]
    c_a4 = [b for b in boards if b["format"] == "A4"]

    build_a3_bw(p_a3, BASE_DIR / "01_A3_BW_Tags_30p.pdf")
    build_a4_bw(p_a4, BASE_DIR / "02_A4_BW_Tags_52p.pdf")
    build_color_pdf(c_a3, BASE_DIR / "03_A3_ColorCal_3p.pdf", "A3")
    build_color_pdf(c_a4, BASE_DIR / "04_A4_ColorCal_5p.pdf", "A4")
    build_guide_pdf(BASE_DIR / "00_Print_Shop_Instructions.pdf")

    color_manifest = {
        "version": "1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "family": TAG_FAMILY,
        "coordinate_system": "millimetres, origin = top-left of page, x right, y down",
        "sampling": {"sample_fraction": 0.50, "note": "median RGB over the central 50% x 50% of each patch"},
        "boards": boards,
    }
    write_json(MANIFEST_DIR / "colorcal_manifest.json", color_manifest)
    write_json(MANIFEST_DIR / "registry.json", registry_obj(pages, tags, boards))
    write_scene_csv(tags, MANIFEST_DIR / "scene_tags.csv")
    write_xlsx(pages, tags, boards, MANIFEST_DIR / "AprilTag_Manifest.xlsx")

    print(f"Generated {len(pages)} scene pages / {len(tags)} scene tags / {len(boards)} color boards")
    print("PDFs:")
    for f in sorted(BASE_DIR.glob("*.pdf")):
        print(" ", f.name, f.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
