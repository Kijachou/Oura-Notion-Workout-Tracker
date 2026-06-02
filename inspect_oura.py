#!/usr/bin/env python3
"""
Fetch and print raw Oura API data.
Run: python inspect_oura.py
      python inspect_oura.py 2026-03-20 2026-03-22
      python inspect_oura.py --schema              # Show property names only (no full data)
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
import requests

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)
token = os.environ.get("OURA_ACCESS_TOKEN", "").strip()
if not token:
    print("Set OURA_ACCESS_TOKEN in .env")
    exit(1)

headers = {"Authorization": f"Bearer {token}"}
base = "https://api.ouraring.com/v2/usercollection"

args = [a for a in sys.argv[1:] if not a.startswith("--")]
schema_only = "--schema" in sys.argv or "-s" in sys.argv

start_date = args[0] if len(args) > 0 else "2026-03-17"
end_date = args[1] if len(args) > 1 else "2026-03-18"
print(f"Date range: {start_date} to {end_date}\n")

print("=== WORKOUTS ===\n")
resp = requests.get(
    f"{base}/workout",
    headers=headers,
    params={"start_date": start_date, "end_date": end_date},
    timeout=30,
)
workout_data = resp.json()

if schema_only:
    print("Response keys:", list(workout_data.keys()))
    items = workout_data.get("data") or workout_data.get("workouts") or []
    if items:
        print("Workout properties:", list(items[0].keys()) if isinstance(items[0], dict) else "N/A")
    else:
        print("No workouts in range.")
else:
    print(json.dumps(workout_data, indent=2))

print("\n=== HEART RATE (day) ===\n")
resp2 = requests.get(
    f"{base}/heartrate",
    headers=headers,
    params={"start_date": start_date, "end_date": end_date},
    timeout=30,
)
hr_data = resp2.json()

if schema_only:
    print("Response keys:", list(hr_data.keys()))
    items = hr_data.get("data") or hr_data.get("heartrate") or []
    if items:
        print("Heart rate sample properties:", list(items[0].keys()) if isinstance(items[0], dict) else "N/A")
    else:
        print("No heart rate data in range.")
else:
    print(json.dumps(hr_data, indent=2))
