#!/usr/bin/env python3
"""
Quick test of Notion API connection. Run: python test_notion_connection.py
"""
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

# Load .env from the same directory as this script (not cwd)
_script_dir = Path(__file__).resolve().parent
_env_path = _script_dir / ".env"
loaded = load_dotenv(_env_path, override=True)
print(f"Loading .env from: {_env_path}")
if not _env_path.exists():
    print("  WARNING: .env file not found at that path!")
elif not loaded:
    print("  (File found but no variables loaded)")

NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "").strip()
NOTION_WORKOUT_DB_ID = os.environ.get("NOTION_WORKOUT_DB_ID", "").strip()

if NOTION_TOKEN == "your_notion_internal_integration_token_here" or NOTION_WORKOUT_DB_ID == "your_workout_log_database_id_here":
    print("\n⚠️  Your .env file still contains PLACEHOLDER values, not real credentials.")
    print(f"   Edit this file and replace the placeholders: {_env_path}")
    print("   Make sure to SAVE the file after editing.")
    exit(1)

if not NOTION_TOKEN:
    print("ERROR: NOTION_TOKEN is empty or not set in .env")
    exit(1)
if not NOTION_WORKOUT_DB_ID:
    print("ERROR: NOTION_WORKOUT_DB_ID is empty or not set in .env")
    exit(1)

headers = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
}

print("Testing Notion connection...")
print(f"  Token: {NOTION_TOKEN[:15]}...{NOTION_TOKEN[-4:] if len(NOTION_TOKEN) > 20 else '...'}")
print(f"  Database ID: {NOTION_WORKOUT_DB_ID[:12]}...")

resp = requests.get(
    f"https://api.notion.com/v1/databases/{NOTION_WORKOUT_DB_ID}",
    headers=headers,
    timeout=10,
)

if resp.status_code == 200:
    data = resp.json()
    title = data.get("title", [{}])[0].get("plain_text", "Untitled")
    print("\n✓ Success! Notion connection works.")
    print(f"  Database title: {title}")
else:
    print(f"\n✗ Failed: HTTP {resp.status_code}")
    try:
        err = resp.json()
        code = err.get("code", "")
        msg = err.get("message", resp.text)
        print(f"  Code: {code}")
        print(f"  Message: {msg}")
        if code == "unauthorized" or "invalid" in msg.lower():
            print("\n  → Make sure the integration is shared with this database:")
            print("    Database → ⋯ → Connections → Add your integration")
    except Exception:
        print(f"  Response: {resp.text[:200]}")
