# Content guidelines — brand voice & compliance

These rules apply to **every** generated caption, on every platform, for every
client. The client YAML's `brand_voice` and `compliance` sections extend (never
replace) this file.

## Voice

- Match the client's `brand_voice` string. Default register: warm, credible,
  educational, hopeful — never hype, never salesy pressure.
- Write to one person ("you"), not an audience ("you all", "everyone").
- Plain language over jargon; if a clinical term is used (e.g. "PRP"), gloss it in a
  few words.
- Local flavor when the client has physical locations: rotate location mentions and
  local hashtags across the calendar.
- Vary hooks and CTAs across the calendar — no two consecutive days should open the
  same way.

## Medical / regulated-services compliance (MANDATORY for healthcare clients)

- **No treatment-outcome guarantees or cure claims.** Banned patterns include:
  "cure", "cures", "guaranteed", "guarantee", "will heal", "will fix", "proven to
  cure", "permanent results", "miracle", "100%", "pain-free life", "reverse your
  disease". `validate_posts.py` lints for these.
- **No before/after medical promises.** Describe what a service *is* and what it is
  *designed to do* — never promise a result.
- Use hedged, accurate framing: "may support", "designed to", "created to help",
  "explore whether … is right for you", "many patients ask about…".
- CTAs are soft and consultative: "Book a consultation", "Learn more", "Talk to our
  team" — never "Get cured", never medical advice ("you should…", "stop taking…").
- Do not name or imply specific patient outcomes or testimonials unless the client
  config explicitly provides approved ones.
- FDA-sensitive services (stem cells, exosomes, peptides): describe as regenerative
  *options/services offered*, never as approved treatments for named diseases.

## Links & hashtags

- Only URLs that exist in the verified link map. Never invent, shorten by hand, or
  "fix up" a URL.
- Hashtags: build from service + brand + location. Mix broad reach tags with niche
  local tags. No trending-hijack tags, nothing unrelated to the post.

## Accessibility

- Provide `altText` for Instagram describing the image content (service name +
  visual theme), not the caption repeated.
