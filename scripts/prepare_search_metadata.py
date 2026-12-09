#!/usr/bin/env python3
"""Make the static Terrace Archive catalogue search-engine ready.

The catalogue is exported HTML, so this script applies deterministic metadata to
all public pages and Product JSON-LD only to orderable item detail pages.
"""

from __future__ import annotations

import argparse
from html import escape, unescape
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://terracearchive.com"
HTML_FILES = sorted(ROOT.glob("*.html"))

ROBOTS_TAG = re.compile(r"\n?\s*<meta\s+name=[\"']robots[\"'][^>]*>\s*", re.I)
DESCRIPTION_TAG = re.compile(r"\n?\s*<meta\s+name=[\"']description[\"'][^>]*>\s*", re.I)
CANONICAL_TAG = re.compile(r"\n?\s*<link\s+rel=[\"']canonical[\"'][^>]*>\s*", re.I)
PRODUCT_JSON = re.compile(r"\n?\s*<script type=[\"']application/ld\+json[\"'] data-terrace-product>.*?</script>\s*", re.I | re.S)
OG_DESCRIPTION = re.compile(r"<meta\s+property=[\"']og:description[\"']\s+content=[\"'](.*?)[\"']\s*/?>", re.I)
PAGE_TITLE = re.compile(r"<title>(.*?)</title>", re.I | re.S)
ITEM_ID = re.compile(r'<div class="card-id">\s*([^<]+?)\s*</div>', re.I)
DETAIL_TITLE = re.compile(r'<h2 class="detail-title">\s*(.*?)\s*</h2>', re.I | re.S)
PRICE = re.compile(r'<span class="amt">£\s*([0-9]+(?:\.[0-9]{1,2})?)</span>', re.I)
BUY_LINK = re.compile(r'mailto:terracearchive@icloud\.com\?', re.I)
TAGS = re.compile(r"<[^>]+>")


def plain(fragment: str) -> str:
    return " ".join(unescape(TAGS.sub("", fragment)).split())


def page_url(page: Path) -> str:
    return BASE_URL + ("/" if page.name == "index.html" else f"/{page.name}")


def description_for(text: str) -> str:
    og = OG_DESCRIPTION.search(text)
    if og:
        return plain(og.group(1))[:155]
    title = PAGE_TITLE.search(text)
    return plain(title.group(1) if title else "Terrace Archive football programmes, tickets and memorabilia")[:155]


def product_schema(page: Path, text: str, description: str) -> dict | None:
    item_id = ITEM_ID.search(text)
    title = DETAIL_TITLE.search(text)
    price = PRICE.search(text)
    if not (item_id and title and price and BUY_LINK.search(text)):
        return None
    item = plain(item_id.group(1)).upper()
    name = plain(title.group(1))
    return {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": name,
        "sku": item,
        "description": description,
        "image": f"{BASE_URL}/assets/images/{item}.jpg",
        "url": page_url(page),
        "offers": {
            "@type": "Offer",
            "url": page_url(page),
            "priceCurrency": "GBP",
            "price": price.group(1),
            "availability": "https://schema.org/InStock",
        },
    }


def transform(page: Path, original: str) -> str:
    text = PRODUCT_JSON.sub("", CANONICAL_TAG.sub("", DESCRIPTION_TAG.sub("", ROBOTS_TAG.sub("", original))))
    description = description_for(text)
    schema = product_schema(page, text, description)
    tags = (
        f'  <meta name="description" content="{escape(description, quote=True)}" />\n'
        f'  <link rel="canonical" href="{page_url(page)}" />\n'
    )
    if schema:
        payload = json.dumps(schema, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        tags += f'  <script type="application/ld+json" data-terrace-product>{payload}</script>\n'
    insertion = re.search(r"\s*<meta\s+name=[\"']viewport[\"'][^>]*>", text, re.I)
    if not insertion:
        raise RuntimeError(f"Missing viewport meta tag: {page.name}")
    text = text[: insertion.end()] + "\n" + tags.rstrip("\n") + text[insertion.end() :]
    return text.replace(
        "Terrace Archive &middot; private catalogue link, not indexed for search engines.",
        "Terrace Archive &middot; football programmes, tickets and memorabilia.",
    )


def write_sitemap() -> None:
    urls = "\n".join(f"  <url><loc>{page_url(page)}</loc></url>" for page in HTML_FILES)
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>\n",
        encoding="utf-8",
    )
    (ROOT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: https://terracearchive.com/sitemap.xml\n",
        encoding="utf-8",
    )


def check() -> None:
    errors: list[str] = []
    product_count = 0
    for page in HTML_FILES:
        text = page.read_text(encoding="utf-8")
        if "noindex" in text.lower():
            errors.append(f"noindex remains: {page.name}")
        if '<meta name="description"' not in text:
            errors.append(f"missing description: {page.name}")
        if f'<link rel="canonical" href="{page_url(page)}"' not in text:
            errors.append(f"missing/wrong canonical: {page.name}")
        if "data-terrace-product" in text:
            product_count += 1
    sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8") if (ROOT / "sitemap.xml").exists() else ""
    if sitemap.count("<url><loc>") != len(HTML_FILES):
        errors.append("sitemap URL count does not match public HTML count")
    if "Sitemap: https://terracearchive.com/sitemap.xml" not in (ROOT / "robots.txt").read_text(encoding="utf-8"):
        errors.append("robots.txt does not reference sitemap")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(HTML_FILES)} public pages; {product_count} orderable Product records; sitemap and robots.txt valid.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check()
        return
    for page in HTML_FILES:
        page.write_text(transform(page, page.read_text(encoding="utf-8")), encoding="utf-8")
    write_sitemap()
    check()


if __name__ == "__main__":
    main()
