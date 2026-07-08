#!/usr/bin/env python3
"""Fetch and parse a client's sitemap.xml (including sitemap INDEX files) into a
link map JSON used for image -> landing-page matching.

Usage:
    python3 scripts/fetch_sitemap.py --client clients/beyond-stem-cells.yaml

Writes: output/<client-slug>-link-map.json
    {
      "source": "<sitemap url>",
      "pages": ["https://.../peptide-therapy/", ...],   # every live URL found
      "hints": { "<key>": "<url>", ... }                # link_map_hint from config
    }

Matching (done in generate_posts.py) prefers the most specific live URL whose slug
tokens overlap the detected service, falling back to hint entries, then homepage.
If the sitemap can't be fetched, the hint map alone is used (with a warning).
"""
import argparse
import json
import re
import sys
import os
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(__file__))
from common import load_client, output_path, http_get  # noqa: E402

NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def parse_sitemap(url: str, seen: set, depth: int = 0) -> list[str]:
    if url in seen or depth > 3:
        return []
    seen.add(url)
    try:
        raw = http_get(url)
    except Exception as e:  # noqa: BLE001
        print(f"WARN: could not fetch {url}: {e}", file=sys.stderr)
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"WARN: {url} is not valid XML: {e}", file=sys.stderr)
        return []

    tag = root.tag.split("}")[-1]
    urls: list[str] = []
    if tag == "sitemapindex":  # recurse into child sitemaps
        for loc in root.findall(".//sm:sitemap/sm:loc", NS):
            urls.extend(parse_sitemap(loc.text.strip(), seen, depth + 1))
    elif tag == "urlset":
        urls.extend(loc.text.strip() for loc in root.findall(".//sm:url/sm:loc", NS))
    return urls


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--client", required=True)
    args = ap.parse_args()

    cfg = load_client(args.client)
    sitemap_url = cfg["client"].get("sitemap")
    hints = cfg.get("link_map_hint", {}) or {}

    pages: list[str] = []
    if sitemap_url:
        pages = sorted(set(parse_sitemap(sitemap_url, set())))
        # keep only html-ish page URLs, drop media entries
        pages = [p for p in pages if not re.search(r"\.(jpe?g|png|gif|webp|pdf|xml)$", p, re.I)]

    if not pages:
        print("WARN: no live sitemap pages retrieved — link matching will use "
              "link_map_hint only.", file=sys.stderr)

    out = output_path(cfg, "link-map.json")
    with open(out, "w") as fh:
        json.dump({"source": sitemap_url, "pages": pages, "hints": hints}, fh, indent=2)
    print(f"Wrote {len(pages)} live pages + {len(hints)} hints -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
