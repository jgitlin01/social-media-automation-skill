# Handoff: social-syndicator (Claude Skill) + Beyond Stem Cells first run

**Written:** 2026-12-18 · **Repo:** `jgitlin01/social-media-automation-skill` · **Branch:** `claude/social-syndicator-skill-6ahg3e` (one commit, `1bac3f4`, pushed; no pull request opened)

This file is for the next person or LLM picking up the project. It covers the goal, what exists, what was actually verified, what is still blocked, and the exact next steps. All paths below are relative to the repository root.

---

## 1. TL;DR

- **Goal:** a reusable, client-agnostic Claude Agent Skill that turns a Google Drive folder of branded marketing images into months of daily social posts. It maps each image to the matching page on the client's website and schedules the posts through **Blotato**, either by calling the Blotato REST API directly or by handing the batch to an **n8n** workflow that Claude can drive over **MCP**.
- **Built and pushed:** the full skill (`SKILL.md`, references, 6 Python scripts, the client config, the n8n workflow and MCP guide), plus a first-run output for the client **Beyond Stem Cells**: a 90-day calendar of 360 posts (1 per day on Twitter/X, Instagram, Facebook and LinkedIn).
- **Nothing has been published.** No secrets are stored anywhere in the repo.
- **Not ready to publish yet, for three reasons:**
  1. **No real image URLs.** The sandbox where this was built could not reach `drive.google.com`, `beyondstemcells.com` or `backend.blotato.com`: its egress proxy returns HTTP 403, and this was still the case on 2026-12-18. The image list was therefore seeded by hand from a screenshot of the Drive folder. Drive file IDs and `mediaUrls` are deliberately empty, never guessed.
  2. **No Blotato IDs.** `accountId` (all platforms) and the Facebook `pageId` are blank until someone calls the Blotato account discovery endpoint.
  3. **The dates are stale.** The calendar runs **2026-07-09 → 2026-10-06**, which is now in the past. It must be regenerated with a future `--start` date.
- The validator currently reports **810 errors, all of them the expected fill-in blanks** (blank `accountId` ×360, empty `mediaUrls` ×360, blank Facebook `pageId` ×90). It reports **0 compliance violations, 0 over-length posts and 0 auto-shortened posts.**

---

## 2. Original requirements (summary of the user's spec)

The user's brief had 7 parts and a set of guardrails:

1. **Skill structure** following Anthropic's Agent Skills spec: `SKILL.md` with YAML frontmatter (`name`, `description` written to auto-trigger on "syndicate images / create a social content calendar / schedule social posts from a Drive folder"), plus `references/`, `scripts/`, `clients/`, `output/` and `mcp/` folders. It has a numbered 10-step procedure and a round-robin state file so no image repeats until every image has been used.
2. **Daily engine:** for each day, pick the next unused image, analyze it (the service named in the overlay text, the visual theme, any location or call-to-action text), match it to the best landing page from the sitemap (specific page → category page → homepage; never invent a URL), write per-platform copy (hook, 1–3 sentence value message, call to action, link, hashtags), and schedule it at the client's posting time with an ISO-8601 timezone offset.
3. **Blotato API contract** documented in `references/blotato-api.md`.
4. **Platform rules** documented in `references/platform-rules.md` and enforced by the validator.
5. **Client config** `clients/beyond-stem-cells.yaml` with the verified link map the user supplied.
6. **n8n + MCP:** an exported n8n workflow (webhook → loop → Blotato → throttle → failure logging), Blotato node install notes, the `mcpServers` JSON snippet, the env vars, a `delivery_mode: direct | n8n` switch, and assumptions checked against current documentation.
7. **Run it for Beyond Stem Cells:** list the images, parse the sitemap, generate the 90-day calendar as CSV and as Blotato-shaped JSON, **do not publish**, report the first 7 days, the low-confidence matches and any shortened posts, and give the dry-run, publish and n8n commands.

**Guardrails (still binding):**
- Secrets (`BLOTATO_API_KEY`, `N8N_API_KEY`) come from env vars only, never hardcoded or printed.
- Never invent URLs, account IDs, page IDs or board IDs.
- Enforce the medical compliance rules in every caption.
- Every step is idempotent, and nothing publishes without an explicit command from the user.

---

## 3. Repository layout

```
README.md                         # repo overview + quick start
requirements.txt                  # PyYAML>=6.0 (everything else is stdlib, Python 3.10+; built on 3.11)
.gitignore                        # ignores *.sent / *.failures checkpoints, .env, __pycache__
social-syndicator/
├── SKILL.md                      # the skill itself: 10-step procedure, state rules, hard rules
├── handoff.md                    # this file
├── references/
│   ├── blotato-api.md            # Blotato v2 contract + pitfalls
│   ├── platform-rules.md         # per-platform limits, hashtag counts, shortening order
│   └── content-guidelines.md     # brand voice + medical compliance lexicon
├── scripts/
│   ├── common.py                 # load_client, client_slug, output_path, http_get, tokenize
│   ├── list_drive_images.py      # Drive folder -> output/<slug>-drive-manifest.json
│   ├── fetch_sitemap.py          # sitemap(index) -> output/<slug>-link-map.json
│   ├── generate_posts.py         # manifest + link map + state -> calendar CSV, posts JSON, summary
│   ├── validate_posts.py         # lint posts JSON; exit 1 on any error
│   └── post_to_blotato.py        # dry run by default; --confirm sends; throttled; checkpointed
├── clients/
│   └── beyond-stem-cells.yaml    # all client-specific knowledge lives here
├── mcp/
│   ├── n8n-workflow.json         # importable n8n workflow (HTTP Request -> Blotato)
│   └── README.md                 # workflow install, Blotato node, env vars, mcpServers snippet
└── output/
    ├── beyond-stem-cells-drive-manifest.json  # hand-seeded from screenshot, 45 images, no IDs/URLs
    ├── beyond-stem-cells-link-map.json        # 0 live pages + 29 hints (sitemap was unreachable)
    ├── beyond-stem-cells-used-images.json     # round-robin state: 90 date->image assignments, next_index 90
    ├── beyond-stem-cells-calendar.csv         # 360 rows, human review
    ├── beyond-stem-cells-posts.json           # 360 Blotato POST bodies
    └── beyond-stem-cells-run-summary.json     # low-confidence matches, shortened posts, pending media
```

`<slug>` is the client name lowercased with non-alphanumeric characters replaced by hyphens (`beyond-stem-cells`).

---

## 4. Pipeline and data contracts

Run everything from `social-syndicator/`. Each step reads the previous step's output from `output/`.

| Step | Script | Reads | Writes |
|---|---|---|---|
| 1 | `list_drive_images.py --client <yaml> [--validate]` | `drive.folder_url` | `<slug>-drive-manifest.json` |
| 2 | `fetch_sitemap.py --client <yaml>` | `client.sitemap`, `link_map_hint` | `<slug>-link-map.json` |
| 3 | `generate_posts.py --client <yaml> [--days N] [--start YYYY-MM-DD] [--allow-pending-media]` | manifest, link map, state | calendar CSV, posts JSON, state, run summary |
| 4 | `validate_posts.py <posts.json> --client <yaml> [--check-media]` | posts JSON | stdout; exit 0 = clean, 1 = errors |
| 5a | `post_to_blotato.py <posts.json> [--confirm] [--limit N] [--poll]` | posts JSON, `BLOTATO_API_KEY` | `<posts.json>.sent` (checkpoint), `<posts.json>.failures` |
| 5b | `curl -X POST "$N8N_WEBHOOK_URL" --data-binary @<posts.json>` | posts JSON | n8n response summary |

### Drive manifest (`<slug>-drive-manifest.json`)
```json
{"folder_id": "...", "count": 45, "images": [
  {"name": "04_peptide_therapy...", "file_id": "<id>", "mime_type": "image/png",
   "media_url": "https://lh3.googleusercontent.com/d/<id>",
   "fallback_url": "https://drive.google.com/uc?export=download&id=<id>",
   "url_validated": true, "location": "optional, read from overlay text"}]}
```
- Listing strategy: the Drive API v3 if the env var `GOOGLE_API_KEY` is set (paginated, complete); otherwise a scrape of the public page `https://drive.google.com/embeddedfolderview?id=<folderId>`.
- With `--validate`, each URL is checked with an HTTP HEAD request and must return `image/*`; if the `lh3` URL fails, the script tries the `uc?export=download` fallback.
- The optional `location` field overrides the rotating location used in hooks.

### Link map (`<slug>-link-map.json`)
`{"source": "<sitemap url>", "pages": [<every live URL>], "hints": {<link_map_hint from yaml>}}`. The parser recurses into sitemap index files up to 3 levels deep and drops media and XML URLs.

### Post body (one element of `posts.json` → `posts[]`), the exact Blotato shape
```json
{
  "post": {
    "accountId": "",
    "content": {"text": "...", "mediaUrls": ["https://..."], "platform": "facebook"},
    "target": {"targetType": "facebook", "pageId": "", "link": "https://beyondstemcells.com/..."}
  },
  "scheduledTime": "2026-07-09T09:00:00-06:00"
}
```
- **`scheduledTime` must stay at the root level, next to `post`.** If it is nested inside `post`, Blotato publishes the post immediately. The validator treats nesting as an error.
- `content.platform` must equal `target.targetType`.
- Targets the generator emits:
  - Instagram: `altText`
  - Facebook: `pageId` + `link`
  - LinkedIn: `pageId`, only when it is set in the config
  - Pinterest: `boardId`, `title`, `link`
  - TikTok: all seven disclosure booleans (`isAiGenerated: true` is hardcoded; review this before enabling TikTok)

### Calendar CSV columns
`date, platform, scheduledTime, image_name, media_url (or PENDING), service, confidence, landing_page, match_note, text, hashtags, char_count, char_limit, shortened, media_pending`

---

## 5. How `generate_posts.py` decides things

- **Image rotation:** images are sorted by name. `used-images.json` stores `assignments` (date → image name) and `next_index`. If a date already has an assignment, that image is reused, so re-runs are idempotent. New dates take `images[next_index % N]`. With 45 images and 90 days the result is exactly 2 full cycles.
- **Service detection:** the file name is split into tokens, and each entry in `services:` in the YAML is checked in order. An entry matches only if **all** of its `keywords` hit. Matching tolerates truncated prefixes (`therap` matches `therapy`; tokens of 4+ characters can match as prefixes in either direction). The entry with the most keyword hits wins; on a tie, the first entry in YAML order wins, so specific entries are listed first. **Detection uses the file name only.** The scripts do not read the text in the image; `SKILL.md` tells Claude to look at the image itself when the name is ambiguous.
- **Landing page:** the service's `link` key is looked up in `link_map_hint`. If live sitemap pages exist, URL slugs are scored against the service keywords and display name. A live page replaces the hint only when the hint is the homepage, or the live page scores 2 or more. The final fallback is `link_map_hint.fallback` (the homepage).
- **Confidence:** comes from the service entry in the YAML (`high` / `medium` / `low`). Anything other than `high` is listed in `run-summary.json → low_confidence_matches` for human review.
- **Copy:**
  - Hooks rotate through 10 templates and calls to action through 6, both indexed by day.
  - Each service has a pre-written compliant `blurb` in the YAML.
  - LinkedIn adds a "Serving Littleton (Denver), CO and Las Vegas, NV." line.
  - Twitter gets a single line: hook, call to action, link, hashtags (no blurb).
- **Hashtags:**
  - Built from the service's tags, then the brand tag, then one rotating location tag and one rotating broad tag, with duplicates removed.
  - Capped per platform: Twitter 2, Instagram 8, LinkedIn 4, Facebook 4, Threads 3, Bluesky 2, Pinterest 3, TikTok 4.
- **Character limits:** Twitter 280, Instagram 2200, LinkedIn 3000, Facebook 63000, Threads 500, Bluesky 300, Pinterest 800, TikTok 2200.
  - The link's full length is counted; t.co shortening is not assumed.
  - If a post is too long, shortening happens in this order: drop hashtags from the end → keep only the blurb's first sentence → drop the blurb (call to action becomes "Learn more:") → trim the hook with "…". **The link is never dropped.**
  - Shortened posts are logged in the run summary.
- **Schedule:** `client.posting_time` in `client.timezone` via `zoneinfo`, so the UTC offset follows daylight saving time automatically (-06:00 in summer, -07:00 in winter for America/Denver). The default start is tomorrow in the client's timezone.

---

## 6. Validator rules (`validate_posts.py`)

**Errors** (exit code 1):
- Missing `post` object.
- `scheduledTime` or `useNextFreeSlot` nested inside `post`.
- `scheduledTime` that is not ISO-8601 with a timezone offset.
- An invalid platform, or `platform` ≠ `targetType`.
- Blank `accountId` or empty text.
- Text over the platform limit.
- Empty `mediaUrls`, or a media URL that is not https (and, with `--check-media`, one that does not serve `image/*`).
- Facebook without `pageId`.
- Pinterest without `boardId`, or a Pinterest title over 100 characters.
- TikTok missing any disclosure boolean.
- Banned compliance patterns:
  - cure / cures / cured
  - guarantee(d) / guarantees
  - will heal / will fix / proven to cure
  - miracle / permanent results / 100% / pain-free life
  - "reverse(s) … disease / aging / arthritis"

**Warnings:**
- Links in the text that point outside the client's domain.

---

## 7. Publisher (`post_to_blotato.py`)

- **Dry run unless `--confirm`.** It prints up to 10 of the pending posts.
- Base URL `https://backend.blotato.com/v2`, header `blotato-api-key`, 2.1 s between requests (Blotato allows 30 requests per minute).
- **Checkpoint:** progress is written to `<posts.json>.sent` after every post, keyed by `platform|scheduledTime|first media URL`, so a re-run skips posts already sent. Delete the `.sent` file only if you really want to send everything again.
- Failures go to `<posts.json>.failures`, and Blotato also lists them at https://my.blotato.com/failed.
- With `--poll`, the script calls `GET /v2/posts/{postSubmissionId}` after each submit.

---

## 8. n8n workflow and MCP (`social-syndicator/mcp/`)

**Workflow nodes, in order:**
1. Webhook `POST /webhook/blotato-batch`, responding through a Respond node.
2. Code node "Unpack Batch": accepts `{posts:[...]}` or a bare array.
3. Split In Batches, size 1.
4. HTTP Request `POST https://backend.blotato.com/v2/posts`, authenticated with a Header Auth credential (`blotato-api-key`), with its error output switched on.
5. "Record Success" on the success branch, "Log Failure" on the error branch (both store results in workflow static data).
6. A 2.5 s Wait, which loops back to step 3.
7. When the loop finishes: "Build Summary" → respond with `{succeeded, failed, failures[]}`.

**Before first use:**
- The credential ID in the workflow file is the placeholder `REPLACE_WITH_CREDENTIAL_ID`. Create the Header Auth credential in n8n and assign it to the HTTP Request node.

**Optional: the official Blotato node.** `@blotato/n8n-nodes-blotato` is an n8n verified community node. To install it: Settings → enable Verified Community Nodes → in the editor click "+" → search "Blotato" → Install. Self-hosted n8n needs community packages enabled first. You can then swap it in for the HTTP Request node.

**MCP (from `mcp/README.md`):**
```json
{
  "mcpServers": {
    "n8n-social-syndicator": {
      "type": "http",
      "url": "https://<your-n8n-host>/mcp/<path-from-mcp-server-trigger-node>",
      "headers": { "Authorization": "Bearer ${N8N_MCP_TOKEN}" }
    },
    "n8n-manager": {
      "command": "npx",
      "args": ["-y", "n8n-mcp"],
      "env": { "N8N_API_URL": "${N8N_URL}", "N8N_API_KEY": "${N8N_API_KEY}" }
    }
  }
}
```
- **`n8n-social-syndicator`**: the MCP Server Trigger node (`@n8n/n8n-nodes-langchain.mcpTrigger`) connected to a Custom n8n Workflow Tool that calls the publisher workflow.
- **`n8n-manager`**: the community server `czlonkowski/n8n-mcp`, which manages n8n through its REST API.

**Env vars:** `BLOTATO_API_KEY`, `N8N_URL`, `N8N_API_KEY`, `N8N_WEBHOOK_URL` (`${N8N_URL}/webhook/blotato-batch`), `N8N_MCP_TOKEN`.

**Mode switch:** `delivery_mode` in the client YAML. `direct` uses `post_to_blotato.py --confirm`; `n8n` posts the batch to the webhook or calls the MCP tool. Validation is required in both modes.

**Checked against the docs in July 2026:**
- [Blotato publish-post reference](https://help.blotato.com/api/api-reference/publish-post) and [API quickstart](https://help.blotato.com/api/start): confirmed that `scheduledTime` goes at the root level.
- [Blotato n8n node](https://help.blotato.com/api/n8n/n8n-blotato-node) and the [npm package](https://www.npmjs.com/package/@blotato/n8n-nodes-blotato).
- [n8n MCP Server Trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-langchain.mcptrigger/).
- [n8n instance-level MCP server](https://docs.n8n.io/advanced-ai/mcp/accessing-n8n-mcp-server/), which is a separate feature with a `/mcp-server/http` URL.

**Still to confirm on the user's n8n instance:**
- The n8n version is at least 1.88 (needed for the MCP Server Trigger).
- Community nodes are enabled.
- The real MCP URL path and token. The trigger-node URL is `/mcp/<path>`; the instance-level server is `/mcp-server/http`. Use whichever one is actually set up.
- The webhook base URL.

---

## 9. Client: Beyond Stem Cells (`clients/beyond-stem-cells.yaml`)

| Setting | Value |
|---|---|
| Website | https://beyondstemcells.com |
| Sitemap | https://beyondstemcells.com/sitemap.xml (a sitemap index; children include `sitemap-pages.xml` and `sitemap-posts.xml`) |
| Timezone | America/Denver |
| Posting time | 09:00 |
| Locations | Littleton (Denver), CO; Las Vegas, NV |
| Drive folder | https://drive.google.com/drive/folders/1BsEpCjxKOHJTKpYZEvdEfLVZQA8DY5fL (must be shared "anyone with the link") |
| Schedule | 90 days, 1 post per day |
| Delivery | `delivery_mode: direct` |
| Platforms | twitter, instagram, facebook, linkedin all enabled; **all `accountId` / `pageId` values blank** |

- **Brand voice:** warm, credible, patient-first regenerative-medicine clinic; educational, hopeful, no hype.
- **Compliance (mandatory):** no outcome guarantees or cure claims; no before/after promises; use "may support", "designed to" and "explore options"; soft consult or learn-more call to action; never medical advice.
- **`link_map_hint`:** 29 real pages supplied by the user (peptide, red light, regenerative medicine, hair restoration for men and women, weight management, semaglutide, tirzepatide, knee, shoulder, hip, elbow, neck, hand/wrist, joint regeneration, sports injury, arthritis, foot, ankle, shockwave, ED shockwave, P-Shot, O-Shot, microneedling, FAQ, consultation, homepage). Exosome, stem cell and PRP all map to `/regenerative-medicine/`.
- **`services:`:** 39 entries, each with `key`, `keywords`, `link` (a hint key), `display`, `confidence`, a compliant `blurb` and `tags`.
- **`hashtags:`:** brand `BeyondStemCells`; locations `LittletonCO`, `DenverWellness`, `ColoradoHealth`, `LasVegasWellness`; broad `RegenerativeMedicine`, `WellnessJourney`, `HealthAndWellness`.

### Images (45, from the user's screenshot of the Drive folder) and current mapping

The names are the prefixes visible in Drive's grid view, which truncates them. **The real file names will be longer**, and there may be images beyond #45 below the fold of the screenshot. The dates shown are each image's first appearance in the stale calendar; the second cycle repeats them from 2026-08-23.

| Image (truncated) | Detected service | Confidence | Landing path | First date |
|---|---|---|---|---|
| `01_prp_therapy_join` | PRP Therapy | high | /regenerative-medicine/ | 2026-07-09 |
| `02_exosome_therap` | Exosome Therapy | high | /regenerative-medicine/ | 2026-07-10 |
| `03_fue_hair_transpl` | FUE Hair Transplant | high | /hair-restoration-for-men/ | 2026-07-11 |
| `04_peptide_therapy` | Peptide Therapy | high | /peptide-therapy/ | 2026-07-12 |
| `05_red_light_infrare` | Red Light & Infrared Therapy | high | /red-light-ir-therapy/ | 2026-07-13 |
| `06_stem_cell_therap` | Stem Cell Therapy | high | /regenerative-medicine/ | 2026-07-14 |
| `07_prp_therapy_v2` | PRP Therapy | high | /regenerative-medicine/ | 2026-07-15 |
| `08_exosome_therap` | Exosome Therapy | high | /regenerative-medicine/ | 2026-07-16 |
| `09_fue_hair_transpl` | FUE Hair Transplant | high | /hair-restoration-for-men/ | 2026-07-17 |
| `10_peptide_therapy` | Peptide Therapy | high | /peptide-therapy/ | 2026-07-18 |
| `11_red_light_therapy` | Red Light & Infrared Therapy | high | /red-light-ir-therapy/ | 2026-07-19 |
| `12_stem_cell_therap` | Stem Cell Therapy | high | /regenerative-medicine/ | 2026-07-20 |
| `13_oshot_pshot_sex` | O-Shot & P-Shot Therapy | medium | /o-shot/ | 2026-07-21 |
| `14_neurotoxin_filler` | Facial Rejuvenation (Neurotoxin & Filler) | low | / | 2026-07-22 |
| `15_medical_weight` | Medical Weight Management | high | /weight-management/ | 2026-07-23 |
| `16_comprehensive_r` | Comprehensive Wellness Care | medium | / | 2026-07-24 |
| `17_iv_intranasal_well` | IV & Intranasal Wellness | low | / | 2026-07-25 |
| `18_hair_restoration` | Hair Restoration | medium | /hair-restoration-for-men/ | 2026-07-26 |
| `19_joint_pain_relief` | Joint Pain Relief | high | /joint-regeneration/ | 2026-07-27 |
| `20_aesthetic_rejuve` | Aesthetic Rejuvenation | low | /facial-microneedling-denver/ | 2026-07-28 |
| `21_mens_performan` | Men's Performance Optimization | low | /p-shot-for-erectile-dysfunction/ | 2026-07-29 |
| `22_weight_loss_pro` | Medical Weight Management | high | /weight-management/ | 2026-07-30 |
| `23_regenerative_ort` | Regenerative Orthopedics | medium | /joint-regeneration/ | 2026-07-31 |
| `24_facial_aesthetics` | Facial Aesthetics | medium | /facial-microneedling-denver/ | 2026-08-01 |
| `25_sports_injury_rec` | Sports Injury Recovery | high | /sports-injury-treatment/ | 2026-08-02 |
| `26_comprehensive` | Comprehensive Wellness Care | medium | / | 2026-08-03 |
| `27_iv_hydration_do` | IV Hydration Therapy | low | / | 2026-08-04 |
| `28_inflammation_su` | Inflammation Support | low | / | 2026-08-05 |
| `29_intranasal_welln` | IV & Intranasal Wellness | low | / | 2026-08-06 |
| `30_brain_fog_energ` | Brain Fog & Energy Support | low | / | 2026-08-07 |
| `31_muscle_recovery` | Muscle Recovery Support | low | / | 2026-08-08 |
| `32_sleep_wellness_c` | Sleep & Wellness Support | low | / | 2026-08-09 |
| `33_full_body_wellne` | Full Body Wellness | medium | / | 2026-08-10 |
| `34_skin_hair_growth` | Skin & Hair Growth Support | low | /hair-restoration-for-women/ | 2026-08-11 |
| `35_pain_manageme` | Pain Management & Relief Support | medium | /joint-regeneration/ | 2026-08-12 |
| `36_sexual_wellness` | Sexual Wellness & Vitality | low | /o-shot/ | 2026-08-13 |
| `37_frailty_aging_sou` | Healthy Aging Support | low | / | 2026-08-14 |
| `38_taste_smell_reco` | Taste & Smell Recovery Support | low | / | 2026-08-15 |
| `39_balance_wellnes` | Balance & Vestibular Wellness | low | / | 2026-08-16 |
| `40_comfortable_clin` | Our Clinic Experience | high | / | 2026-08-17 |
| `41_personalized_ble` | Personalized Wellness Blends | low | / | 2026-08-18 |
| `42_arthritis_relief_u` | Arthritis Relief & Joint Support | high | /arthritis-treatment/ | 2026-08-19 |
| `43_wellness_optimiz` | Wellness Optimization | low | / | 2026-08-20 |
| `44_plantar_fasciitis` | Plantar Fasciitis Care | high | /foot-pain-treatment/ | 2026-08-21 |
| `45_energy_boost_ca` | Energy & Vitality Support | low | / | 2026-08-22 |

**26 images are below `high` confidence.** The largest group is the IV, intranasal and general-wellness graphics, which fall back to the homepage because **the hint map has no IV-therapy page**. If the website has one, add it to `link_map_hint` and point those services' `link` at it. Mappings worth a human look:

- 13 and 36 → `/o-shot/`
- 21 → `/p-shot-for-erectile-dysfunction/`
- 20 and 24 → microneedling
- 34 → hair restoration for women
- 14 (neurotoxin and filler) → homepage

The screenshot also showed location text on many overlays, which is stored in the manifest's `location` field: Littleton, Highlands Ranch, Centennial, Aurora, Cherry Creek, Wash Park, Ken Caryl, Stapleton, Platt Park, Highlands, Columbine Valley, University Hills, Englewood, Capitol Hill.

### Sample generated copy (Instagram, image 01)
```
Ever wondered what PRP Therapy actually involves?

PRP (platelet-rich plasma) concentrates growth factors from your own blood — a regenerative option designed to support your body's natural healing.

Book a consultation to explore your options: https://beyondstemcells.com/regenerative-medicine/

#PRPTherapy #PlateletRichPlasma #JointHealth #BeyondStemCells #LittletonCO #RegenerativeMedicine
```
Typical lengths: Twitter 136–219 characters, Instagram about 350–400, Facebook about 330–360, LinkedIn about 380–410.

---

## 10. Next steps, in order

Run these on a machine (or in a sandbox) that can reach `drive.google.com`, `www.googleapis.com`, `lh3.googleusercontent.com`, `beyondstemcells.com` and `backend.blotato.com`.

```bash
cd social-syndicator
pip install -r ../requirements.txt
export BLOTATO_API_KEY=...            # never commit; never echo
# optional, makes Drive listing complete and reliable:
export GOOGLE_API_KEY=...

# 1. Replace the hand-seeded manifest with the real listing (real names, IDs, URLs)
python3 scripts/list_drive_images.py --client clients/beyond-stem-cells.yaml --validate

# 2. Live sitemap
python3 scripts/fetch_sitemap.py --client clients/beyond-stem-cells.yaml

# 3. Reset rotation state (the stored assignments refer to the truncated names and July dates)
rm output/beyond-stem-cells-used-images.json

# 4. Discover Blotato IDs, then paste them into clients/beyond-stem-cells.yaml
curl -s -H "blotato-api-key: $BLOTATO_API_KEY" https://backend.blotato.com/v2/users/me/accounts
curl -s -H "blotato-api-key: $BLOTATO_API_KEY" https://backend.blotato.com/v2/users/me/accounts/<facebookAccountId>/subaccounts
#    (and the same for LinkedIn if posting to a company page)

# 5. Regenerate with a FUTURE start date
python3 scripts/generate_posts.py --client clients/beyond-stem-cells.yaml --days 90 --start <YYYY-MM-DD>

# 6. Review service matches whose confidence isn't "high" (output/beyond-stem-cells-run-summary.json)
#    and the CSV; adjust services:/link_map_hint in the YAML and re-run step 5 if needed.

# 7. Validate (must exit 0) and dry run
python3 scripts/validate_posts.py output/beyond-stem-cells-posts.json --client clients/beyond-stem-cells.yaml --check-media
python3 scripts/post_to_blotato.py output/beyond-stem-cells-posts.json

# 8. ONLY with explicit user approval, pick ONE of:
python3 scripts/post_to_blotato.py output/beyond-stem-cells-posts.json --confirm --limit 4 --poll   # smoke test one day first
python3 scripts/post_to_blotato.py output/beyond-stem-cells-posts.json --confirm --poll            # then the rest (checkpoint skips sent)
curl -sS -X POST "$N8N_WEBHOOK_URL" -H "Content-Type: application/json" --data-binary @output/beyond-stem-cells-posts.json
```

If the work continues in a Claude Code cloud session, ask the user to add those hosts to the environment's network allowlist. Their sandbox proxy blocked all of them.

---

## 11. Known limitations and untested parts

Be honest with the user about these:

1. **The Drive scrape is untested against real HTML.** The regex in `list_via_scrape` assumes the `embeddedfolderview` markup: links like `href=".../file/d/<ID>/..."` followed by `class="flip-entry-title">NAME<`. That page could never be fetched, so the regex has never run on it. The `GOOGLE_API_KEY` Drive API path is more reliable. If the scrape returns 0 images, check the HTML and fix the regex.
2. **Detection uses file names only.** Reading the text overlays on the images is described in `SKILL.md` as something Claude does itself; no script does it. If the real file names are less descriptive than the truncated ones, detection gets worse. Spot-check images that have no match.
3. **The n8n workflow has never been imported into a real n8n instance.** The node `typeVersion`s, the use of `$getWorkflowStaticData` inside a single webhook execution, and the loop wiring should be confirmed in the user's n8n. The credential ID is a placeholder.
4. **TikTok and Pinterest are coded but disabled** for this client. TikTok hardcodes `isAiGenerated: true` and `privacyLevel: PUBLIC_TO_EVERYONE`; check both before enabling.
5. **Instagram captions include the URL, but Instagram doesn't make caption links clickable.** Consider "link in bio" wording if the client uses a link-in-bio page.
6. **Twitter threads (`additionalPosts`) are documented but not generated.** The shortener trims the copy instead.
7. **The compliance check is a regex lexicon.** It is a safety net, not a guarantee; a human should still review medical copy. The blurbs in the YAML were written to be compliant from the start.
8. **The `.sent` checkpoint key** (`platform|scheduledTime|first media URL`) collides if two posts share all three values. That doesn't happen with 1 post per day per platform, but it matters if `posts_per_day` is raised. `posts_per_day` is read from the config but the generator **currently ignores it** (it always produces 1 per day).
9. **No unit tests exist.** Verification so far: all scripts compile; the generator and validator ran end to end; the shortener was tested with oversized copy (Twitter result 278/280 with the link kept; Bluesky 251/300).

---

## 12. Conventions for whoever continues

- Develop on `claude/social-syndicator-skill-6ahg3e` and don't push to other branches without permission. No pull request has been opened; the user hasn't asked for one.
- Keep scripts client-agnostic. Client knowledge goes in `clients/<slug>.yaml` only.
- Never print or commit secrets. Never invent IDs or URLs; leave them blank and tell the user what to fill in.
- Nothing publishes without the user's explicit go-ahead. Default to dry runs.
- To onboard a new client: copy `clients/beyond-stem-cells.yaml`, replace every value (including `services:` and `hashtags:`), and run the pipeline. Outputs are namespaced by the client slug.
