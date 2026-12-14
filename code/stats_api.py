"""Local JSON-backed API and dashboard for Overwatch stats."""

import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import TypeAlias

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl, ValidationError

from clean_map_log import CLEANED_COLUMNS
from parse_map_stats import DEFAULT_PLAYER, parse_map_stats_text

StatValue: TypeAlias = str | int | float | None
StatRow: TypeAlias = dict[str, StatValue]

ROOT = Path(__file__).resolve().parent.parent
STATS_FILE = ROOT / "cache" / "player_stats.json"
MAP_STATS_FILE = ROOT / "cache" / "map_stats.txt"
MAP_LOG_FILE = ROOT / "cache" / "cleaned_map_log.csv"
MAP_LOG_SOURCE_FILENAME = "Log-2026-09-10-20-05-16.txt"
CODE_DIR = Path(__file__).resolve().parent
STATIC_DIR = CODE_DIR / "static"
DASHBOARD_FILE = CODE_DIR / "templates" / "stats.html"
MAX_UPLOAD_BYTES = 1_000_000


class PlayerProfile(BaseModel):
    handle: str
    details: StatRow
    image: str | None = None


class TournamentResult(BaseModel):
    date: str
    placement: str
    tier: str
    tournament: str
    team: str
    result: str
    opponent: str
    prize: str


class PlayerStats(BaseModel):
    source_url: HttpUrl
    attribution: str
    player: PlayerProfile
    statistics: StatRow
    team_history: list[StatRow]
    achievements: list[StatRow]
    tournament_results: list[TournamentResult]
    recent_matches: list[StatRow]


class MapMetrics(BaseModel):
    eliminations: int
    final_blows: int
    assists: int
    deaths: int
    kd: float
    ka_d: float
    first_death_pct: str
    team_first_death_pct: str
    damage_dealt: float
    damage_received: float
    healing_received: float
    healing_dealt: float
    dd_hr: float
    ults_charged: int
    ults_used: int


class MapStat(BaseModel):
    scrim_id: str
    map_id: str
    source_url: HttpUrl
    role: str
    team: str
    time_played: str
    metrics: MapMetrics


class MapStatsFile(BaseModel):
    player: str
    maps: list[MapStat]


class PerTenMinutes(BaseModel):
    eliminations: float | None
    assists: float | None
    deaths: float | None
    damage_dealt: float | None
    healing_dealt: float | None


class MapTotals(BaseModel):
    maps_played: int
    total_time_played: str
    per_10_minutes: PerTenMinutes
    eliminations: int
    final_blows: int
    assists: int
    deaths: int
    kd: float | None
    ka_d: float | None
    first_death_pct_avg: float | None
    team_first_death_pct_avg: float | None
    damage_dealt: float
    damage_received: float
    healing_received: float
    healing_dealt: float
    dd_hr: float | None
    ults_charged: int
    ults_used: int


class MapStatsResponse(BaseModel):
    player: str
    maps: list[MapStat]
    totals: MapTotals | None


class MapLogSummary(BaseModel):
    source_filename: str
    map_name: str
    game_mode: str
    total_events: int
    event_counts: dict[str, int]
    arlanta_events: int
    arlanta_event_counts: dict[str, int]


app = FastAPI(title="Arlanta Overwatch Stats", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard() -> HTMLResponse:
    try:
        page = DASHBOARD_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Dashboard template is unavailable.") from exc
    return HTMLResponse(page)


@app.get("/api/stats", response_model=PlayerStats, summary="Get player stats")
def get_stats() -> PlayerStats:
    try:
        data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
        return PlayerStats.model_validate(data)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not load valid player stats from {STATS_FILE.name}: {exc}",
        ) from exc


def parse_duration(duration: str) -> int:
    match = re.fullmatch(r"(\d+)m\s*(\d+)s", duration.strip())
    if match is None:
        raise ValueError(f"Invalid time_played value: {duration!r}")
    minutes, seconds = (int(value) for value in match.groups())
    return minutes * 60 + seconds


def parse_percentage(percentage: str) -> float:
    if not percentage.endswith("%"):
        raise ValueError(f"Invalid percentage value: {percentage!r}")
    try:
        return float(percentage[:-1])
    except ValueError as exc:
        raise ValueError(f"Invalid percentage value: {percentage!r}") from exc


def format_duration(total_seconds: int) -> str:
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m {seconds}s"
    return f"{minutes}m {seconds}s"


def aggregate_map_stats(maps: list[MapStat]) -> MapTotals:
    metrics = [map_stat.metrics for map_stat in maps]

    def total(metric: str) -> int | float:
        return sum(getattr(map_metrics, metric) for map_metrics in metrics)

    eliminations = total("eliminations")
    final_blows = total("final_blows")
    assists = total("assists")
    deaths = total("deaths")
    damage_dealt = round(total("damage_dealt"), 2)
    healing_received = round(total("healing_received"), 2)
    first_death_percentages = [
        value
        for value in (parse_percentage(item.first_death_pct) for item in metrics)
        if value != 0
    ]
    team_first_death_percentages = [
        value
        for value in (parse_percentage(item.team_first_death_pct) for item in metrics)
        if value != 0
    ]

    durations = [parse_duration(map_stat.time_played) for map_stat in maps]
    total_seconds = sum(durations)

    def per_ten_minutes(metric: str) -> float | None:
        values = []
        eligible_seconds = []
        for map_stat, duration in zip(maps, durations):
            value = getattr(map_stat.metrics, metric)
            if value == 0:
                continue
            if duration == 0:
                raise ValueError(f"Cannot calculate {metric} for a map with zero time played.")
            values.append(value)
            eligible_seconds.append(duration)
        if not values:
            return None
        return round(sum(values) * 600 / sum(eligible_seconds), 2)

    return MapTotals(
        maps_played=len(maps),
        total_time_played=format_duration(total_seconds),
        per_10_minutes=PerTenMinutes(
            eliminations=per_ten_minutes("eliminations"),
            assists=per_ten_minutes("assists"),
            deaths=per_ten_minutes("deaths"),
            damage_dealt=per_ten_minutes("damage_dealt"),
            healing_dealt=per_ten_minutes("healing_dealt"),
        ),
        eliminations=eliminations,
        final_blows=final_blows,
        assists=assists,
        deaths=deaths,
        kd=round(final_blows / deaths, 2) if deaths else None,
        ka_d=round((final_blows + assists) / deaths, 2) if deaths else None,
        first_death_pct_avg=(
            round(sum(first_death_percentages) / len(first_death_percentages), 1)
            if first_death_percentages
            else None
        ),
        team_first_death_pct_avg=(
            round(sum(team_first_death_percentages) / len(team_first_death_percentages), 1)
            if team_first_death_percentages
            else None
        ),
        damage_dealt=damage_dealt,
        damage_received=round(total("damage_received"), 2),
        healing_received=healing_received,
        healing_dealt=round(total("healing_dealt"), 2),
        dd_hr=round(damage_dealt / healing_received, 2) if healing_received else None,
        ults_charged=total("ults_charged"),
        ults_used=total("ults_used"),
    )


def build_map_stats_response(text: str) -> MapStatsResponse:
    stats = MapStatsFile.model_validate(parse_map_stats_text(text))
    return MapStatsResponse(
        player=stats.player,
        maps=stats.maps,
        totals=aggregate_map_stats(stats.maps),
    )


@app.get(
    "/api/map-stats",
    response_model=MapStatsResponse,
    summary="Get player stats by map and totals",
)
def get_map_stats() -> MapStatsResponse:
    if not MAP_STATS_FILE.exists():
        # Nothing uploaded yet: an empty result, not an error.
        return MapStatsResponse(player=DEFAULT_PLAYER, maps=[], totals=None)
    try:
        return build_map_stats_response(MAP_STATS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not load valid map stats from {MAP_STATS_FILE.name}: {exc}",
        ) from exc


@app.post(
    "/api/map-stats/upload",
    response_model=MapStatsResponse,
    summary="Replace the map stats source with an uploaded ParserTime export",
)
async def upload_map_stats(file: UploadFile) -> MapStatsResponse:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The stats file must be 1 MB or smaller.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400, detail="The stats file must be a UTF-8 text file."
        ) from exc

    try:
        response = build_map_stats_response(text)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=400, detail=f"Could not read {file.filename or 'the file'}: {exc}"
        ) from exc

    # Only a file that parsed cleanly replaces the current source.
    temp_file = MAP_STATS_FILE.with_suffix(".txt.tmp")
    try:
        temp_file.write_text(text, encoding="utf-8")
        temp_file.replace(MAP_STATS_FILE)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not save the stats file: {exc}") from exc
    return response


def read_cleaned_map_log() -> list[dict[str, str]]:
    with MAP_LOG_FILE.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(CLEANED_COLUMNS):
            raise ValueError(f"Unexpected columns in {MAP_LOG_FILE.name}.")
        return list(reader)


@app.get("/api/map-log", response_model=MapLogSummary, summary="Get cleaned map-log summary")
def get_map_log_summary() -> MapLogSummary:
    try:
        rows = read_cleaned_map_log()
        match_start = next(row for row in rows if row["event_type"] == "match_start")
        match_fields = json.loads(match_start["fields_json"])
        if len(match_fields) < 2:
            raise ValueError("The match_start event is missing map metadata.")

        event_counts = Counter(row["event_type"] for row in rows)
        arlanta_event_counts = Counter(
            row["event_type"] for row in rows if row["player"] == "Arlanta"
        )
        return MapLogSummary(
            source_filename=MAP_LOG_SOURCE_FILENAME,
            map_name=match_fields[0],
            game_mode=match_fields[1],
            total_events=len(rows),
            event_counts=dict(event_counts.most_common()),
            arlanta_events=sum(arlanta_event_counts.values()),
            arlanta_event_counts=dict(arlanta_event_counts.most_common()),
        )
    except (OSError, csv.Error, json.JSONDecodeError, StopIteration, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not load valid cleaned map log from {MAP_LOG_FILE.name}: {exc}",
        ) from exc


@app.get("/api/map-log/cleaned.csv", summary="Download cleaned map log")
def download_cleaned_map_log() -> FileResponse:
    if not MAP_LOG_FILE.is_file():
        raise HTTPException(
            status_code=503,
            detail=f"Cleaned map log is unavailable: {MAP_LOG_FILE.name}.",
        )
    return FileResponse(
        MAP_LOG_FILE,
        media_type="text/csv",
        filename="cleaned_map_log.csv",
    )
