"""FastAPI website and API for Overwatch stats.

Run it from the terminal, then open http://127.0.0.1:8000/

    uvicorn stats_api:app --app-dir code --reload
"""

import csv
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from clean_map_log import CLEANED_COLUMNS
from parse_map_stats import is_digits, parse_map_stats_text
from parse_match_log import looks_like_match_log, parse_match_log_text

# Where the files are.
ROOT = Path(__file__).resolve().parent.parent
CODE_DIR = Path(__file__).resolve().parent
STATS_FILE = ROOT / "cache" / "player_stats.json"
MAP_LOG_FILE = ROOT / "cache" / "cleaned_map_log.csv"
MAP_LOG_SOURCE_FILENAME = "Log-2026-09-10-20-05-16.txt"
STATIC_DIR = CODE_DIR / "static"
DASHBOARD_FILE = CODE_DIR / "templates" / "stats.html"

# The largest stats file someone can upload (10 MB; match logs can be big).
MAX_UPLOAD_BYTES = 10_000_000

# The sections that player_stats.json must have.
REQUIRED_STATS_KEYS = [
    "source_url",
    "attribution",
    "player",
    "statistics",
    "team_history",
    "achievements",
    "tournament_results",
    "recent_matches",
]

app = FastAPI(title="Arlanta Overwatch Stats", version="1.0.0")

# Serve images and other files from code/static at /static/...
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------------------------------------------------------------------------
# Web page
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    try:
        with open(DASHBOARD_FILE, encoding="utf-8") as file:
            page = file.read()
    except OSError:
        raise HTTPException(status_code=500, detail="Dashboard template is unavailable.")
    return HTMLResponse(page)


# ---------------------------------------------------------------------------
# Overview tab: player profile, teams and tournament results
# ---------------------------------------------------------------------------


@app.get("/api/stats", summary="Get player stats")
def get_stats():
    try:
        with open(STATS_FILE, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"Could not load valid player stats from {STATS_FILE.name}: {error}",
        )

    # Make sure no section is missing before sending it to the page.
    for key in REQUIRED_STATS_KEYS:
        if key not in data:
            raise HTTPException(
                status_code=503,
                detail=f"Could not load valid player stats from {STATS_FILE.name}: missing '{key}'.",
            )
    return data


# ---------------------------------------------------------------------------
# Total Stats tab: totals calculated from an uploaded stats file
# ---------------------------------------------------------------------------


def parse_duration(duration):
    """Turn a time like '15m 10s' into seconds (910)."""
    error_message = f"Invalid time_played value: '{duration}'"
    parts = duration.strip().split("m")  # "15m 10s" -> ["15", " 10s"]
    if len(parts) != 2:
        raise ValueError(error_message)

    minutes = parts[0]
    seconds = parts[1].strip()
    if not seconds.endswith("s"):
        raise ValueError(error_message)
    seconds = seconds[:-1]  # drop the "s"

    if not is_digits(minutes) or not is_digits(seconds):
        raise ValueError(error_message)
    return int(minutes) * 60 + int(seconds)


def parse_percentage(percentage):
    """Turn '16.7%' into 16.7."""
    if not percentage.endswith("%"):
        raise ValueError(f"Invalid percentage value: '{percentage}'")
    try:
        return float(percentage[:-1])
    except ValueError:
        raise ValueError(f"Invalid percentage value: '{percentage}'")


def format_duration(total_seconds):
    """Turn seconds into text like '3h 24m 42s' (or '12m 5s' if under an hour)."""
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    if hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    return f"{minutes}m {seconds}s"


def add_up(maps, metric):
    """Add one stat (like "deaths") across all maps."""
    values = []
    for map_stat in maps:
        values.append(map_stat["metrics"][metric])
    return sum(values)


def average_nonzero_percentage(maps, metric):
    """Average a percentage stat, skipping maps where it is 0 (N/A).

    Returns None if every map is 0.
    """
    values = []
    for map_stat in maps:
        value = parse_percentage(map_stat["metrics"][metric])
        if value != 0:
            values.append(value)

    if len(values) == 0:
        return None
    return round(sum(values) / len(values), 1)


def per_ten_minutes(maps, metric):
    """Combined value of a stat for every 10 minutes played.

    Maps where the stat is 0 (N/A) are skipped, along with their time played.
    Returns None if every map is 0.
    """
    values = []
    seconds_played = []
    for map_stat in maps:
        value = map_stat["metrics"][metric]
        if value == 0:
            continue
        seconds = parse_duration(map_stat["time_played"])
        if seconds == 0:
            raise ValueError(f"Cannot calculate {metric} for a map with zero time played.")
        values.append(value)
        seconds_played.append(seconds)

    if len(values) == 0:
        return None
    return round(sum(values) * 600 / sum(seconds_played), 2)


def divide_or_none(top, bottom):
    """Divide and round to 2 decimals, or return None when dividing by zero."""
    if bottom == 0:
        return None
    return round(top / bottom, 2)


def calculate_totals(maps):
    """Combine every map's stats into one set of totals."""
    total_seconds = 0
    for map_stat in maps:
        total_seconds = total_seconds + parse_duration(map_stat["time_played"])

    final_blows = add_up(maps, "final_blows")
    assists = add_up(maps, "assists")
    deaths = add_up(maps, "deaths")
    damage_dealt = round(add_up(maps, "damage_dealt"), 2)
    healing_received = round(add_up(maps, "healing_received"), 2)

    return {
        "maps_played": len(maps),
        "total_time_played": format_duration(total_seconds),
        "per_10_minutes": {
            "eliminations": per_ten_minutes(maps, "eliminations"),
            "assists": per_ten_minutes(maps, "assists"),
            "deaths": per_ten_minutes(maps, "deaths"),
            "damage_dealt": per_ten_minutes(maps, "damage_dealt"),
            "healing_dealt": per_ten_minutes(maps, "healing_dealt"),
        },
        "eliminations": add_up(maps, "eliminations"),
        "final_blows": final_blows,
        "assists": assists,
        "deaths": deaths,
        "kd": divide_or_none(final_blows, deaths),
        "ka_d": divide_or_none(final_blows + assists, deaths),
        "first_death_pct_avg": average_nonzero_percentage(maps, "first_death_pct"),
        "team_first_death_pct_avg": average_nonzero_percentage(maps, "team_first_death_pct"),
        "damage_dealt": damage_dealt,
        "damage_received": round(add_up(maps, "damage_received"), 2),
        "healing_received": healing_received,
        "healing_dealt": round(add_up(maps, "healing_dealt"), 2),
        "dd_hr": divide_or_none(damage_dealt, healing_received),
        "ults_charged": add_up(maps, "ults_charged"),
        "ults_used": add_up(maps, "ults_used"),
    }


@app.post(
    "/api/map-stats/upload",
    summary="Calculate map stats and totals from an uploaded ParserTime export or match log",
)
def upload_map_stats(file: UploadFile):
    """Read the uploaded stats file and send back its maps and totals.

    The file can be a ParserTime export or a raw match log (Log-....txt).

    Nothing is saved on the server, so the stats are only shown until the
    page is refreshed. (FastAPI needs ": UploadFile" to know this is a file.)
    """
    # Read at most 1 byte more than the limit, so we can tell if it is too big.
    raw_bytes = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The stats file must be 10 MB or smaller.")

    try:
        text = raw_bytes.decode("utf-8-sig")  # utf-8-sig also handles files saved by Notepad
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="The stats file must be a UTF-8 text file.")

    file_name = file.filename
    if not file_name:
        file_name = "the file"

    try:
        if looks_like_match_log(text):
            stats = parse_match_log_text(text, file_name=file.filename)
        else:
            stats = parse_map_stats_text(text)
        totals = calculate_totals(stats["maps"])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=f"Could not read {file_name}: {error}")

    return {"player": stats["player"], "maps": stats["maps"], "totals": totals}


# ---------------------------------------------------------------------------
# Cleaned map log (made by clean_map_log.py)
# ---------------------------------------------------------------------------


def read_cleaned_map_log():
    """Read the cleaned map log CSV into a list of dictionaries (one per event)."""
    rows = []
    with open(MAP_LOG_FILE, newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != CLEANED_COLUMNS:
            raise ValueError(f"Unexpected columns in {MAP_LOG_FILE.name}.")
        for row in reader:
            rows.append(row)
    return rows


def get_count(pair):
    """Used for sorting: pair is (event_type, count), and we sort by count."""
    return pair[1]


def count_event_types(rows, player=None):
    """Count events by type, most common first. Pass a player to count only theirs."""
    counts = {}
    for row in rows:
        if player is not None and row["player"] != player:
            continue
        event_type = row["event_type"]
        if event_type in counts:
            counts[event_type] = counts[event_type] + 1
        else:
            counts[event_type] = 1

    # Sort from most to least common. Ties keep the order they were first seen.
    sorted_pairs = sorted(counts.items(), key=get_count, reverse=True)
    sorted_counts = {}
    for event_type, count in sorted_pairs:
        sorted_counts[event_type] = count
    return sorted_counts


@app.get("/api/map-log", summary="Get cleaned map-log summary")
def get_map_log_summary():
    try:
        rows = read_cleaned_map_log()

        # The match_start event lists the map name and game mode.
        match_start = None
        for row in rows:
            if row["event_type"] == "match_start":
                match_start = row
                break
        if match_start is None:
            raise ValueError("No match_start event found.")

        match_fields = json.loads(match_start["fields_json"])
        if len(match_fields) < 2:
            raise ValueError("The match_start event is missing map metadata.")

        event_counts = count_event_types(rows)
        arlanta_event_counts = count_event_types(rows, player="Arlanta")
    except (OSError, csv.Error, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"Could not load valid cleaned map log from {MAP_LOG_FILE.name}: {error}",
        )

    return {
        "source_filename": MAP_LOG_SOURCE_FILENAME,
        "map_name": match_fields[0],
        "game_mode": match_fields[1],
        "total_events": len(rows),
        "event_counts": event_counts,
        "arlanta_events": sum(arlanta_event_counts.values()),
        "arlanta_event_counts": arlanta_event_counts,
    }


@app.get("/api/map-log/cleaned.csv", summary="Download cleaned map log")
def download_cleaned_map_log():
    if not MAP_LOG_FILE.is_file():
        raise HTTPException(
            status_code=503,
            detail=f"Cleaned map log is unavailable: {MAP_LOG_FILE.name}.",
        )
    return FileResponse(MAP_LOG_FILE, media_type="text/csv", filename="cleaned_map_log.csv")
