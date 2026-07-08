# Blotato API contract (v2) — cheat sheet

- **Base URL:** `https://backend.blotato.com/v2`
- **Auth header:** `blotato-api-key: <API_KEY>` — read from env var `BLOTATO_API_KEY`. Never hardcode or print it.
- **Rate limit:** 30 requests/minute. Throttle to ≥2.1s between requests (`post_to_blotato.py` does this).
- API access requires a paying Blotato subscription.
- Docs: https://help.blotato.com/api/start · https://help.blotato.com/api/api-reference/publish-post

## Step 0 (once per client): discover account IDs

```
GET /v2/users/me/accounts
```
→ returns `accountId` per connected platform.

For Facebook Pages / LinkedIn company pages:
```
GET /v2/users/me/accounts/{accountId}/subaccounts
```
→ returns `pageId`.

**Cache these in the client YAML** (`platforms.<name>.accountId` / `pageId` / `boardId`).
Never guess them — if blank, run the discovery call and fill them in.

## Publish / schedule a post

```
POST /v2/posts
Content-Type: application/json
blotato-api-key: <API_KEY>
```

```json
{
  "post": {
    "accountId": "<id>",
    "content": {
      "text": "<copy incl. link>",
      "mediaUrls": ["<public image url>"],
      "platform": "twitter"
    },
    "target": { "targetType": "twitter" }
  },
  "scheduledTime": "2026-07-20T09:00:00-06:00"
}
```

### ⚠️ Pitfall #1: scheduling fields are ROOT-LEVEL

`scheduledTime` and `useNextFreeSlot` are **siblings of `post`, NOT nested inside
it**. If you nest them inside `post`, Blotato silently ignores them and the post
**publishes immediately**. `validate_posts.py` rejects nested scheduling fields.

- `scheduledTime`: ISO-8601 with timezone offset (e.g. `2026-07-20T09:00:00-06:00`).
  If set, `useNextFreeSlot` is ignored.
- `useNextFreeSlot: true`: use the account's next free schedule slot instead.

### ⚠️ Pitfall #2: platform must match targetType

`post.content.platform` MUST equal `post.target.targetType`.
Valid values: `twitter`, `linkedin`, `facebook`, `instagram`, `pinterest`, `tiktok`,
`threads`, `bluesky`, `youtube`.

### Media

`mediaUrls` accepts any **publicly accessible** URL — no upload step needed. For
Google Drive images the folder must be shared "anyone with the link"; use the direct
form `https://lh3.googleusercontent.com/d/<fileId>` (fallback:
`https://drive.google.com/uc?export=download&id=<fileId>`) and verify each URL
returns an `image/*` content type before scheduling.

### Platform-specific `target` fields

| Platform  | Required in `target`                            | Optional |
|-----------|--------------------------------------------------|----------|
| twitter   | `targetType`                                     | thread via `additionalPosts` |
| facebook  | `targetType`, `pageId`                           | `link` (preview), `mediaType` |
| linkedin  | `targetType`                                     | `pageId` (company page) |
| instagram | `targetType`                                     | `mediaType`, `altText` |
| pinterest | `targetType`, `boardId`                          | `title`, `link` |
| tiktok    | `targetType`, `privacyLevel`, `disabledComments`, `disabledDuet`, `disabledStitch`, `isBrandedContent`, `isYourBrand`, `isAiGenerated` | |
| threads / bluesky | `targetType`                             | |

### Response & status

`POST /v2/posts` → returns `postSubmissionId`.
Confirm with `GET /v2/posts/{postSubmissionId}` (Get Post Status).
Failed posts are listed at https://my.blotato.com/failed — the most common cause is
malformed JSON, so always run `validate_posts.py` before sending.
