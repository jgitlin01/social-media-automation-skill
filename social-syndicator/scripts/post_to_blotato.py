#!/usr/bin/env python3
"""Publish/schedule a validated posts.json batch via the Blotato API.

SAFE BY DEFAULT: without --confirm this is a dry run that prints what WOULD be sent.
Requires env var BLOTATO_API_KEY (never hardcoded, never printed).
Throttles to stay under Blotato's 30 requests/minute.

Usage:
    python3 scripts/post_to_blotato.py output/<client>-posts.json                 # dry run
    python3 scripts/post_to_blotato.py output/<client>-posts.json --confirm      # send
    python3 scripts/post_to_blotato.py output/<client>-posts.json --confirm --limit 5
    python3 scripts/post_to_blotato.py output/<client>-posts.json --confirm --poll

Progress is checkpointed to <posts_json>.sent so a re-run skips already-submitted
posts (idempotent). Failures are written to <posts_json>.failures for review; failed
posts also appear at https://my.blotato.com/failed
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://backend.blotato.com/v2"
THROTTLE_SECONDS = 2.1  # 30 req/min ceiling


def api(method: str, path: str, api_key: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"blotato-api-key": api_key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read() or b"{}")


def post_key(body: dict) -> str:
    """Stable identity for checkpointing: platform + scheduledTime + first media url."""
    c = body["post"]["content"]
    media = c.get("mediaUrls") or [""]
    return f"{c.get('platform')}|{body.get('scheduledTime')}|{media[0]}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("posts_json")
    ap.add_argument("--confirm", action="store_true", help="actually send (default: dry run)")
    ap.add_argument("--limit", type=int, default=None, help="send at most N posts")
    ap.add_argument("--poll", action="store_true", help="poll Get Post Status after each submit")
    args = ap.parse_args()

    data = json.load(open(args.posts_json))
    posts = data["posts"] if isinstance(data, dict) else data
    if args.limit:
        posts = posts[: args.limit]

    sent_path = args.posts_json + ".sent"
    sent: dict = json.load(open(sent_path)) if os.path.exists(sent_path) else {}
    todo = [p for p in posts if post_key(p) not in sent]

    print(f"{len(posts)} posts in batch; {len(posts) - len(todo)} already sent; "
          f"{len(todo)} to submit.")
    if not args.confirm:
        for p in todo[:10]:
            c = p["post"]["content"]
            print(f"  DRY-RUN {c['platform']:<10} {p.get('scheduledTime')}  "
                  f"{len(c['text'])} chars  media={len(c.get('mediaUrls', []))}")
        if len(todo) > 10:
            print(f"  ... and {len(todo) - 10} more")
        print("\nDry run only. Re-run with --confirm to submit. "
              "Run validate_posts.py first.")
        return 0

    api_key = os.environ.get("BLOTATO_API_KEY")
    if not api_key:
        print("ERROR: BLOTATO_API_KEY env var not set.", file=sys.stderr)
        return 2

    failures = []
    for n, body in enumerate(todo, 1):
        key = post_key(body)
        c = body["post"]["content"]
        try:
            resp = api("POST", "/posts", api_key, body)
            sub_id = resp.get("postSubmissionId") or resp.get("id")
            sent[key] = {"postSubmissionId": sub_id, "submitted_at": time.strftime("%FT%T%z")}
            status = ""
            if args.poll and sub_id:
                time.sleep(THROTTLE_SECONDS)
                status = str(api("GET", f"/posts/{sub_id}", api_key).get("status", ""))
            print(f"[{n}/{len(todo)}] OK {c['platform']:<10} {body.get('scheduledTime')} "
                  f"-> {sub_id} {status}")
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            failures.append({"key": key, "http_status": e.code, "detail": detail})
            print(f"[{n}/{len(todo)}] FAIL {c['platform']} {body.get('scheduledTime')}: "
                  f"HTTP {e.code} {detail}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            failures.append({"key": key, "error": str(e)})
            print(f"[{n}/{len(todo)}] FAIL {c['platform']}: {e}", file=sys.stderr)
        json.dump(sent, open(sent_path, "w"), indent=2)  # checkpoint every post
        time.sleep(THROTTLE_SECONDS)

    if failures:
        fail_path = args.posts_json + ".failures"
        json.dump(failures, open(fail_path, "w"), indent=2)
        print(f"\n{len(failures)} failures -> {fail_path} "
              "(also visible at https://my.blotato.com/failed)")
        return 1
    print(f"\nAll {len(todo)} posts submitted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
