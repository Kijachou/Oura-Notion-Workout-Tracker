# Oura ↔ Notion Workout Tracker

This app syncs workout data from your **Oura Ring** to a **Notion** workout log database. It matches workouts by date and time, then fills in the Oura Workout ID, average heart rate, max heart rate, calories, duration, and intensity for each matching entry.

---

## Table of Contents

1. [Overview](#overview)
2. [Setup](#setup)
3. [Running the Sync](#running-the-sync)
4. [Daily Automatic Sync](#daily-automatic-sync)
5. [Troubleshooting](#troubleshooting)
6. [Code Walkthrough](#code-walkthrough)

---

## Overview

### What It Does

- Finds workouts in your Notion database that don't have Oura data yet
- Looks up matching workouts in Oura (by date and time)
- Updates Notion with: **Oura Workout ID**, **Avg HR**, **Max HR**, **Calories**, **Duration**, and **Intensity**

### Notion Database Requirements

Your workout database should have:

| Property        | Type      | Purpose                                           |
|----------------|-----------|---------------------------------------------------|
| Oura Workout ID| Rich text | Stores the linked Oura workout ID (can be empty)  |
| Workout time   | Date      | Used to match with Oura (or use Created time)     |
| Avg HR         | Number    | Average heart rate (optional)                     |
| Max HR         | Number    | Maximum heart rate (optional)                     |
| Calories       | Number    | Calories burned (optional)                        |
| Duration       | Number    | Workout duration in minutes (optional)            |
| Intensity      | Select    | Low / Medium / High (optional)                    |

### File Structure

```
Oura Notion Workout Tracker/
├── .env                    # Your secrets (create from .env.example)
├── .env.example            # Template for .env
├── sync_oura_to_notion.py  # Main sync script
├── get_oura_token.py       # OAuth flow for Oura (alternative to Personal Access Token)
├── test_notion_connection.py  # Test Notion API connection
├── check_notion_db.py      # Inspect your Notion database schema
├── inspect_oura.py         # Fetch raw Oura API data (workouts, heart rate)
├── setup_daily_sync.sh     # Enable daily automatic sync
├── com.oura-notion-sync.plist  # macOS launchd config
├── requirements.txt        # Python dependencies
├── README.md               # This file
└── DAILY_SYNC_GUIDE.md     # Deep dive on daily sync (launchd, plist, shell scripts)
```

---

## Setup

### 1. Prerequisites

- Python 3.8+
- Oura Ring account with workout data
- Notion account with a workout database

### 2. Install Dependencies

```bash
cd "Oura Notion Workout Tracker"
python -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Notion Setup

1. **Create an integration**
   - Go to [notion.so/my-integrations](https://www.notion.so/my-integrations)
   - Create a new integration
   - Copy the **Internal Integration Secret**

2. **Share your database**
   - Open your workout database in Notion
   - Click **⋯** (three dots) → **Connections** → **Add connections**
   - Select your integration

3. **Get the database ID**
   - Open your workout database as a full page
   - Copy the ID from the URL: `https://www.notion.so/workspace/abc123def456?v=...`
   - The ID is the `abc123def456` part (32 characters, may include hyphens)

### 4. Oura Setup (Personal Access Token)

For personal use, a **Personal Access Token** is simplest:

1. Go to [cloud.ouraring.com/personal-access-tokens](https://cloud.ouraring.com/personal-access-tokens)
2. Sign in and create a new token
3. Copy it (you’ll only see it once)

### 5. Configure `.env`

Copy `.env.example` to `.env` and fill in your values:

```
NOTION_TOKEN=secret_your_actual_notion_token
NOTION_WORKOUT_DB_ID=your_32_char_database_id

OURA_ACCESS_TOKEN=your_oura_personal_access_token
```

**Optional overrides** (if you renamed properties in Notion):

```
NOTION_PROP_OURA_ID=Oura Workout ID
NOTION_PROP_AVG_HR=Avg HR
NOTION_PROP_MAX_HR=Max HR
NOTION_PROP_CALORIES=Calories
NOTION_PROP_DURATION=Duration
NOTION_PROP_INTENSITY=Intensity
MATCH_THRESHOLD_MINUTES=180
DEBUG_OURA_HR=1
```

---

## Running the Sync

### Manual Sync

```bash
source .venv/bin/activate
python sync_oura_to_notion.py
```

The script processes up to 20 workouts per run. If you have more, run it again until you see "No Notion workouts without Oura data found."

### Test Your Connection

```bash
python test_notion_connection.py    # Test Notion
python check_notion_db.py           # Inspect Notion database schema
python inspect_oura.py              # View raw Oura API data (workouts, heart rate)
python inspect_oura.py --schema     # Show Oura API property names only
python inspect_oura.py 2026-03-20 2026-03-22   # Specify date range
```

---

## Daily Automatic Sync

The sync can run automatically every day at 8:00 AM (when your Mac is awake). See [DAILY_SYNC_GUIDE.md](DAILY_SYNC_GUIDE.md) for a technical deep dive.

### Enable

```bash
./setup_daily_sync.sh
```

### Change the Time

Edit the plist:

```bash
open ~/Library/LaunchAgents/com.oura-notion-sync.plist
```

Change `Hour` (0–23) and `Minute` (0–59), then reload:

```bash
launchctl unload ~/Library/LaunchAgents/com.oura-notion-sync.plist
launchctl load ~/Library/LaunchAgents/com.oura-notion-sync.plist
```

### Stop Daily Sync

```bash
launchctl unload ~/Library/LaunchAgents/com.oura-notion-sync.plist
```

### View Logs

```bash
cat sync.log
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "API token is invalid" | Check `NOTION_TOKEN`, ensure the integration is shared with the database |
| "Max HR is not a property" | Add `NOTION_PROP_MAX_HR=YourPropertyName` to `.env` if you renamed it |
| "No Oura workouts found" | Oura may not have data for that day; check the Oura app |
| Workouts don’t match | Increase `MATCH_THRESHOLD_MINUTES=360` in `.env` |
| Placeholders still showing | Make sure you edited `.env` (not `.env.example`) and saved |
| Oura ID synced but no Avg/Max HR | Add `DEBUG_OURA_HR=1` to `.env` and run to see API responses. To retry: clear Oura ID in Notion, then run sync again. |
| "Intensity" property error | Ensure your Select has options named exactly **Low**, **Medium**, **High** (capitalized). |

---

## Code Walkthrough

### `sync_oura_to_notion.py` — Main Sync Script

The main script that performs the sync.

#### Configuration (Lines 1–30)

- Loads `.env` from the script’s directory (`override=True` so `.env` overrides shell variables)
- Reads `NOTION_TOKEN`, `NOTION_WORKOUT_DB_ID`, `OURA_ACCESS_TOKEN`
- Optional: `NOTION_PROP_*` for custom property names, `MATCH_THRESHOLD_MINUTES` for the time window

#### Helper Functions

**`_validate_config()`** — Checks for placeholder values before making API calls.

**`get_notion_headers()` / `get_oura_headers()`** — Build HTTP headers with Bearer tokens.

**`parse_iso_datetime()`** — Parses ISO 8601 strings into timezone‑aware UTC datetimes for consistent comparison.

#### Core Logic

**`fetch_notion_workouts_without_oura(limit)`**

1. Queries the Notion database with filter: `Oura Workout ID` is empty
2. For each page, extracts `workout_time` from "Workout time" or "Created time"
3. Returns a list of `{page_id, workout_time}`

**`fetch_oura_workouts_for_date(target_date)`**

1. Computes a date range: target date ±1 day (to handle timezones)
2. Calls Oura API `GET /v2/usercollection/workout` with `start_date` and `end_date`
3. Returns the list of workouts

**`pick_best_matching_workout(workout_time, oura_workouts)`**

1. For each Oura workout, parses its start time
2. Computes time difference in minutes from the Notion workout time
3. Returns the workout with the smallest difference

**`fetch_hr_summary_for_oura_workout(workout)`**

1. Tries to read `average_heart_rate` and `max_heart_rate` from the workout object
2. If missing, calls Oura heart rate API for that workout’s time range
3. Computes average and max from the samples

**`extract_calories_and_duration(workout)`**

1. Extracts calories from `calories`, `energy_burned`, or `active_calories`
2. Extracts duration from `duration` (seconds), or computes it from `start_datetime` and `end_datetime` when not provided
3. Returns calories and duration in minutes

**`extract_intensity(workout)`**

1. Extracts intensity (e.g. "low", "medium", "high") from the workout
2. Returns capitalized for Notion Select (Low, Medium, High)

**`update_notion_workout_with_oura(...)`**

1. Builds a PATCH payload with Oura Workout ID, Avg HR, Max HR, Calories, Duration, Intensity
2. Sends `PATCH /v1/pages/{page_id}` to Notion

**`sync_once(limit)`** — Orchestrates the sync:

1. Fetches Notion workouts without Oura data
2. For each: fetch Oura workouts for that date, pick best match, check threshold
3. If match is within threshold: fetch HR, extract calories/duration/intensity, update Notion page

**`main()`** — Validates config, runs `sync_once(limit=20)`, catches errors.

---

### `get_oura_token.py` — OAuth Token Helper

Alternative to a Personal Access Token. Uses the OAuth 2.0 authorization code flow.

#### Flow

1. **`build_authorize_url()`** — Builds the Oura authorization URL with `client_id`, `redirect_uri`, `scope`, `state`
2. User opens the URL, logs in, approves
3. Oura redirects to `redirect_uri?code=XXX`
4. **`exchange_code_for_token()`** — Sends `code` to Oura’s token endpoint
5. Returns `access_token` and `refresh_token`

#### Usage

Run `python get_oura_token.py`, paste the redirect URL when prompted, then copy the token into `.env` as `OURA_ACCESS_TOKEN`.

---

### `test_notion_connection.py` — Notion Connection Test

Checks that Notion is configured correctly.

#### Steps

1. Loads `.env` from the script directory
2. Detects placeholder values and exits with a clear message
3. Calls `GET /v1/databases/{id}` on the Notion API
4. On success: prints the database title
5. On failure: prints the error code and message

---

### `check_notion_db.py` — Database Inspector

Shows your Notion database structure and whether it matches what the sync expects.

#### Steps

1. Fetches the database schema via `GET /v1/databases/{id}`
2. Lists all properties (name and type)
3. Queries pages (no filter) to count entries
4. Checks for required properties: "Oura Workout ID", "Workout time" or "Created time"
5. For the first 5 pages, shows whether Oura Workout ID is empty or filled

Use this to confirm property names and fix mismatches.

---

### `inspect_oura.py` — Oura API Data Inspector

Fetches and displays raw Oura API data for workouts and heart rate.

#### Usage

```bash
python inspect_oura.py                    # Default date range
python inspect_oura.py 2026-03-20 2026-03-22   # Custom date range
python inspect_oura.py --schema           # Show property names only (no full data)
```

#### Output

- **Workouts** — Full JSON or property keys (id, activity, calories, day, distance, end_datetime, intensity, label, source, start_datetime)
- **Heart rate** — Full JSON or property keys (timestamp, bpm, source)

Use `--schema` to see what fields Oura returns without printing the full timeline.

---

### `setup_daily_sync.sh` — Daily Sync Setup

Bash script that installs the launchd job.

#### Steps

1. Resolves the project directory path
2. Replaces `PLACEHOLDER_PROJECT_PATH` in the plist with that path
3. Writes the plist to `~/Library/LaunchAgents/com.oura-notion-sync.plist`
4. Runs `launchctl load` to register the job

---

### `com.oura-notion-sync.plist` — launchd Configuration

XML config for macOS launchd:

- **ProgramArguments** — Run `.venv/bin/python` and `sync_oura_to_notion.py`
- **WorkingDirectory** — Project directory (replaced by `setup_daily_sync.sh`)
- **StartCalendarInterval** — Run at Hour 8, Minute 0 (8:00 AM) daily
- **StandardOutPath / StandardErrorPath** — Log output to `sync.log`
