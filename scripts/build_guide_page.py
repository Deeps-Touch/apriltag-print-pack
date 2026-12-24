#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render USAGE.md into docs/guide.html using the site's visual language."""

from __future__ import annotations

import re
from pathlib import Path

import markdown

BASE = Path(__file__).resolve().parent.parent
DOCS = BASE / "docs"
USAGE = BASE / "USAGE.md"
KIT = "AprilTag_ColorCal_Usage_Kit_2026-12-24.zip"


def main():
    text = USAGE.read_text(encoding="utf-8")
    # Strip the leading H1; the page header carries the title.
    text = re.sub(r"^# .*\n", "", text, count=1).lstrip()
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"], extension_configs={
        "toc": {"toc_depth": "2-3"},
    })
    body = md.convert(text)
    toc = md.toc

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>使用说明 · AprilTag 打印库 + ColorCal</title>
  <meta name="description" content="AprilTag 36h11 与 ColorCal 色板完整使用说明：打印验收、布点、Tag 检测、色板自动采样、CCM/LUT 拟合、给 AI Agent 的执行协议。">
  <meta name="theme-color" content="#141414">
  <link rel="icon" href="favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="styles.css">
</head>
<body class="guide-body">
  <header class="guide-header">
    <nav class="nav guide-nav" aria-label="主导航">
      <a class="brand" href="index.html" aria-label="回到 AprilTag 打印库">
        <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#ff5c35"/><rect x="6" y="6" width="6" height="6" fill="#141414"/><rect x="20" y="6" width="6" height="6" fill="#141414"/><rect x="6" y="20" width="6" height="6" fill="#141414"/><rect x="13" y="13" width="6" height="6" fill="#141414"/><rect x="20" y="20" width="6" height="6" fill="#141414"/></svg>
        <span class="brand-text">APRILTAG<em>.print</em></span>
      </a>
      <div class="nav-links" aria-label="站内导航">
        <a href="index.html">打印库</a>
        <a href="guide.html" class="is-active" aria-current="page">使用说明</a>
        <a href="compensation.html">打印补偿</a>
        <a href="https://github.com/Deeps-Touch/apriltag-print-pack" target="_blank" rel="noopener">GitHub 源码 <span aria-hidden="true">↗</span></a>
      </div>
      <a class="nav-dl" href="downloads/AprilTag_Print_Pack_2026-12-24.zip" download>整包下载 <span aria-hidden="true">↓</span></a>
    </nav>
    <div class="guide-top">
      <div>
        <span class="kicker">MANUAL / 使用说明</span>
        <h1>AprilTag 与色板，<br>到底怎么用。</h1>
        <p>一份给人类，也给 AI Agent 的完整说明：打印验收、室内布点、Tag 检测、色板采样、CCM/LUT 拟合，以及可直接执行的验收清单。</p>
        <div class="guide-top-actions">
          <a class="btn btn-primary" href="downloads/{KIT}" download>下载使用包 ZIP <span aria-hidden="true">↓</span></a>
          <a class="btn btn-ghost" href="compensation.html">打印小了？算补偿 <span aria-hidden="true">→</span></a>
          <a class="btn btn-ghost" href="AI_PROMPT.txt" target="_blank" rel="noopener">给 AI 的提示词 <span aria-hidden="true">↗</span></a>
          <a class="btn btn-ghost" href="index.html">← 回到打印库</a>
        </div>
      </div>
      <div class="guide-facts" aria-hidden="true">
        <div><b>192</b><span>唯一场景 Tag</span></div>
        <div><b>42</b><span>每张色板色块</span></div>
        <div><b>2</b><span>条链路：Tag / Color</span></div>
        <div><b>1</b><span>个使用包，离线可跑</span></div>
      </div>
    </div>
  </header>

  <main class="guide-shell">
    <details class="toc-box" open>
      <summary>本页目录</summary>
      {toc}
    </details>
    <article class="guide-doc">
      {body}
    </article>
    <div class="guide-cta">
      <div>
        <span class="kicker">READY TO PRINT?</span>
        <h2>要挑纸、下载或合并 PDF？</h2>
        <p>90 张纸按纸张、类型、角色名、编号任选；合并 PDF 会保留每页原始 A3 / A4 尺寸。</p>
      </div>
      <div class="guide-cta-actions">
        <a class="btn btn-primary" href="index.html">打开打印库 <span aria-hidden="true">→</span></a>
        <a class="btn btn-ghost-dark" href="downloads/AprilTag_Print_Pack_2026-12-24.zip" download>下载整包 ZIP <span aria-hidden="true">↓</span></a>
      </div>
    </div>
  </main>

  <footer class="footer">
    <div class="footer-main">
      <div>
        <a class="brand footer-brand" href="index.html">
          <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#ff5c35"/><rect x="6" y="6" width="6" height="6" fill="#141414"/><rect x="20" y="6" width="6" height="6" fill="#141414"/><rect x="6" y="20" width="6" height="6" fill="#141414"/><rect x="13" y="13" width="6" height="6" fill="#141414"/><rect x="20" y="20" width="6" height="6" fill="#141414"/></svg>
          <span class="brand-text">APRILTAG<em>.print</em></span>
        </a>
        <p>使用说明与工具包同步存放在 GitHub。发现文档与脚本不一致时，以仓库最新脚本和 manifest 为准。</p>
      </div>
      <div class="footer-links">
        <a href="index.html">打印库</a>
        <a href="compensation.html">打印补偿计算器</a>
        <a href="https://github.com/Deeps-Touch/apriltag-print-pack/blob/main/USAGE.md" target="_blank" rel="noopener">USAGE.md（GitHub）</a>
        <a href="https://github.com/Deeps-Touch/apriltag-print-pack" target="_blank" rel="noopener">GitHub 源码 ↗</a>
        <a href="downloads/{KIT}" download>使用包 ZIP ↓</a>
      </div>
    </div>
    <div class="footer-meta">
      <span>打印色板只用于相对色彩一致性校准，不是绝对色标。</span>
      <span>Generated 2026-12-24 · tag36h11</span>
    </div>
  </footer>
</body>
</html>
"""
    (DOCS / "guide.html").write_text(html, encoding="utf-8")
    # Also expose AI_PROMPT as plain text for browsers.
    (DOCS / "AI_PROMPT.txt").write_text((BASE / "AI_PROMPT.md").read_text(encoding="utf-8"), encoding="utf-8")
    print("wrote docs/guide.html", len(html), "chars")


if __name__ == "__main__":
    main()
