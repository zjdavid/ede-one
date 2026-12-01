#!/usr/bin/env python3
"""
Deck Studio Build Pipeline
Single source of truth (decks/<slug>/slides.html + deck.json) ->
  1. dist/decks/<slug>/slides/        (Fullscreen interactive PPT + teleprompter)
  2. dist/deck-slides/<slug>/NN.webp  (Auto-captured 16:9 final-state screenshots + og.jpg)
  3. dist/decks/<slug>/index.html     (Editorial static reader page with TOC & speaker notes)
  4. dist/decks/index.html & dist/index.html (Catalog index page)
"""

from __future__ import annotations

import argparse
import functools
import html
import http.server
import io
import json
import os
import shutil
import socketserver
import sys
import threading
import time
from pathlib import Path
from typing import Any

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DECKS_DIR = ROOT / "decks"
ENGINE_DIR = ROOT / "engine"
TEMPLATES_DIR = ROOT / "templates"
DIST_DIR = ROOT / "dist"
SITE_CONFIG_PATH = ROOT / "site.config.json"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_static_server(directory: Path) -> tuple[ThreadedHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = ThreadedHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def find_browser_executable() -> str | None:
    for candidate in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def render_template(template_text: str, mapping: dict[str, str]) -> str:
    out = template_text
    for key, val in mapping.items():
        out = out.replace(f"{{{{{key}}}}}", val)
    return out


def discover_decks(only_slug: str | None = None) -> list[dict[str, Any]]:
    decks = []
    if not DECKS_DIR.exists():
        return decks
    for meta_path in sorted(DECKS_DIR.glob("*/deck.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        slug = meta.get("slug") or meta_path.parent.name
        meta["slug"] = slug
        meta["_dir"] = meta_path.parent
        if only_slug and slug != only_slug:
            continue
        decks.append(meta)
    decks.sort(key=lambda d: d.get("date", ""), reverse=True)
    return decks


def stage_slides_bundle(deck: dict[str, Any]) -> Path:
    slug = deck["slug"]
    src_dir: Path = deck["_dir"]
    slides_out = DIST_DIR / "decks" / slug / "slides"
    slides_out.mkdir(parents=True, exist_ok=True)

    shutil.copy2(src_dir / "slides.html", slides_out / "index.html")
    shutil.copy2(ENGINE_DIR / "deck.css", slides_out / "deck.css")
    shutil.copy2(ENGINE_DIR / "deck.js", slides_out / "deck.js")

    src_assets = src_dir / "assets"
    if src_assets.exists() and src_assets.is_dir():
        dst_assets = slides_out / "assets"
        if dst_assets.exists():
            shutil.rmtree(dst_assets)
        shutil.copytree(src_assets, dst_assets)

    return slides_out


def capture_and_extract(
    browser_page: Any,
    port: int,
    deck: dict[str, Any],
    skip_shots: bool = False,
) -> list[dict[str, Any]]:
    slug = deck["slug"]
    shots_dir = DIST_DIR / "deck-slides" / slug
    shots_dir.mkdir(parents=True, exist_ok=True)

    url = f"http://127.0.0.1:{port}/decks/{slug}/slides/?capture=1"
    browser_page.goto(url, wait_until="domcontentloaded")
    browser_page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
    browser_page.wait_for_timeout(120)

    count: int = browser_page.evaluate("() => window.deckAPI ? window.deckAPI.count : 0")
    if count <= 0:
        raise RuntimeError(f"Deck '{slug}' has no slides or failed to initialize window.deckAPI")

    extracted: list[dict[str, Any]] = []
    stage_loc = browser_page.locator("#stage")

    for i in range(count):
        browser_page.evaluate("(idx) => window.deckShowFinal(idx)", i)
        browser_page.wait_for_timeout(50)

        info = browser_page.evaluate(
            """(idx) => {
              const s = document.querySelectorAll('#stage .slide')[idx];
              const title = s.dataset.title
                || (s.querySelector('h1, h2') ? s.querySelector('h1, h2').innerText.replace(/\\s+/g, ' ').trim() : `第 ${idx + 1} 页`);
              const chapter = s.dataset.chapter || '';
              const notes = [...s.querySelectorAll('.say p')]
                .map(p => p.innerText.trim())
                .filter(Boolean);

              const clone = s.cloneNode(true);
              clone.querySelectorAll('.say, script, style, .hand-svg').forEach(el => el.remove());
              const rawLines = clone.innerText
                .split(/\\n+/)
                .map(t => t.replace(/\\s+/g, ' ').trim())
                .filter(Boolean);
              const textLines = [...new Set(rawLines)];

              const links = [...s.querySelectorAll('a[href]')]
                .map(a => ({ text: a.innerText.replace(/\\s+/g, ' ').trim(), href: a.href }))
                .filter(l => l.href && /^https?:/i.test(l.href));

              return { index: idx + 1, title, chapter, notes, textLines, links };
            }""",
            i,
        )

        num = f"{i + 1:02d}"
        webp_path = shots_dir / f"{num}.webp"

        if not skip_shots or not webp_path.exists():
            png_bytes = stage_loc.screenshot(type="png")
            img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
            img_resized = img.resize((1600, 900), Image.Resampling.LANCZOS)
            img_resized.save(webp_path, format="WEBP", quality=88, method=6)

            if i == 0:
                og_img = img.resize((1200, 675), Image.Resampling.LANCZOS)
                top = (675 - 630) // 2
                og_crop = og_img.crop((0, top, 1200, top + 630))
                og_crop.save(shots_dir / "og.jpg", format="JPEG", quality=88, optimize=True)

        info["imgPath"] = f"/deck-slides/{slug}/{num}.webp"
        extracted.append(info)

    return extracted


def build_nav_html(site: dict[str, Any]) -> str:
    items = site.get("nav", [])
    return "".join(f'<a href="{esc(item["href"])}">{esc(item["label"])}</a>' for item in items)


def build_reader_page(
    site: dict[str, Any],
    deck: dict[str, Any],
    slides: list[dict[str, Any]],
    all_decks: list[dict[str, Any]],
    template_text: str,
) -> Path:
    slug = deck["slug"]
    chapters = deck.get("chapters", [])
    chapter_map = {c["id"]: c["label"] for c in chapters}

    # First slide index per chapter for sticky TOC chapter links
    chapter_first_slide: dict[str, int] = {}
    for s in slides:
        cid = s["chapter"]
        if cid and cid not in chapter_first_slide:
            chapter_first_slide[cid] = s["index"]

    chapter_links_html = "".join(
        f'<a href="#slide-{chapter_first_slide[c["id"]]}" data-chapter="{esc(c["id"])}">{esc(c["label"])}</a>'
        for c in chapters
        if c["id"] in chapter_first_slide
    )

    toc_items_html = "".join(
        f'<li><a href="#slide-{s["index"]}"><span>{s["index"]:02d}</span><span>{esc(s["title"])}</span></a></li>'
        for s in slides
    )

    slides_html_parts = []
    for s in slides:
        idx = s["index"]
        has_script = bool(s["notes"])
        cls = "slide with-script" if has_script else "slide no-script"
        chap_id = s["chapter"]
        chap_label = chapter_map.get(chap_id, "")
        kicker_extra = f" · {esc(chap_label)}" if chap_label else ""

        notes_html = ""
        if has_script:
            ps = "".join(f"<p>{esc(p)}</p>" for p in s["notes"])
            notes_html = f'<div class="script"><div class="script-label">讲稿</div>{ps}'
            if s["textLines"]:
                lines = "".join(f"<p>{esc(line)}</p>" for line in s["textLines"])
                notes_html += f'<details class="text"><summary>本页文字</summary><div class="lines">{lines}</div></details>'
            if s["links"]:
                lks = "".join(
                    f'<a href="{esc(l["href"])}" target="_blank" rel="noopener">{esc(l["text"] or l["href"])}</a>'
                    for l in s["links"]
                )
                notes_html += f'<div class="links"><span>本页链接</span>{lks}</div>'
            notes_html += "</div>"

        loading = "eager" if idx <= 2 else "lazy"
        figure_html = (
            f'<figure>'
            f'<a class="shot" href="./slides/#{idx}.0" title="在幻灯片中打开第 {idx} 页">'
            f'<img src="{s["imgPath"]}" alt="第 {idx} 页：{esc(s["title"])}" width="1600" height="900" loading="{loading}">'
            f'</a>'
            f'</figure>'
        )

        slides_html_parts.append(
            f'<article id="slide-{idx}" class="{cls}" data-chapter="{esc(chap_id)}">'
            f'<div class="slide-kicker"><b>{idx:02d}</b>{kicker_extra}</div>'
            f'<h2>{esc(s["title"])}</h2>'
            f'<div class="slide-body">{figure_html}{notes_html}</div>'
            f'</article>'
        )

    other_decks = [d for d in all_decks if d["slug"] != slug][:3]
    related_html = ""
    if other_decks:
        cards = "".join(
            f'<a class="related-card" href="/decks/{esc(d["slug"])}/">'
            f'<b>{esc(d["title"])}</b>'
            f'<span>{esc(d.get("venue", ""))} · {esc(d.get("dateDisplay", d.get("date", "")))}</span>'
            f'</a>'
            for d in other_decks
        )
        related_html = f'<section class="related"><h3>相关课件</h3><div class="related-grid">{cards}</div></section>'

    kicker_parts = [p for p in [deck.get("category"), deck.get("venue"), deck.get("dateDisplay") or deck.get("date")] if p]
    hero_kicker = "".join(f"<span>{esc(p)}</span>" for p in kicker_parts)

    facts_parts = []
    if deck.get("audience"):
        facts_parts.append(f"面向：{deck['audience']}")
    facts_parts.append(f"{len(slides)} 页")
    if deck.get("tags"):
        facts_parts.append(" · ".join(deck["tags"]))
    hero_facts = " · ".join(facts_parts)

    base_url = site.get("baseUrl", "").rstrip("/")
    canonical_url = f"{base_url}/decks/{slug}/"
    og_image_url = f"{base_url}/deck-slides/{slug}/og.jpg"

    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": deck["title"],
            "description": deck.get("summary", ""),
            "datePublished": deck.get("date", ""),
            "inLanguage": "zh-CN",
            "author": {"@type": "Person", "name": site.get("author", "")},
            "image": og_image_url,
            "url": canonical_url,
        },
        ensure_ascii=False,
    )

    rendered = render_template(
        template_text,
        {
            "TITLE": esc(deck["title"]),
            "TITLE_ESC": esc(deck["title"]),
            "AUTHOR": esc(site.get("author", "")),
            "SITE_NAME": esc(site.get("siteName", "")),
            "SITE_NAME_ESC": esc(site.get("siteName", "")),
            "SUMMARY": esc(deck.get("summary", "")),
            "SUMMARY_ESC": esc(deck.get("summary", "")),
            "CANONICAL_URL": esc(canonical_url),
            "OG_IMAGE_URL": esc(og_image_url),
            "LOCALE": esc(site.get("locale", "zh_CN")),
            "DATE_ISO": esc(deck.get("date", "")),
            "THEME_COLOR": esc(site.get("themeColor", "#132a2e")),
            "COVER_IMG": f"/deck-slides/{slug}/01.webp",
            "JSON_LD": json_ld,
            "NAV_LINKS": build_nav_html(site),
            "HERO_KICKER": hero_kicker,
            "HERO_FACTS": esc(hero_facts),
            "CHAPTER_LINKS": chapter_links_html,
            "TOC_ITEMS": toc_items_html,
            "SLIDES_HTML": "\n".join(slides_html_parts),
            "RELATED_HTML": related_html,
            "FOOTER_NOTE": esc(site.get("footerNote", "")),
        },
    )

    out_path = DIST_DIR / "decks" / slug / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(rendered, encoding="utf-8")
    return out_path


def build_catalog_pages(
    site: dict[str, Any],
    decks_with_counts: list[tuple[dict[str, Any], int]],
    template_text: str,
) -> None:
    cards = []
    for deck, slide_count in decks_with_counts:
        slug = deck["slug"]
        meta_bits = [b for b in [deck.get("category"), deck.get("dateDisplay") or deck.get("date"), f"{slide_count} 页"] if b]
        cards.append(
            f'<article class="deck-card">'
            f'<a class="deck-thumb" href="/decks/{esc(slug)}/">'
            f'<img src="/deck-slides/{esc(slug)}/01.webp" alt="{esc(deck["title"])}" loading="lazy">'
            f'</a>'
            f'<div class="deck-body">'
            f'<div class="deck-meta">{esc(" · ".join(meta_bits))}</div>'
            f'<h2><a href="/decks/{esc(slug)}/">{esc(deck["title"])}</a></h2>'
            f'<p>{esc(deck.get("summary", ""))}</p>'
            f'<div class="deck-actions">'
            f'<a class="btn-read" href="/decks/{esc(slug)}/">阅读图文版</a>'
            f'<a class="btn-play" href="/decks/{esc(slug)}/slides/">▶ 播放幻灯片</a>'
            f'</div>'
            f'</div>'
            f'</article>'
        )

    rendered = render_template(
        template_text,
        {
            "SITE_NAME": esc(site.get("siteName", "")),
            "TAGLINE": esc(site.get("tagline", "")),
            "TAGLINE_ESC": esc(site.get("tagline", "")),
            "THEME_COLOR": esc(site.get("themeColor", "#132a2e")),
            "NAV_LINKS": build_nav_html(site),
            "DECK_CARDS": "\n".join(cards),
            "FOOTER_NOTE": esc(site.get("footerNote", "")),
        },
    )

    decks_index = DIST_DIR / "decks" / "index.html"
    decks_index.parent.mkdir(parents=True, exist_ok=True)
    decks_index.write_text(rendered, encoding="utf-8")

    # Root index mirrors catalog so opening / works seamlessly
    (DIST_DIR / "index.html").write_text(rendered, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Deck Studio static site.")
    parser.add_argument("--deck", help="Build only a specific deck slug")
    parser.add_argument("--skip-shots", action="store_true", help="Reuse existing WebP screenshots if present")
    args = parser.parse_args()

    t0 = time.time()
    site = json.loads(SITE_CONFIG_PATH.read_text(encoding="utf-8"))
    reader_tpl = (TEMPLATES_DIR / "reader.html").read_text(encoding="utf-8")
    index_tpl = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")

    all_decks = discover_decks()
    target_decks = discover_decks(args.deck) if args.deck else all_decks
    if not target_decks:
        print("No decks found to build.", file=sys.stderr)
        return 1

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    for deck in target_decks:
        stage_slides_bundle(deck)

    server, port = start_static_server(DIST_DIR)
    browser_exec = find_browser_executable()
    slide_counts: dict[str, int] = {}

    try:
        with sync_playwright() as p:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if browser_exec:
                launch_kwargs["executable_path"] = browser_exec
            browser = p.chromium.launch(**launch_kwargs)
            context = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page = context.new_page()

            for deck in target_decks:
                slug = deck["slug"]
                slides = capture_and_extract(page, port, deck, skip_shots=args.skip_shots)
                slide_counts[slug] = len(slides)
                build_reader_page(site, deck, slides, all_decks, reader_tpl)

                shots_dir = DIST_DIR / "deck-slides" / slug
                total_kb = sum(f.stat().st_size for f in shots_dir.glob("*.webp")) / 1024
                print(f"✓ Built deck '{slug}': {len(slides)} slides, {total_kb:.0f} KB WebP total")

            browser.close()
    finally:
        server.shutdown()

    # For catalog, count existing slides for any decks not rebuilt in --deck mode
    decks_with_counts = []
    for d in all_decks:
        s = d["slug"]
        cnt = slide_counts.get(s) or len(list((DIST_DIR / "deck-slides" / s).glob("[0-9][0-9].webp")))
        decks_with_counts.append((d, cnt))

    build_catalog_pages(site, decks_with_counts, index_tpl)
    print(f"✓ Built catalog index ({len(all_decks)} deck(s)) in {time.time() - t0:.2f}s -> {DIST_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
