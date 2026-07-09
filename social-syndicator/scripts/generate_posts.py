#!/usr/bin/env python3
"""Build the per-platform, per-day content calendar for a client.

Reads:  output/<client>-drive-manifest.json  (from list_drive_images.py)
        output/<client>-link-map.json        (from fetch_sitemap.py; optional)
        output/<client>-used-images.json     (round-robin state; created if absent)
Writes: output/<client>-calendar.csv         (human review)
        output/<client>-posts.json           (exact Blotato POST bodies, ready to send)
        output/<client>-used-images.json     (updated state)
        output/<client>-run-summary.json     (unmatched images, shortened posts, pending media)

Usage:
    python3 scripts/generate_posts.py --client clients/beyond-stem-cells.yaml \
        [--days 90] [--start 2026-07-09] [--allow-pending-media]

Nothing here publishes anything. Deterministic and idempotent: re-running the same
date range reproduces the same calendar; extending the range continues the image
rotation where it left off.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import SKILL_ROOT, load_client, output_path, tokenize  # noqa: E402

HOOKS = [
    "Ever wondered what {service} actually involves?",
    "{service} — explained simply.",
    "Your questions about {service}, answered.",
    "What if {service} could fit into your wellness plan?",
    "Let's talk about {service}.",
    "The science of {service}, minus the hype.",
    "Thinking about {service}? Start here.",
    "{service}: what it is, and who it may help.",
    "{location} neighbors: curious about {service}?",
    "A closer look at {service} at {brand}.",
]

CTAS = [
    "Book a consultation to explore your options:",
    "Learn more:",
    "Curious if it's right for you? Start a conversation:",
    "Explore the details:",
    "Questions? Our team is happy to help:",
    "See if it fits your goals:",
]

LIMITS = {"twitter": 280, "instagram": 2200, "linkedin": 3000, "facebook": 63000,
          "threads": 500, "bluesky": 300, "pinterest": 800, "tiktok": 2200}
TAG_COUNTS = {"twitter": 2, "instagram": 8, "linkedin": 4, "facebook": 4,
              "threads": 3, "bluesky": 2, "pinterest": 3, "tiktok": 4}


def kw_match(token: str, kw: str) -> bool:
    """Prefix-tolerant match so truncated filename tokens still hit."""
    if token == kw:
        return True
    if len(token) >= 4 and kw.startswith(token):
        return True
    return len(kw) >= 4 and token.startswith(kw)


def detect_service(image_name: str, services: list[dict]) -> dict | None:
    tokens = tokenize(image_name)
    best, best_score = None, 0
    for svc in services:
        kws = svc.get("keywords", [])
        hits = sum(1 for kw in kws if any(kw_match(t, kw) for t in tokens))
        if hits == len(kws) and hits > best_score:
            best, best_score = svc, hits
    return best


def resolve_landing(svc: dict | None, link_map: dict, hints: dict) -> tuple[str, str]:
    """Return (url, match_note). Order: specific live page -> hint -> homepage."""
    homepage = hints.get("fallback") or next(iter(hints.values()), "")
    if svc is None:
        return homepage, "no service detected -> homepage"
    hint_url = hints.get(svc.get("link", ""), homepage)
    live_pages = link_map.get("pages", [])
    if live_pages:
        want = set()
        for kw in svc.get("keywords", []):
            want.add(kw)
        want.update(tokenize(svc.get("display", "")))
        scored = []
        for page in live_pages:
            slug_tokens = tokenize(page.rsplit("/", 2)[-2] if page.endswith("/") else page.rsplit("/", 1)[-1])
            score = sum(1 for w in want if any(kw_match(t, w) for t in slug_tokens))
            if score:
                scored.append((score, -len(slug_tokens), page))
        if scored:
            scored.sort(reverse=True)
            best_score, _, best_page = scored[0]
            # only override the hint when the hint is just the homepage, or the
            # live page matches at least as specifically
            if hint_url == homepage or best_page == hint_url or best_score >= 2:
                if best_page != hint_url:
                    return best_page, f"live sitemap match (score {best_score})"
    return hint_url, "hint map" if hint_url != homepage else "fallback -> homepage"


def build_hashtags(svc: dict | None, cfg: dict, day_idx: int, platform: str) -> list[str]:
    pools = cfg.get("hashtags", {})
    svc_tags = list((svc or {}).get("tags", []))
    loc = pools.get("location", [])
    broad = pools.get("broad", [])
    tags = svc_tags + pools.get("brand", [])
    if loc:
        tags.append(loc[day_idx % len(loc)])
    if broad:
        tags.append(broad[day_idx % len(broad)])
    seen, out = set(), []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:TAG_COUNTS.get(platform, 3)]


def compose(platform: str, hook: str, blurb: str, cta: str, link: str,
            tags: list[str], locations_line: str) -> str:
    tag_str = " ".join("#" + t for t in tags)
    if platform == "twitter":
        return f"{hook} {cta} {link} {tag_str}".strip()
    if platform == "instagram":
        return f"{hook}\n\n{blurb}\n\n{cta} {link}\n\n{tag_str}".strip()
    if platform == "linkedin":
        return f"{hook}\n\n{blurb}\n\n{locations_line}\n\n{cta} {link}\n\n{tag_str}".strip()
    # facebook / threads / others
    return f"{hook}\n\n{blurb}\n\n{cta} {link}\n\n{tag_str}".strip()


def shorten(platform: str, parts: dict, limit: int) -> tuple[str, bool]:
    """Progressively drop hashtags, then the blurb, then tighten the hook.
    The link is never dropped."""
    tags = list(parts["tags"])
    blurb = parts["blurb"]
    hook = parts["hook"]
    text = compose(platform, hook, blurb, parts["cta"], parts["link"], tags, parts["loc_line"])
    if len(text) <= limit:
        return text, False
    while tags and len(text) > limit:
        tags.pop()
        text = compose(platform, hook, blurb, parts["cta"], parts["link"], tags, parts["loc_line"])
    if len(text) > limit:  # first sentence of the blurb only
        blurb = blurb.split(". ")[0].rstrip(".") + "."
        text = compose(platform, hook, blurb, parts["cta"], parts["link"], tags, parts["loc_line"])
    if len(text) > limit:  # drop blurb entirely
        blurb = ""
        text = compose(platform, hook, blurb, "Learn more:", parts["link"], tags, "")
        text = "\n".join(line for line in text.splitlines() if line.strip())
    if len(text) > limit:  # last resort: trim the hook
        overflow = len(text) - limit
        hook = hook[: max(10, len(hook) - overflow - 1)].rstrip() + "…"
        text = compose(platform, hook, blurb, "Learn more:", parts["link"], tags, "")
        text = "\n".join(line for line in text.splitlines() if line.strip())
    return text[:limit], True


def make_target(platform: str, pconf: dict, landing: str, alt_text: str) -> dict:
    t: dict = {"targetType": platform}
    if platform == "facebook":
        t["pageId"] = pconf.get("pageId", "")
        t["link"] = landing
    elif platform == "linkedin" and pconf.get("pageId"):
        t["pageId"] = pconf["pageId"]
    elif platform == "instagram":
        t["altText"] = alt_text
    elif platform == "pinterest":
        t["boardId"] = pconf.get("boardId", "")
        t["title"] = alt_text[:100]
        t["link"] = landing
    elif platform == "tiktok":
        t.update({"privacyLevel": "PUBLIC_TO_EVERYONE", "disabledComments": False,
                  "disabledDuet": False, "disabledStitch": False,
                  "isBrandedContent": False, "isYourBrand": True,
                  "isAiGenerated": True})
    return t


def load_source_context(cfg: dict) -> list[dict]:
    """Return lightweight summaries for optional research exports."""
    files = cfg.get("source_context", {}).get("files", [])
    summaries = []
    for rel_path in files:
        path = rel_path if os.path.isabs(rel_path) else os.path.join(SKILL_ROOT, rel_path)
        item = {"path": rel_path, "exists": os.path.exists(path), "rows": 0}
        if os.path.exists(path) and path.lower().endswith(".csv"):
            with open(path, newline="") as fh:
                reader = csv.DictReader(fh)
                item["columns"] = reader.fieldnames or []
                item["rows"] = sum(1 for _ in reader)
        elif os.path.exists(path) and path.lower().endswith(".json"):
            with open(path) as fh:
                data = json.load(fh)
            if isinstance(data, list):
                item["rows"] = len(data)
            elif isinstance(data, dict):
                item["rows"] = len(data.get("tweets", data.get("items", [])))
                item["keys"] = sorted(data.keys())
        summaries.append(item)
    return summaries


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--client", required=True)
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--start", default=None, help="YYYY-MM-DD (default: tomorrow)")
    ap.add_argument("--allow-pending-media", action="store_true",
                    help="generate even if manifest lacks public media URLs "
                         "(posts get empty mediaUrls and are flagged; they will "
                         "NOT pass validation until URLs are filled)")
    args = ap.parse_args()

    cfg = load_client(args.client)
    source_context = load_source_context(cfg)
    tz = ZoneInfo(cfg["client"]["timezone"])
    days = args.days or cfg["schedule"].get("days", 90)
    posting_time = cfg["client"].get("posting_time", "09:00")
    hh, mm = (int(x) for x in posting_time.split(":"))
    start_s = args.start or cfg["schedule"].get("start")
    start = (dt.date.fromisoformat(start_s) if start_s
             else dt.datetime.now(tz).date() + dt.timedelta(days=1))
    brand = cfg["client"]["name"]
    locations = cfg["client"].get("locations", [])
    services = cfg.get("services", [])
    hints = cfg.get("link_map_hint", {})

    # inputs
    man_path = output_path(cfg, "drive-manifest.json")
    if not os.path.exists(man_path):
        print(f"ERROR: {man_path} missing — run list_drive_images.py first.", file=sys.stderr)
        return 2
    manifest = json.load(open(man_path))
    images = sorted(manifest["images"], key=lambda i: i["name"].lower())
    if not images:
        print("ERROR: manifest has no images.", file=sys.stderr)
        return 2

    lm_path = output_path(cfg, "link-map.json")
    link_map = json.load(open(lm_path)) if os.path.exists(lm_path) else {"pages": [], "hints": hints}
    if not link_map.get("pages"):
        print("WARN: no live sitemap pages in link map — using link_map_hint only.",
              file=sys.stderr)

    pending_media_names = [i["name"] for i in images if not i.get("media_url")]
    if pending_media_names and not args.allow_pending_media:
        print(f"ERROR: {len(pending_media_names)} images have no public media URL. "
              "Re-run list_drive_images.py, or pass --allow-pending-media to generate "
              "a review-only calendar.", file=sys.stderr)
        return 2

    # round-robin state
    state_path = output_path(cfg, "used-images.json")
    state = (json.load(open(state_path)) if os.path.exists(state_path)
             else {"assignments": {}, "next_index": 0})

    enabled = [p for p, pc in cfg["platforms"].items() if pc.get("enabled")]
    by_name = {i["name"]: i for i in images}
    rows, posts, shortened_log, low_confidence = [], [], [], {}

    for d in range(days):
        date = start + dt.timedelta(days=d)
        iso_date = date.isoformat()
        img_name = state["assignments"].get(iso_date)
        if img_name is None or img_name not in by_name:
            img_name = images[state["next_index"] % len(images)]["name"]
            state["assignments"][iso_date] = img_name
            state["next_index"] += 1
        img = by_name[img_name]

        svc = detect_service(img_name, services)
        landing, match_note = resolve_landing(svc, link_map, hints)
        display = (svc or {}).get("display", "our wellness services")
        blurb = (svc or {}).get("blurb",
                                "Our team offers regenerative and wellness services "
                                "designed to support your health goals.")
        confidence = (svc or {}).get("confidence", "low")
        if confidence != "high":
            low_confidence[img_name] = {"service": display, "landing": landing,
                                        "confidence": confidence, "note": match_note}

        location = img.get("location") or locations[d % len(locations)]
        hook = HOOKS[d % len(HOOKS)].format(service=display, brand=brand, location=location)
        cta = CTAS[d % len(CTAS)]
        loc_line = "Serving " + " and ".join(locations) + "." if locations else ""
        alt_text = f"{display} — branded graphic from {brand}"
        sched = dt.datetime(date.year, date.month, date.day, hh, mm, tzinfo=tz).isoformat()

        for platform in enabled:
            pconf = cfg["platforms"][platform]
            tags = build_hashtags(svc, cfg, d, platform)
            parts = {"hook": hook, "blurb": blurb, "cta": cta, "link": landing,
                     "tags": tags, "loc_line": loc_line}
            text, was_shortened = shorten(platform, parts, LIMITS[platform])
            if was_shortened:
                shortened_log.append({"date": iso_date, "platform": platform,
                                      "image": img_name, "final_len": len(text)})
            media = [img["media_url"]] if img.get("media_url") else []
            body = {
                "post": {
                    "accountId": pconf.get("accountId", ""),
                    "content": {"text": text, "mediaUrls": media, "platform": platform},
                    "target": make_target(platform, pconf, landing, alt_text),
                },
                "scheduledTime": sched,
            }
            posts.append(body)
            rows.append({
                "date": iso_date, "platform": platform, "scheduledTime": sched,
                "image_name": img_name, "media_url": img.get("media_url") or "PENDING",
                "service": display, "confidence": confidence,
                "landing_page": landing, "match_note": match_note,
                "text": text, "hashtags": " ".join("#" + t for t in tags),
                "char_count": len(text), "char_limit": LIMITS[platform],
                "shortened": was_shortened,
                "media_pending": not img.get("media_url"),
            })

    # outputs
    csv_path = output_path(cfg, "calendar.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    posts_path = output_path(cfg, "posts.json")
    json.dump({"client": brand, "generated_at": dt.datetime.now(tz).isoformat(),
               "posts": posts}, open(posts_path, "w"), indent=2)

    json.dump(state, open(state_path, "w"), indent=2)

    summary = {
        "days": days, "start": start.isoformat(), "platforms": enabled,
        "images_available": len(images), "posts_generated": len(posts),
        "pending_media": pending_media_names,
        "source_context": source_context,
        "low_confidence_matches": low_confidence,
        "auto_shortened": shortened_log,
    }
    summary_path = output_path(cfg, "run-summary.json")
    json.dump(summary, open(summary_path, "w"), indent=2)

    print(f"Calendar: {csv_path}\nPosts:    {posts_path}\nState:    {state_path}\n"
          f"Summary:  {summary_path}")
    print(f"{len(posts)} posts over {days} days on {', '.join(enabled)}; "
          f"{len(shortened_log)} auto-shortened; "
          f"{len(low_confidence)} low-confidence page matches; "
          f"{len(pending_media_names)} images pending public URLs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
