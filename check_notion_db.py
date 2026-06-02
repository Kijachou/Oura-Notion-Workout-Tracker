#!/usr/bin/env python3
"""
Inspect your Notion workout database: schema, property names, and sample entries.
Run: python check_notion_db.py
"""
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "").strip()
NOTION_WORKOUT_DB_ID = os.environ.get("NOTION_WORKOUT_DB_ID", "").strip()

if not NOTION_TOKEN or not NOTION_WORKOUT_DB_ID:
    print("ERROR: Set NOTION_TOKEN and NOTION_WORKOUT_DB_ID in .env")
    exit(1)

headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

# 1. Get database schema
print("Fetching database schema...\n")
resp = requests.get(
    f"https://api.notion.com/v1/databases/{NOTION_WORKOUT_DB_ID}",
    headers=headers,
    timeout=10,
)
resp.raise_for_status()
db = resp.json()

title = db.get("title", [{}])[0].get("plain_text", "Untitled")
print(f"Database: {title}")
print("\nProperties (the script expects exact names):")
for name, prop in db.get("properties", {}).items():
    ptype = prop.get("type", "?")
    print(f"  • {name!r}  →  type: {ptype}")

# 2. Query WITHOUT filter - how many total pages?
print("\n---")
print("Querying pages (no filter)...")
resp2 = requests.post(
    f"https://api.notion.com/v1/databases/{NOTION_WORKOUT_DB_ID}/query",
    headers=headers,
    json={"page_size": 100},
    timeout=10,
)
resp2.raise_for_status()
data = resp2.json()
pages = data.get("results", [])
print(f"Total pages returned: {len(pages)}")

# 3. Check what the sync script looks for
required = "Oura Workout ID"
time_props = ["Workout time", "Created time"]
has_oura = required in db.get("properties", {})
has_time = any(p in db.get("properties", {}) for p in time_props)

optional_props = ["Avg HR", "Max HR", "Calories", "Duration", "Intensity"]
has_optional = {p: p in db.get("properties", {}) for p in optional_props}

print("\n---")
print("Sync script requirements:")
print(f"  • Property {required!r} (rich_text):  {'✓ found' if has_oura else '✗ MISSING'}")
print(f"  • Property 'Workout time' or 'Created time':  {'✓ found' if has_time else '✗ MISSING'}")
print("  • Optional (for Oura data):")
for p in optional_props:
    print(f"      {p!r}:  {'✓ found' if has_optional[p] else '✗ missing'}")

if not has_oura:
    print(f"\n  → Add a property named exactly '{required}' (Rich text) to your database.")
if not has_time and "Created time" not in db.get("properties", {}):
    print("  → You need 'Workout time' (Date) or rely on 'Created time' (automatic).")

# 4. Sample: show Oura Workout ID status for first few pages
if pages and has_oura:
    print("\n---")
    print("Sample of first 5 pages (Oura Workout ID status):")
    for i, page in enumerate(pages[:5]):
        props = page.get("properties", {})
        oura_prop = props.get(required, {})
        oura_val = ""
        if oura_prop.get("type") == "rich_text" and oura_prop.get("rich_text"):
            oura_val = oura_prop["rich_text"][0].get("plain_text", "")
        status = "EMPTY (would sync)" if not oura_val else f"has value: {oura_val[:20]}..."
        print(f"  {i+1}. {status}")
