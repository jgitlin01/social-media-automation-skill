"""Shared helpers for social-syndicator scripts. Stdlib + PyYAML only."""
import os
import re
import urllib.request

import yaml

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(SKILL_ROOT, "output")


def load_client(path: str) -> dict:
    with open(path) as fh:
        cfg = yaml.safe_load(fh)
    for key in ("client", "drive", "schedule", "platforms"):
        if key not in cfg:
            raise SystemExit(f"client config missing required section: {key}")
    return cfg


def client_slug(cfg: dict) -> str:
    return re.sub(r"[^a-z0-9]+", "-", cfg["client"]["name"].lower()).strip("-")


def output_path(cfg: dict, suffix: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return os.path.join(OUTPUT_DIR, f"{client_slug(cfg)}-{suffix}")


def http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "social-syndicator/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens from a filename or URL slug."""
    text = re.sub(r"\.[a-z0-9]{2,5}$", "", text, flags=re.I)  # strip extension
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if t and not t.isdigit()]
