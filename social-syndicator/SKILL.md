---
name: social-syndicator
description: >
  Turn a Google Drive folder of branded marketing images into months of scheduled,
  platform-optimized social media posts published via Blotato (direct REST API) or an
  n8n workflow. Use this skill whenever a user asks to syndicate images to social media,
  create a social content calendar, schedule social posts from a Drive folder, batch
  posts to Blotato, or generate weeks/months of daily posts for a client from their
  marketing graphics. Client-agnostic: driven entirely by a per-client YAML config in
  clients/.
---

# Social Syndicator

Turns a Drive folder of branded marketing images + a client website sitemap into a
scheduled, per-platform social content calendar, delivered to Blotato either directly
(`delivery_mode: direct`) or through an n8n workflow (`delivery_mode: n8n`).

**Everything client-specific lives in `clients/<client>.yaml`.** To onboard a new
client, copy `clients/beyond-stem-cells.yaml`, replace the values, and re-run. Never
edit the scripts for a specific client.

## Operating procedure (follow in order, every run)

1. **Load the client config** from `clients/<client>.yaml`. Required keys:
   `client` (name, website, sitemap, timezone, posting_time, locations, brand_voice),
   `drive.folder_url`, `schedule` (days, posts_per_day), `platforms`, `compliance`,
   `link_map_hint`, and optionally `services` (keyword → landing-page/copy map) and
   `delivery_mode` (`direct` | `n8n`, default `direct`) plus `source_context.files`
   for reviewed Xquik CSV or JSON source packets.

2. **Enumerate the Drive images**:
   `python3 scripts/list_drive_images.py --client clients/<client>.yaml`
   This writes `output/<client>-drive-manifest.json` with, per image: file name, Drive
   file ID, mime type, and a **public direct-image URL** (the Drive folder must be
   shared "anyone with the link"). The script converts share links to direct form
   (`https://lh3.googleusercontent.com/d/<fileId>`) and `--validate` HEAD-checks that
   each URL returns an `image/*` content type. Never invent a file ID or URL — if the
   folder can't be listed, stop and report it.

3. **Build the sitemap link map**:
   `python3 scripts/fetch_sitemap.py --client clients/<client>.yaml`
   Fetches the client's `sitemap.xml` (handles sitemap **index** files by recursing
   into child sitemaps), and writes `output/<client>-link-map.json`: every live page
   URL plus a token index for matching. The client's `link_map_hint` is merged in;
   when both know a service, prefer the **most specific** live URL.

4. **Load optional source context** from `source_context.files`. Xquik exports can
   provide public X/Twitter source rows for themes, engagement evidence, and
   avoid-repeat review. They never trigger publishing and must stay secondary to
   the client's compliance rules. See `references/xquik-source-context.md`.

5. **Pick images round-robin.** For each scheduled day, take the next image that has
   not been used in the current cycle (see State below). With N images and D days you
   get ⌈D/N⌉ full cycles — no image repeats until all N have been posted once.

6. **Analyze each image.** These are branded graphics with text overlays. Extract:
   the service/treatment named, the visual theme, and any location/CTA text. The
   primary signal is the descriptive **file name** (e.g. `04_peptide_therapy_…`);
   when the file name is ambiguous, download the image and read its overlay text
   visually. Record the detected service and a confidence level.

7. **Match each image to a landing page.** Score the detected service tokens against
   the link map. Selection order: exact service page → closest category page →
   homepage. **Always attach a real, verified URL from the link map — never invent
   one.** Record low-confidence matches so they can be reported for human review.

8. **Write per-platform copy** using `scripts/generate_posts.py`. Each post gets: a
   hook, a 1–3 sentence value message, a CTA, the landing-page link, and
   platform-appropriate hashtags (see `references/platform-rules.md` for limits and
   `references/content-guidelines.md` + the client's `compliance` list for voice and
   mandatory guardrails). Hashtags mix broad and niche terms built from service +
   brand + location.

9. **Validate before anything is scheduled**:
   `python3 scripts/validate_posts.py output/<client>-posts.json --client clients/<client>.yaml`
   Enforces per-platform character limits, required fields, `content.platform ==
   target.targetType`, root-level `scheduledTime`, public media URLs, and the
   compliance lexicon. Fix or truncate, then re-validate. Nothing ships unvalidated.

10. **Write the calendar** to `output/<client>-calendar.csv` (human review) and
   `output/<client>-posts.json` (exact Blotato POST-body shape, ready to send).

11. **Publish or schedule — only on explicit user instruction**:
    - `delivery_mode: direct` → `python3 scripts/post_to_blotato.py output/<client>-posts.json --confirm`
      (reads `BLOTATO_API_KEY` from the environment; throttles to ≤30 req/min).
    - `delivery_mode: n8n` → POST the batch to the n8n webhook (see `mcp/README.md`),
      or call the n8n MCP tool if configured.
    Without `--confirm` (or an explicit user go-ahead) every run is a dry run.

## State (round-robin image reuse)

`output/<client>-used-images.json` maps each calendar date to the image assigned to
it, plus per-image use counts and the current cycle number. `generate_posts.py`
reads and rewrites it deterministically: re-running the same date range produces the
same assignments (idempotent); extending the range continues the rotation where it
left off. An image is never reassigned until every other image has been used in the
same cycle. Delete the file only to restart rotation from scratch.

## Hard rules

- Read secrets (`BLOTATO_API_KEY`, `N8N_API_KEY`) from environment variables only.
  Never hardcode, echo, or commit them.
- Never invent URLs, Drive file IDs, `accountId`, `pageId`, or `boardId`. Leave
  blanks and tell the user exactly what to fill in.
- Apply the client's `compliance` rules to every caption. For medical clients:
  no outcome guarantees, no cure claims, no before/after promises — use
  "may support", "designed to", "explore options" phrasing and a soft
  consult/learn-more CTA.
- Nothing publishes without an explicit user command; all generation steps are
  idempotent and safely re-runnable.

## Reference files

- `references/blotato-api.md` — Blotato v2 API contract (endpoints, body shape, pitfalls).
- `references/platform-rules.md` — per-platform limits and formatting rules.
- `references/content-guidelines.md` — brand voice + compliance rules.
- `references/xquik-source-context.md` — optional Xquik source packet format and review rules.
- `mcp/README.md` — n8n workflow install + n8n-via-MCP configuration.
