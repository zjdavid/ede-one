#!/usr/bin/env python3
"""Scaffold a new deck in decks/<slug>/."""

from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECKS_DIR = ROOT / "decks"


def main() -> int:
    if len(sys.argv) < 3:
        print('Usage: python3 scripts/new_deck.py <slug> "<Title>"')
        return 1

    slug = re.sub(r"[^a-z0-9-]+", "-", sys.argv[1].lower()).strip("-")
    title = sys.argv[2].strip()
    if not slug or not title:
        print("Error: slug and title must be non-empty.")
        return 1

    deck_dir = DECKS_DIR / slug
    if deck_dir.exists():
        print(f"Error: deck '{slug}' already exists at {deck_dir}")
        return 1

    today = datetime.date.today()
    deck_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "slug": slug,
        "title": title,
        "summary": "在这里填写本场分享的核心摘要（将显示在阅读页顶部与社交分享卡片中）。",
        "date": today.isoformat(),
        "dateDisplay": f"{today.year}年{today.month}月{today.day}日",
        "category": "公开分享",
        "venue": "待填写场次",
        "audience": "目标读者",
        "tags": ["标签一", "标签二"],
        "chapters": [
            {"id": "part-1", "label": "一、开篇"},
            {"id": "part-2", "label": "二、核心观点"},
        ],
    }
    (deck_dir / "deck.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    starter_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>{title}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@700;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="deck.css">
</head>
<body>
<div id="stage">

  <section class="slide theme-deep" data-title="{title}" data-chapter="part-1" data-steps="1">
    <div class="eyebrow">公开分享</div>
    <h1>{title}</h1>
    <p class="lead" data-in="1">在这里写一句开场副标题，点明本场分享的核心问题。</p>
    <aside class="say">
      <p>开场白：欢迎来到今天的分享。按右方向键或空格可以推进下一步。</p>
      <p>副标题出现后的补充说明，按 N 可以在右侧打开提词器。</p>
    </aside>
  </section>

  <section class="slide" data-title="核心论点与对比" data-chapter="part-2" data-steps="2">
    <div class="eyebrow">01 · 核心论点</div>
    <h2>用纸色底呈现证据与拆解</h2>
    <div class="cols-2">
      <div class="card accent-top" data-in="1">
        <div class="card-kicker">视角 A</div>
        <h3>第一个要点</h3>
        <p>把具体事实、数据或案例写在这里。</p>
      </div>
      <div class="card warn-top" data-in="2">
        <div class="card-kicker">视角 B</div>
        <h3>第二个要点</h3>
        <p>通过对比让读者一眼抓住关键差异。</p>
      </div>
    </div>
    <aside class="say">
      <p>先看左边第一个要点。</p>
      <p>再对照右边第二个要点，两者放在一起就能看清取舍。</p>
    </aside>
  </section>

  <section class="slide theme-ink" data-title="总结" data-chapter="part-2" data-steps="1">
    <div class="eyebrow">尾声</div>
    <h1>用墨色底收束<span class="em-gold">核心结论</span>。</h1>
    <p class="lead" data-in="1">谢谢聆听。</p>
    <aside class="say">
      <p>最后用一句话总结今天的全部内容。谢谢大家！</p>
    </aside>
  </section>

</div>
<script src="deck.js"></script>
</body>
</html>
"""
    (deck_dir / "slides.html").write_text(starter_html, encoding="utf-8")
    print(f"✓ Created new deck at {deck_dir}")
    print(f"  Edit: {deck_dir / 'slides.html'}")
    print("  Build: npm run build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
