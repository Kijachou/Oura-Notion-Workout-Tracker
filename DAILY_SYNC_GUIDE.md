# Daily Sync: Technical Deep Dive

This document explains how the daily automatic sync works, including what shell scripts and plist files are, and how macOS's launchd runs your sync.

---

## Table of Contents

1. [What Is a .sh File?](#what-is-a-sh-file)
2. [What Is the Setup Script Doing?](#what-is-the-setup-script-doing)
3. [What Is a .plist File?](#what-is-a-plist-file)
4. [What Is launchd?](#what-is-launchd)
5. [How the Sync Runs Every Day](#how-the-sync-runs-every-day)
6. [The Full Flow, Step by Step](#the-full-flow-step-by-step)

---

## What Is a .sh File?

A `.sh` file is a **shell script** — a text file containing commands that your computer runs one after another, as if you had typed them in the terminal yourself.

### Shell vs. Bash

- **Shell** — The program that reads your commands and runs them (e.g. Terminal on Mac).
- **Bash** — One specific shell program. On macOS, the default shell is often **zsh**, but bash is still installed and widely used.
- The first line `#!/bin/bash` tells the system: “run this file with bash.” It’s called a **shebang**.

### Why Use a Shell Script?

Instead of typing several commands by hand every time, you put them in a script. Running `./setup_daily_sync.sh` does the same as running all those commands in sequence.

---

## What Is the Setup Script Doing?

Here’s `setup_daily_sync.sh` explained line by line.

### Line 1: Shebang

```bash
#!/bin/bash
```

Tells macOS: “execute this file with `/bin/bash`.”

### Line 5: Fail Fast

```bash
set -e
```

If any command in the script fails, the script stops immediately instead of continuing. This avoids running later steps when something earlier went wrong.

### Lines 7–11: Variables

```bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR"
PLIST_NAME="com.oura-notion-sync"
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"
PLIST_DEST="$LAUNCH_AGENTS/${PLIST_NAME}.plist"
```

- **`$0`** — Path to the script (e.g. `/Users/vanessa/Cursor/Oura Notion Workout Tracker/setup_daily_sync.sh`).
- **`dirname "$0"`** — Directory containing the script (the project folder).
- **`cd "..." && pwd`** — Change into that directory and print its full path, so we get the project path even if you run the script from somewhere else.
- **`$HOME`** — Your home directory (e.g. `/Users/vanessa`).
- **`PLIST_DEST`** — Where the final plist will be saved: `~/Library/LaunchAgents/com.oura-notion-sync.plist`.

### Line 14: Fill In the Path

```bash
sed "s|PLACEHOLDER_PROJECT_PATH|$PROJECT_DIR|g" "$PROJECT_DIR/com.oura-notion-sync.plist" > "$PLIST_DEST"
```

- **`sed`** — A tool that edits text. Here it replaces every occurrence of `PLACEHOLDER_PROJECT_PATH` with your actual project path (e.g. `/Users/vanessa/Cursor/Oura Notion Workout Tracker`).
- **`> "$PLIST_DEST"`** — Writes the result to the LaunchAgents folder.
- The template plist in your project has placeholders. This step creates a copy with real paths so launchd knows where to find Python and the script.

### Lines 17–18: Register the Job

```bash
launchctl unload "$PLIST_DEST" 2>/dev/null || true
launchctl load "$PLIST_DEST"
```

- **`launchctl unload`** — If the job was already loaded, unload it first. `2>/dev/null || true` hides errors (e.g. “job not loaded”) and prevents the script from stopping.
- **`launchctl load`** — Load the plist so launchd starts managing the job.
- After this, launchd will run the sync according to the schedule in the plist.

### Lines 20–28: Output

The rest of the script just prints instructions for changing the time, stopping, and viewing logs.

---

## What Is a .plist File?

A **plist** (Property List) is an XML file macOS uses for configuration. Many system tools and services read plist files to know what to do.

### Structure of Our Plist

| Key | Purpose |
|-----|---------|
| **Label** | Unique name for the job. launchd uses it to refer to this job. |
| **ProgramArguments** | The command to run. First item is the program; the rest are arguments. Here: `python` and `sync_oura_to_notion.py`. |
| **WorkingDirectory** | Directory to run in. Affects where relative paths and `.env` are resolved. |
| **StartCalendarInterval** | When to run. `Hour: 8`, `Minute: 0` means every day at 8:00 AM. |
| **StandardOutPath** | Where to send normal output (e.g. print statements). |
| **StandardErrorPath** | Where to send errors. Both go to `sync.log`. |

### Why Use Placeholders?

The template plist in your project uses `PLACEHOLDER_PROJECT_PATH` because your project could live anywhere (e.g. `/Users/vanessa/...` or `/Users/john/Documents/...`). The setup script fills in the correct path for your machine when you run it.

---

## What Is launchd?

**launchd** is macOS’s system for starting and managing background processes. It replaces older tools like cron on Mac.

### What launchd Does

- Runs programs at specified times.
- Runs programs when you log in.
- Can restart programs if they crash.
- Manages jobs defined in plist files.

### Where launchd Looks for Jobs

| Location | Scope |
|----------|--------|
| `~/Library/LaunchAgents/` | Per-user jobs (load when you log in) |
| `/Library/LaunchAgents/` | All users |
| `/Library/LaunchDaemons/` | System-wide, run even when no one is logged in |

Our job lives in `~/Library/LaunchAgents/` so it runs under your user account and only when you’re logged in.

### load vs. unload

- **`launchctl load path/to/file.plist`** — Register the job. launchd reads the plist and will run it on schedule.
- **`launchctl unload path/to/file.plist`** — Deregister the job. launchd stops managing it.

---

## How the Sync Runs Every Day

1. **At 8:00 AM** (or whatever time is set in the plist), launchd runs the command defined in `ProgramArguments`.
2. It executes:
   ```
   /Users/vanessa/Cursor/Oura Notion Workout Tracker/.venv/bin/python /Users/vanessa/Cursor/Oura Notion Workout Tracker/sync_oura_to_notion.py
   ```
3. Your virtual environment’s Python runs the sync script with access to its packages and your `.env`.
4. Print output and errors go to `sync.log`.
5. The process exits when the script finishes. launchd does not keep it running.

### If Your Mac Is Asleep at 8:00 AM

- launchd cannot run anything while the Mac is asleep.
- That run is skipped. There is no automatic “catch-up” when you wake the Mac.
- The next run is at the next scheduled time (e.g. 8:00 AM the next day).

---

## The Full Flow, Step by Step

### One-Time Setup (when you run `./setup_daily_sync.sh`)

1. You run `./setup_daily_sync.sh`.
2. The script resolves the project path.
3. It reads `com.oura-notion-sync.plist` and replaces `PLACEHOLDER_PROJECT_PATH` with that path.
4. It writes the result to `~/Library/LaunchAgents/com.oura-notion-sync.plist`.
5. It runs `launchctl load` so launchd picks up the job.

### Every Day at 8:00 AM (when the Mac is awake)

1. launchd checks its schedule and sees that the `com.oura-notion-sync` job is due.
2. It starts a process with:
   - Executable: `.../project/.venv/bin/python`
   - Argument: `.../project/sync_oura_to_notion.py`
   - Working directory: project folder
3. Python runs the sync script.
4. The script loads `.env`, talks to Notion and Oura, and updates pages.
5. Output is appended to `sync.log`.
6. The process exits.

### To Stop Daily Sync

1. You run `launchctl unload ~/Library/LaunchAgents/com.oura-notion-sync.plist`.
2. launchd removes the job from its schedule.
3. The sync no longer runs automatically. The plist file stays on disk; you can load it again later if you want.

---

## Summary

| Component | Role |
|-----------|------|
| **setup_daily_sync.sh** | Shell script that customizes the plist and registers the job with launchd |
| **com.oura-notion-sync.plist** | Configuration file that tells launchd what to run and when |
| **launchd** | macOS service that runs the sync on schedule |
| **sync_oura_to_notion.py** | The actual sync logic (unchanged whether run manually or by launchd) |
| **sync.log** | File where launchd sends the script’s output and errors |
