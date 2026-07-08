#!/usr/bin/env python3
"""Lint a posts.json batch before anything is sent to Blotato.

Checks per post:
  - required fields present (post.accountId, content.text/mediaUrls/platform, target.targetType)
  - content.platform == target.targetType and is a valid Blotato platform
  - scheduledTime is root-level, ISO-8601 with timezone offset (and NOT nested in post)
  - character count within the platform hard limit
  - mediaUrls non-empty; with --check-media, HEAD-verify each URL serves image/*
  - platform-specific target fields (facebook pageId, pinterest boardId/title, tiktok booleans)
  - compliance lexicon (no cure/guarantee language) from references/content-guidelines.md
  - links in text belong to the client's website domain

Exit code 0 = clean, 1 = errors found (do not publish).

Usage:
    python3 scripts/validate_posts.py output/<client>-posts.json --client clients/<client>.yaml [--check-media]
"""
import argparse
import json
import re
import sys
import os
import urllib.parse

sys.path.insert(0, os.path.dirname(__file__))
from common import load_client  # noqa: E402

VALID_PLATFORMS = {"twitter", "linkedin", "facebook", "instagram", "pinterest",
                   "tiktok", "threads", "bluesky", "youtube"}
LIMITS = {"twitter": 280, "instagram": 2200, "linkedin": 3000, "facebook": 63000,
          "threads": 500, "bluesky": 300, "pinterest": 800, "tiktok": 2200}
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?([+-]\d{2}:\d{2}|Z)$")
BANNED = [r"\bcures?\b", r"\bcured\b", r"\bguaranteed?\b", r"\bguarantees\b",
          r"\bwill heal\b", r"\bwill fix\b", r"\bproven to cure\b", r"\bmiracle\b",
          r"\bpermanent results\b", r"\b100%\b", r"\bpain-free life\b",
          r"\breverses?\b.{0,20}\b(disease|aging|arthritis)\b"]
TIKTOK_REQUIRED = ["privacyLevel", "disabledComments", "disabledDuet",
                   "disabledStitch", "isBrandedContent", "isYourBrand", "isAiGenerated"]


def head_is_image(url: str) -> bool:
    import urllib.request
    try:
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": "social-syndicator/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.headers.get("Content-Type", "").startswith("image/")
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("posts_json")
    ap.add_argument("--client", required=True)
    ap.add_argument("--check-media", action="store_true")
    args = ap.parse_args()

    cfg = load_client(args.client)
    site_host = urllib.parse.urlparse(cfg["client"]["website"]).netloc.replace("www.", "")
    data = json.load(open(args.posts_json))
    posts = data["posts"] if isinstance(data, dict) else data

    errors, warnings, checked_media = [], [], {}
    for i, body in enumerate(posts):
        where = f"post[{i}]"
        post = body.get("post")
        if not isinstance(post, dict):
            errors.append(f"{where}: missing 'post' object")
            continue
        content = post.get("content", {})
        target = post.get("target", {})
        platform = content.get("platform", "")
        ttype = target.get("targetType", "")
        sched = body.get("scheduledTime")
        where = f"post[{i}] {platform} {sched or ''}".strip()

        if "scheduledTime" in post or "useNextFreeSlot" in post:
            errors.append(f"{where}: scheduledTime/useNextFreeSlot nested inside 'post' "
                          "— Blotato will publish IMMEDIATELY. Move to root level.")
        if sched is not None and not ISO_RE.match(str(sched)):
            errors.append(f"{where}: scheduledTime not ISO-8601 with offset: {sched!r}")
        if platform not in VALID_PLATFORMS:
            errors.append(f"{where}: invalid content.platform {platform!r}")
        if platform != ttype:
            errors.append(f"{where}: content.platform ({platform!r}) != target.targetType ({ttype!r})")
        if not post.get("accountId"):
            errors.append(f"{where}: accountId is blank — run GET /v2/users/me/accounts and fill it")

        text = content.get("text", "")
        if not text.strip():
            errors.append(f"{where}: empty text")
        limit = LIMITS.get(platform)
        if limit and len(text) > limit:
            errors.append(f"{where}: text {len(text)} chars > {limit} limit")

        media = content.get("mediaUrls", [])
        if not media:
            errors.append(f"{where}: mediaUrls empty — fill public image URLs before publishing")
        for url in media:
            if not str(url).startswith("https://"):
                errors.append(f"{where}: mediaUrl not https: {url!r}")
            elif args.check_media:
                if url not in checked_media:
                    checked_media[url] = head_is_image(url)
                if not checked_media[url]:
                    errors.append(f"{where}: mediaUrl does not serve image/*: {url}")

        if platform == "facebook" and not target.get("pageId"):
            errors.append(f"{where}: facebook target.pageId is blank")
        if platform == "pinterest":
            if not target.get("boardId"):
                errors.append(f"{where}: pinterest target.boardId is blank")
            if len(target.get("title", "")) > 100:
                errors.append(f"{where}: pinterest title > 100 chars")
        if platform == "tiktok":
            for f in TIKTOK_REQUIRED:
                if f not in target:
                    errors.append(f"{where}: tiktok target missing {f}")

        for pat in BANNED:
            if re.search(pat, text, re.I):
                errors.append(f"{where}: compliance violation, banned pattern {pat!r}")
        for url in re.findall(r"https?://\S+", text):
            host = urllib.parse.urlparse(url).netloc.replace("www.", "")
            if host and host != site_host:
                warnings.append(f"{where}: off-site link in text: {url}")

    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"\n{len(posts)} posts checked: {len(errors)} errors, {len(warnings)} warnings.")
    if errors:
        print("DO NOT PUBLISH until errors are fixed.")
        return 1
    print("Batch is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
