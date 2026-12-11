"""Membuat 3 file credential n8n dengan ID tetap, lalu mem-patch workflow."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from env_utils import load_env

load_env(BASE / ".env")

pw = os.environ.get("POSTGRES_PASSWORD", "")
scraper = os.environ.get("SCRAPER_TOKEN", "")
key = os.environ.get("ROUTER_API_KEY", "")

missing = [n for n, v in (("POSTGRES_PASSWORD", pw), ("SCRAPER_TOKEN", scraper), ("ROUTER_API_KEY", key)) if not v]
if missing:
    sys.exit("GAGAL: variabel berikut kosong di .env -> " + ", ".join(missing))

IDS = {
    "postgres": "a1b2c3d4-0001-4000-8000-000000000001",
    "scraper": "a1b2c3d4-0002-4000-8000-000000000002",
    "router": "a1b2c3d4-0003-4000-8000-000000000003",
}

CREDS = [
    {
        "id": IDS["postgres"],
        "name": "Postgres Analytics (postgres:5432)",
        "type": "postgres",
        "data": {
            "host": "postgres",
            "port": 5432,
            "database": "analytics",
            "user": "n8n",
            "password": pw,
            "ssl": "disable",
        },
    },
    {
        "id": IDS["scraper"],
        "name": "Scraper Service X-Token",
        "type": "httpHeaderAuth",
        "data": {"name": "X-Token", "value": scraper},
    },
    {
        "id": IDS["router"],
        "name": "9Router Bearer Auth",
        "type": "httpHeaderAuth",
        "data": {"name": "Authorization", "value": "Bearer " + key},
    },
]

out_dir = BASE / "workflows" / "credentials"
out_dir.mkdir(parents=True, exist_ok=True)

for cred in CREDS:
    safe = (
        cred["name"]
        .replace(" ", "_")
        .replace("(", "")
        .replace(")", "")
        .replace(":", "")
    )
    p = out_dir / (safe + ".json")
    p.write_text(json.dumps(cred, ensure_ascii=False, indent=2), encoding="utf-8")
    print("tulis", p)

# Patch workflow: ganti placeholder ID dengan ID asli
wf_path = BASE / "workflows" / "rs_surabaya_sentiment_workflow.json"
raw = wf_path.read_text(encoding="utf-8")
patched = (
    raw.replace("REPLACE_POSTGRES_ANALYTICS_ID", IDS["postgres"])
    .replace("REPLACE_SCRAPER_HEADER_AUTH_ID", IDS["scraper"])
    .replace("REPLACE_9ROUTER_BEARER_AUTH_ID", IDS["router"])
)
wf_path.write_text(patched, encoding="utf-8")

data = json.loads(patched)
print("\nworkflow:", data.get("name"))
for n in data["nodes"]:
    print(" -", n["name"], "->", json.dumps(n.get("credentials", {}), ensure_ascii=False))

print("\nID:", json.dumps(IDS, indent=2))
