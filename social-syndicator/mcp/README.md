# n8n + MCP integration

Two delivery modes, selected by `delivery_mode` in the client YAML:

- **`direct`** — `scripts/post_to_blotato.py` calls the Blotato API itself. No n8n
  involved. Simplest; use this unless you want n8n's execution log/retries.
- **`n8n`** — the batch (`output/<client>-posts.json`) is handed to the n8n workflow
  in `n8n-workflow.json`, which loops the posts, throttles to 30 req/min, calls
  Blotato, and returns a `{succeeded, failed, failures[]}` summary.

## 1. Install the workflow

1. In n8n: **Workflows → Import from File** → `mcp/n8n-workflow.json`.
2. Create a **Header Auth** credential: header name `blotato-api-key`, value = your
   Blotato API key. Assign it to the *Send to Blotato* node. (The key lives only in
   n8n's credential store — never in the workflow JSON or this repo.)
3. Activate the workflow and note the production webhook URL:
   `https://<your-n8n-host>/webhook/blotato-batch`

### Optional: use the official Blotato community node instead of HTTP Request

n8n **Settings → Community Nodes → enable "Verified Community Nodes"** → in the
editor click **+**, search **"Blotato"** (`@blotato/n8n-nodes-blotato`, built by
Blotato and verified by n8n) → **Install**. Then replace the *Send to Blotato* HTTP
node with the Blotato node (resource *Post → Publish*), mapping the same fields
(`accountId`, `text`, `mediaUrls`, `targetType`, `scheduledTime`). On self-hosted
n8n, community nodes must be enabled in your hosting config first.
Docs: https://help.blotato.com/api/n8n/n8n-blotato-node

## 2. Environment variables

| Var | Used by | Meaning |
|-----|---------|---------|
| `BLOTATO_API_KEY` | direct mode / n8n credential value | Blotato API key |
| `N8N_URL` | MCP manager server | Base URL of your n8n instance, e.g. `https://n8n.example.com` |
| `N8N_API_KEY` | MCP manager server | n8n API key (n8n → Settings → API) |
| `N8N_WEBHOOK_URL` | n8n delivery mode | `${N8N_URL}/webhook/blotato-batch` |
| `N8N_MCP_TOKEN` | MCP Server Trigger auth | Bearer token shown on the MCP Server Trigger node |

## 3. Hand a batch to n8n (delivery_mode: n8n)

```bash
curl -sS -X POST "$N8N_WEBHOOK_URL" \
  -H "Content-Type: application/json" \
  --data-binary @output/beyond-stem-cells-posts.json
```

The response is the summary JSON from the workflow's final node.

## 4. n8n via MCP (so Claude Code can drive n8n as a tool)

There are two complementary ways to wire n8n into Claude Code's MCP settings —
add one or both to your `.mcp.json` / Claude Code MCP settings:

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
      "env": {
        "N8N_API_URL": "${N8N_URL}",
        "N8N_API_KEY": "${N8N_API_KEY}"
      }
    }
  }
}
```

- **`n8n-social-syndicator`** (native): add an **MCP Server Trigger** node to a
  workflow in your n8n instance (n8n ≥ 1.88; it's under the AI/LangChain nodes,
  `@n8n/n8n-nodes-langchain.mcpTrigger`), attach a **Custom n8n Workflow Tool**
  pointing at the *Social Syndicator - Blotato Batch Publisher* workflow, activate
  it, and copy the **production MCP URL + Bearer token** from the trigger node's
  panel into the snippet above. Claude then sees a `publish_social_batch`-style
  tool it can call with the posts payload.
  Docs: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-langchain.mcptrigger/
- **`n8n-manager`** (community, `czlonkowski/n8n-mcp`): manages n8n over its REST
  API — lets Claude list/inspect/trigger workflows and check execution results.
  Useful for monitoring batch runs and fixing failures.

### How the skill picks a mode

`delivery_mode: direct` → step 10 of SKILL.md runs `post_to_blotato.py --confirm`.
`delivery_mode: n8n` → step 10 POSTs the batch to `$N8N_WEBHOOK_URL` (or calls the
n8n MCP tool if configured). Validation (`validate_posts.py`) is required in both
modes; the n8n workflow trusts the batch it receives.

## 5. Confirm on your end (assumptions verified against docs, July 2026)

- Verified: Blotato node is `@blotato/n8n-nodes-blotato`, an n8n **verified
  community node** (install path: Settings → enable Verified Community Nodes →
  search "Blotato"); Blotato API access requires a paid plan.
- Verified: n8n exposes MCP via the **MCP Server Trigger** node; Claude Code
  connects with `"type": "http"` + the trigger's URL and Bearer token (or via an
  `mcp-remote`/`supergateway` proxy for stdio-only clients).
- **You must confirm:** your n8n version supports the MCP Server Trigger
  (≥ 1.88) and Verified Community Nodes (cloud: admin panel; self-hosted:
  `N8N_COMMUNITY_PACKAGES_ENABLED=true`); the exact MCP URL/token from your
  trigger node; your webhook base URL; and that the imported workflow's
  credential is assigned before activating.
