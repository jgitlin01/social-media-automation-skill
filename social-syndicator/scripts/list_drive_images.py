#!/usr/bin/env python3
"""Enumerate images in a public Google Drive folder into a manifest JSON.

The folder must be shared "anyone with the link". Two listing strategies:

1. Drive API v3 (preferred, complete, paginated) — used when GOOGLE_API_KEY is set:
     GET https://www.googleapis.com/drive/v3/files?q='<folderId>' in parents
2. Public embedded folder view scrape (no key needed):
     GET https://drive.google.com/embeddedfolderview?id=<folderId>

Each image gets a direct, publicly fetchable URL suitable for Blotato mediaUrls:
    https://lh3.googleusercontent.com/d/<fileId>
(fallback: https://drive.google.com/uc?export=download&id=<fileId>)

Usage:
    python3 scripts/list_drive_images.py --client clients/beyond-stem-cells.yaml [--validate]

Writes: output/<client-slug>-drive-manifest.json
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from common import load_client, output_path, http_get  # noqa: E402

IMAGE_EXT = re.compile(r"\.(png|jpe?g|webp|gif|bmp|tiff?)$", re.I)


def folder_id_from_url(url: str) -> str:
    m = re.search(r"/folders/([A-Za-z0-9_-]+)", url)
    if not m:
        raise SystemExit(f"Cannot extract folder id from drive.folder_url: {url}")
    return m.group(1)


def direct_url(file_id: str) -> str:
    return f"https://lh3.googleusercontent.com/d/{file_id}"


def list_via_api(folder_id: str, api_key: str) -> list[dict]:
    files, page_token = [], None
    while True:
        params = {
            "q": f"'{folder_id}' in parents and trashed=false",
            "fields": "nextPageToken,files(id,name,mimeType)",
            "pageSize": "1000",
            "key": api_key,
        }
        if page_token:
            params["pageToken"] = page_token
        url = "https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode(params)
        data = json.loads(http_get(url))
        files.extend(data.get("files", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return files


def list_via_scrape(folder_id: str) -> list[dict]:
    url = f"https://drive.google.com/embeddedfolderview?id={folder_id}"
    html = http_get(url)
    if isinstance(html, bytes):
        html = html.decode("utf-8", "replace")
    # entries look like: <a href="https://drive.google.com/file/d/<ID>/view..."> ... <div class="flip-entry-title">NAME</div>
    entries = re.findall(
        r'href="https://drive\.google\.com/file/d/([A-Za-z0-9_-]+)/[^"]*"[^>]*>.*?'
        r'class="flip-entry-title">([^<]+)<',
        html,
        re.S,
    )
    return [{"id": fid, "name": name.strip(), "mimeType": ""} for fid, name in entries]


def validate_url(url: str) -> tuple[bool, str]:
    """HEAD-check that a URL is publicly reachable and serves an image."""
    try:
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": "social-syndicator/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            ctype = resp.headers.get("Content-Type", "")
            return (resp.status == 200 and ctype.startswith("image/")), ctype
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--client", required=True, help="path to client YAML")
    ap.add_argument("--validate", action="store_true",
                    help="HEAD-check every direct URL returns image/*")
    args = ap.parse_args()

    cfg = load_client(args.client)
    folder_id = folder_id_from_url(cfg["drive"]["folder_url"])
    api_key = os.environ.get("GOOGLE_API_KEY", "")

    try:
        files = list_via_api(folder_id, api_key) if api_key else list_via_scrape(folder_id)
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: could not list Drive folder {folder_id}: {e}", file=sys.stderr)
        print("Check that the folder is shared 'anyone with the link' and that this "
              "machine can reach drive.google.com / www.googleapis.com.", file=sys.stderr)
        return 2

    images = []
    for f in sorted(files, key=lambda x: x["name"].lower()):
        if f.get("mimeType", "").startswith("image/") or IMAGE_EXT.search(f["name"]):
            images.append({
                "name": f["name"],
                "file_id": f["id"],
                "mime_type": f.get("mimeType", ""),
                "media_url": direct_url(f["id"]),
                "fallback_url": f"https://drive.google.com/uc?export=download&id={f['id']}",
            })

    if not images:
        print("ERROR: no images found in folder — is it public?", file=sys.stderr)
        return 2

    if args.validate:
        bad = []
        for img in images:
            ok, detail = validate_url(img["media_url"])
            img["url_validated"] = ok
            if not ok:
                ok2, detail2 = validate_url(img["fallback_url"])
                if ok2:
                    img["media_url"], img["url_validated"] = img["fallback_url"], True
                else:
                    bad.append((img["name"], detail, detail2))
        for name, d1, d2 in bad:
            print(f"WARN: {name}: not serving image/* (direct: {d1}; fallback: {d2})",
                  file=sys.stderr)

    out = output_path(cfg, "drive-manifest.json")
    with open(out, "w") as fh:
        json.dump({"folder_id": folder_id, "count": len(images), "images": images},
                  fh, indent=2)
    print(f"Wrote {len(images)} images -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
