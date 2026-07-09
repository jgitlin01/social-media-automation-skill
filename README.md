# social-media-automation-skill

Home of **social-syndicator**, a portable [Claude Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills)
that turns a Google Drive folder of branded marketing images into months of
scheduled, platform-optimized social posts published via
[Blotato](https://www.blotato.com/) (direct REST API or an n8n workflow).

```
social-syndicator/
├── SKILL.md                      # the skill: operating procedure + state rules
├── references/                   # Blotato API contract, platform limits, compliance
├── scripts/                      # Drive listing, sitemap parsing, generation, validation, publishing
├── clients/beyond-stem-cells.yaml# per-client config (copy this to onboard a new client)
├── output/                       # generated calendars, posts.json, round-robin state
└── mcp/                          # n8n workflow export + n8n-via-MCP setup
```

## Quick start (per client)

```bash
pip install -r requirements.txt          # PyYAML only; everything else is stdlib

cd social-syndicator
python3 scripts/list_drive_images.py --client clients/beyond-stem-cells.yaml --validate
python3 scripts/fetch_sitemap.py     --client clients/beyond-stem-cells.yaml
python3 scripts/generate_posts.py    --client clients/beyond-stem-cells.yaml --days 90
python3 scripts/validate_posts.py    output/beyond-stem-cells-posts.json \
                                     --client clients/beyond-stem-cells.yaml --check-media
# review output/beyond-stem-cells-calendar.csv, then, and only then:
BLOTATO_API_KEY=... python3 scripts/post_to_blotato.py output/beyond-stem-cells-posts.json --confirm
```

Nothing publishes without `--confirm`. Secrets come from env vars only
(`BLOTATO_API_KEY`, `N8N_API_KEY`). See `social-syndicator/mcp/README.md` for the
n8n delivery mode and MCP wiring.

Optional Xquik CSV or JSON exports can be listed in `source_context.files` inside
the client YAML. They are counted in the run summary for human review and used
only as source context for draft themes.
