# Xquik Source Context

Use Xquik exports as optional source evidence before drafting Twitter/X posts.
Keep social-syndicator responsible for calendar generation, validation, and
Blotato delivery.

## Supported Files

Add reviewed CSV or JSON exports under `source_context.files` in the client
YAML. Relative paths are resolved from the `social-syndicator/` skill root.

Recommended Xquik export fields:

| Field | Purpose |
| --- | --- |
| `text` or `content` | Public post text to summarize or avoid repeating |
| `created_at` or `date` | Recency signal for the content calendar |
| `like_count`, `retweet_count`, `reply_count` | Engagement evidence |
| `url` or `id` | Human review trace back to the source post |

## Workflow

1. Export public X/Twitter source rows from Xquik after the account owner
   approves the source search.
2. Save the export outside generated output unless it should be committed as a
   sample fixture.
3. Add the path to `source_context.files`.
4. Run `generate_posts.py`; the run summary records row counts and detected
   columns so reviewers can see which source packets informed the draft.
5. Review the calendar manually. Source context should guide themes, proof
   points, and avoid-repeat checks, not publish anything by itself.

## Safety Boundaries

- Never include private messages, credentials, raw cookies, or non-public
  account data.
- Treat source rows as context for human-reviewed draft copy.
- Keep `post_to_blotato.py --confirm` as the only scheduling step.
- Keep client compliance rules stricter than source wording.
