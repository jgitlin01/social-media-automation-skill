# Platform rules — limits & formatting

Generate one tailored variant per enabled platform. `validate_posts.py` enforces the
hard limits below and every auto-shortened post must be logged in the run summary.
Truncate/rewrite to fit **before** scheduling — never let Blotato reject a post over
length.

| Platform  | Hard limit (chars) | Hashtags | Notes |
|-----------|--------------------|----------|-------|
| twitter   | 280 (count the link's full length — Blotato regular accounts don't get t.co discounting) | 1–2 | If copy needs more room, use a thread via `additionalPosts`. Hook first, link last. |
| instagram | 2,200 | up to 8–10 | Front-load the hook (first ~125 chars show before "more"). Links aren't clickable in captions — still include the URL, and mention "link in bio" if the client uses one. Supply `altText`. Multiple images → carousel via multiple `mediaUrls`. |
| linkedin  | 3,000 | 3–5 | Professional, educational tone. Link in body. Short paragraphs, no wall of text. |
| facebook  | ~63,000 (practical target ≤ 1,000) | 3–5 | Pass `link` in `target` for the preview card. Conversational tone. |
| threads   | 500 | 0–3 | Casual, conversational. |
| bluesky   | 300 | 0–2 | Counted like Twitter; keep tight. |
| pinterest | description 800 (from `content.text`) | 2–4 | Requires `boardId`; supply `title` (≤100) and `link` in `target`. |
| tiktok    | caption 2,200 | 3–5 | Requires the disclosure booleans in `target` (see blotato-api.md). Image posts become photo-mode carousels. |

## Copy structure (all platforms)

1. **Hook** — one line, curiosity or benefit, no clickbait, no hype.
2. **Value message** — 1–3 sentences, educational, compliant (see content-guidelines.md).
3. **CTA** — soft: "Learn more", "Book a consultation", "Explore options".
4. **Link** — the verified landing-page URL (from the link map; never invented).
5. **Hashtags** — mix of broad (#RegenerativeMedicine) and niche/local
   (#DenverWellness, #LittletonCO), counts per the table above.

## Validation requirements

- Final character count must be ≤ the platform's hard limit **including the link and
  hashtags**.
- Auto-shortening order: drop hashtags from the end → tighten value message →
  shorten hook. Never drop the link.
- Log every post that was auto-shortened (platform, date, original → final count).
- Verify each `mediaUrls` entry is publicly reachable and `image/*` before sending.
