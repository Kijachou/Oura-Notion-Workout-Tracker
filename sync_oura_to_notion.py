import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

# Load .env from the same directory as this script (not cwd)
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)


NOTION_TOKEN = os.environ.get("NOTION_TOKEN")
NOTION_WORKOUT_DB_ID = os.environ.get("NOTION_WORKOUT_DB_ID")

# Property names in your Notion database (override in .env if you renamed them)
NOTION_PROP_OURA_ID = os.environ.get("NOTION_PROP_OURA_ID", "Oura Workout ID")
NOTION_PROP_AVG_HR = os.environ.get("NOTION_PROP_AVG_HR", "Avg HR")
NOTION_PROP_MAX_HR = os.environ.get("NOTION_PROP_MAX_HR", "Max HR")
NOTION_PROP_CALORIES = os.environ.get("NOTION_PROP_CALORIES", "Calories")
NOTION_PROP_DURATION = os.environ.get("NOTION_PROP_DURATION", "Duration")
NOTION_PROP_INTENSITY = os.environ.get("NOTION_PROP_INTENSITY", "Intensity")

OURA_ACCESS_TOKEN = os.environ.get("OURA_ACCESS_TOKEN")

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

OURA_API_BASE = "https://api.ouraring.com/v2"

# How close in time (minutes) a Notion workout must be to an Oura workout (override in .env)
MATCH_THRESHOLD_MINUTES = int(os.environ.get("MATCH_THRESHOLD_MINUTES", "180"))  # default 3 hours

# Set to "1" or "true" to print Oura API responses for HR debugging
DEBUG_OURA_HR = os.environ.get("DEBUG_OURA_HR", "").lower() in ("1", "true", "yes")


class ConfigError(Exception):
    pass


_PLACEHOLDERS = {
    "NOTION_TOKEN": "your_notion_internal_integration_token_here",
    "NOTION_WORKOUT_DB_ID": "your_workout_log_database_id_here",
}


def _validate_config() -> None:
    """Check for placeholder or invalid config before calling APIs."""
    for name, placeholder in _PLACEHOLDERS.items():
        value = os.environ.get(name, "").strip()
        if not value:
            raise ConfigError(
                f"Missing required environment variable: {name}. "
                f"Add it to your .env file."
            )
        if value == placeholder:
            raise ConfigError(
                f"{name} is still set to the placeholder value. "
                f"Replace it in .env with your actual value.\n"
                f"  • NOTION_TOKEN: Create an integration at notion.so/my-integrations, "
                f"copy the Internal Integration Secret, and share the database with it.\n"
                f"  • NOTION_WORKOUT_DB_ID: Open your workout database in Notion, "
                f"copy the ID from the URL (the part after the workspace and before the ?)."
            )


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def get_notion_headers() -> Dict[str, str]:
    token = _require_env("NOTION_TOKEN")
    return {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def get_oura_headers() -> Dict[str, str]:
    token = _require_env("OURA_ACCESS_TOKEN")
    return {
        "Authorization": f"Bearer {token}",
    }


def parse_iso_datetime(value: str) -> datetime:
    # Oura and Notion both use ISO 8601; ensure timezone-aware UTC
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fetch_notion_workouts_without_oura(
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    Query the Notion Workout log database for pages that do not yet have an Oura Workout ID.
    Returns a list of lightweight dicts with page_id and workout_time.
    """
    db_id = _require_env("NOTION_WORKOUT_DB_ID")

    url = f"{NOTION_API_BASE}/databases/{db_id}/query"
    payload: Dict[str, Any] = {
        "filter": {
            "property": NOTION_PROP_OURA_ID,
            "rich_text": {"is_empty": True},
        },
        "page_size": limit,
    }

    resp = requests.post(url, headers=get_notion_headers(), json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    results: List[Dict[str, Any]] = []

    for page in data.get("results", []):
        props = page.get("properties", {})

        # Prefer explicit Workout time property if present, otherwise fall back to Created time
        workout_time: Optional[datetime] = None

        if "Workout time" in props and props["Workout time"]["date"]:
            date_info = props["Workout time"]["date"]
            if date_info and date_info.get("start"):
                workout_time = parse_iso_datetime(date_info["start"])
        elif "Created time" in props and props["Created time"].get("created_time"):
            workout_time = parse_iso_datetime(props["Created time"]["created_time"])

        if workout_time is None:
            # Skip pages we cannot timestamp
            continue

        results.append(
            {
                "page_id": page["id"],
                "workout_time": workout_time,
            }
        )

    return results


def fetch_oura_workouts_for_date(target_date: datetime) -> List[Dict[str, Any]]:
    """
    Fetch Oura workouts for target_date ±1 day (handles timezone edge cases).
    """
    headers = get_oura_headers()

    day_start = target_date.astimezone(timezone.utc).date()
    start_date = (day_start - timedelta(days=1)).isoformat()
    end_date = (day_start + timedelta(days=2)).isoformat()

    params = {
        "start_date": start_date,
        "end_date": end_date,
    }

    url = f"{OURA_API_BASE}/usercollection/workout"
    resp = requests.get(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    return data.get("data", []) or data.get("workouts", [])


def pick_best_matching_workout(
    workout_time: datetime, oura_workouts: List[Dict[str, Any]]
) -> Tuple[Optional[Dict[str, Any]], Optional[float]]:
    """
    Given a Notion workout time and a list of Oura workouts, pick the closest by start time.
    Returns (best_workout, diff_in_minutes).
    """
    best: Optional[Dict[str, Any]] = None
    best_diff: Optional[float] = None

    for ow in oura_workouts:
        start_raw = ow.get("start_datetime") or ow.get("start_time") or ow.get("start")
        if not start_raw:
            continue

        try:
            start_dt = parse_iso_datetime(start_raw)
        except Exception:
            continue

        diff_minutes = abs((start_dt - workout_time).total_seconds()) / 60.0

        if best_diff is None or diff_minutes < best_diff:
            best = ow
            best_diff = diff_minutes

    return best, best_diff


def fetch_hr_summary_for_oura_workout(workout: Dict[str, Any]) -> Tuple[Optional[float], Optional[int]]:
    """
    Try to compute average and max HR for an Oura workout.
    First, see if the workout summary already has it; otherwise fall back to a heart rate timeseries call.
    """
    if DEBUG_OURA_HR:
        import json
        print("  [DEBUG] Oura workout object keys:", list(workout.keys()))
        print("  [DEBUG] Oura workout (redacted):", json.dumps({k: v for k, v in workout.items() if k not in ("source",)}, default=str)[:500])

    # If workout already contains HR summary fields, prefer those
    # Check multiple possible field names (Oura API may vary)
    avg_hr = (
        workout.get("average_heart_rate")
        or workout.get("avg_hr")
        or workout.get("average_heartrate")
        or (workout.get("heart_rate") or {}).get("average")
        or (workout.get("metrics") or {}).get("average_heart_rate")
    )
    max_hr = (
        workout.get("max_heart_rate")
        or workout.get("max_hr")
        or workout.get("maximum_heartrate")
        or (workout.get("heart_rate") or {}).get("max")
        or (workout.get("metrics") or {}).get("max_heart_rate")
    )

    if avg_hr is not None and max_hr is not None:
        try:
            return float(avg_hr), int(max_hr)
        except (TypeError, ValueError):
            pass

    # Fall back to heart rate timeseries API
    start_raw = workout.get("start_datetime") or workout.get("start_time") or workout.get("start")
    end_raw = workout.get("end_datetime") or workout.get("end_time") or workout.get("end")

    if not start_raw or not end_raw:
        if DEBUG_OURA_HR:
            print("  [DEBUG] No start/end time in workout, cannot fetch HR timeseries")
        return None, None

    start_dt = parse_iso_datetime(start_raw)
    end_dt = parse_iso_datetime(end_raw)

    headers = get_oura_headers()

    # Oura heart rate API accepts start_date/end_date (YYYY-MM-DD); also try start_datetime/end_datetime
    start_date = start_dt.date().isoformat()
    end_date = end_dt.date().isoformat()

    for params in [
        {"start_date": start_date, "end_date": end_date},
        {
            "start_datetime": start_dt.isoformat().replace("+00:00", "Z"),
            "end_datetime": end_dt.isoformat().replace("+00:00", "Z"),
        },
    ]:
        url = f"{OURA_API_BASE}/usercollection/heartrate"
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except requests.HTTPError as e:
            if DEBUG_OURA_HR:
                print(f"  [DEBUG] Heart rate API failed with params {params}: {e}")
            continue

        # Response may use "data", "heartrate", or other keys
        samples = data.get("data") or data.get("heartrate") or []

        if DEBUG_OURA_HR:
            print(f"  [DEBUG] Heart rate API params: {params}")
            print(f"  [DEBUG] Response keys: {list(data.keys())}")
            print(f"  [DEBUG] Sample count: {len(samples)}")
            if samples and len(samples) > 0:
                print(f"  [DEBUG] First sample keys: {list(samples[0].keys()) if isinstance(samples[0], dict) else 'not dict'}")

        values: List[float] = []
        for sample in samples:
            if not isinstance(sample, dict):
                continue
            # Filter to samples within workout time range (when API returns date range)
            ts = sample.get("timestamp") or sample.get("timestamp_iso") or sample.get("time")
            if ts:
                try:
                    sample_dt = parse_iso_datetime(ts) if isinstance(ts, str) else None
                    if sample_dt and not (start_dt <= sample_dt <= end_dt):
                        continue
                except Exception:
                    pass
            bpm = sample.get("bpm") or sample.get("heart_rate") or sample.get("heartrate")
            if bpm is None:
                continue
            try:
                values.append(float(bpm))
            except (TypeError, ValueError):
                continue

        if values:
            avg = sum(values) / len(values)
            max_val = max(values)
            if DEBUG_OURA_HR:
                print(f"  [DEBUG] Computed avg={avg:.1f}, max={int(max_val)} from {len(values)} samples")
            return avg, int(max_val)

    if DEBUG_OURA_HR:
        print("  [DEBUG] No heart rate samples found from API")
    return None, None


def extract_calories_and_duration(workout: Dict[str, Any]) -> Tuple[Optional[int], Optional[int]]:
    """
    Extract calories and duration (minutes) from an Oura workout.
    Returns (calories, duration_minutes).
    Oura's API may not include duration directly; we compute it from start/end if needed.
    """
    calories = (
        workout.get("calories")
        or workout.get("energy_burned")
        or workout.get("active_calories")
        or (workout.get("metrics") or {}).get("calories")
    )
    duration_sec = (
        workout.get("duration")
        or workout.get("workout_duration")
        or workout.get("total_duration")
    )
    duration_min: Optional[int] = None
    if duration_sec is not None:
        try:
            duration_min = int(round(float(duration_sec) / 60))
        except (TypeError, ValueError):
            pass
    # Oura v2 API often omits duration; compute from start_datetime and end_datetime
    if duration_min is None:
        start_raw = workout.get("start_datetime") or workout.get("start_time") or workout.get("start")
        end_raw = workout.get("end_datetime") or workout.get("end_time") or workout.get("end")
        if start_raw and end_raw:
            try:
                start_dt = parse_iso_datetime(start_raw)
                end_dt = parse_iso_datetime(end_raw)
                duration_sec = (end_dt - start_dt).total_seconds()
                duration_min = int(round(duration_sec / 60))
            except (TypeError, ValueError):
                pass
    try:
        c = int(round(float(calories))) if calories is not None else None
    except (TypeError, ValueError):
        c = None
    return c, duration_min


def extract_intensity(workout: Dict[str, Any]) -> Optional[str]:
    """
    Extract intensity from an Oura workout (e.g. "low", "medium", "high").
    Returns capitalized for Notion Select (e.g. "Low", "Medium", "High").
    """
    intensity = workout.get("intensity")
    if not intensity or not isinstance(intensity, str):
        return None
    return intensity.capitalize()


def update_notion_workout_with_oura(
    page_id: str,
    oura_workout_id: str,
    avg_hr: Optional[float],
    max_hr: Optional[int],
    calories: Optional[int] = None,
    duration_minutes: Optional[int] = None,
    intensity: Optional[str] = None,
) -> None:
    """
    Update a Notion workout page with Oura fields.
    """
    url = f"{NOTION_API_BASE}/pages/{page_id}"

    properties: Dict[str, Any] = {
        NOTION_PROP_OURA_ID: {
            "rich_text": [
                {
                    "type": "text",
                    "text": {"content": oura_workout_id},
                }
            ]
        },
    }

    if avg_hr is not None:
        properties[NOTION_PROP_AVG_HR] = {"number": round(float(avg_hr), 1)}
    if max_hr is not None:
        properties[NOTION_PROP_MAX_HR] = {"number": int(max_hr)}
    if calories is not None:
        properties[NOTION_PROP_CALORIES] = {"number": calories}
    if duration_minutes is not None:
        properties[NOTION_PROP_DURATION] = {"number": duration_minutes}
    if intensity is not None:
        properties[NOTION_PROP_INTENSITY] = {"select": {"name": intensity}}

    resp = requests.patch(
        url,
        headers=get_notion_headers(),
        json={"properties": properties},
        timeout=30,
    )
    resp.raise_for_status()


def sync_once(limit: int = 5) -> None:
    """
    Process up to `limit` Notion workouts that don't have Oura data yet.
    """
    workouts = fetch_notion_workouts_without_oura(limit=limit)

    if not workouts:
        print("No Notion workouts without Oura data found.")
        return

    print(f"Found {len(workouts)} Notion workouts to process.")

    for item in workouts:
        page_id = item["page_id"]
        workout_time: datetime = item["workout_time"]

        print(f"\nProcessing Notion page {page_id} at {workout_time.isoformat()}...")

        oura_workouts = fetch_oura_workouts_for_date(workout_time)
        if not oura_workouts:
            print("  No Oura workouts found for that day (±1 day).")
            continue

        best, diff_minutes = pick_best_matching_workout(workout_time, oura_workouts)

        if best is None or diff_minutes is None:
            print("  Could not find a suitable Oura workout match.")
            continue

        print(f"  Best Oura match diff: {diff_minutes:.1f} minutes (threshold: {MATCH_THRESHOLD_MINUTES})")

        if diff_minutes > MATCH_THRESHOLD_MINUTES:
            print(
                f"  Match outside threshold; skipping. "
                f"(Add MATCH_THRESHOLD_MINUTES=360 to .env for 6-hour window)"
            )
            continue

        oura_id = str(best.get("id") or best.get("uuid") or best.get("label") or "unknown")

        avg_hr, max_hr = fetch_hr_summary_for_oura_workout(best)
        calories, duration_min = extract_calories_and_duration(best)
        intensity = extract_intensity(best)
        print(f"  HR: avg={avg_hr}, max={max_hr} | Calories: {calories} | Duration: {duration_min} min | Intensity: {intensity}")

        update_notion_workout_with_oura(
            page_id, oura_id, avg_hr, max_hr,
            calories=calories, duration_minutes=duration_min, intensity=intensity,
        )
        print("  Notion page updated.")


def main() -> None:
    try:
        _validate_config()
        sync_once(limit=20)
    except ConfigError as exc:
        print(f"Configuration error: {exc}")
    except requests.HTTPError as exc:
        print(f"HTTP error from API: {exc} -> {getattr(exc.response, 'text', '')}")


if __name__ == "__main__":
    main()

