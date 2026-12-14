"""Parse a ParserTime per-map stats export (plain text) into map-stat records.

The export lists one block per map:

    Scrim 4866 · Map 17531
    Support · Team 2 · 15m 10s

    Eliminations
    16
    ...
    Ults used
    7
    Open ParserTime record

Each stat is a label line followed by a value line. "N/A" is stored as zero
(or "0.0%" for percentages), and thousands separators are removed.
"""

import argparse
import json
import re
from pathlib import Path

DEFAULT_PLAYER = "Arlanta"
PARSERTIME_TEAM_ID = "886"
SOURCE_URL_TEMPLATE = (
    "https://parsertime.app/{team_id}/scrim/{scrim_id}/map/{map_id}/player/{player}"
)

MAP_HEADER = re.compile(r"Scrim\s+(\d+)\s*·\s*Map\s+(\d+)", re.IGNORECASE)
LINK_LINE = "open parsertime record"
MISSING = "n/a"

# Label in the export -> (metric key, value type)
METRIC_LABELS = {
    "eliminations": ("eliminations", int),
    "final blows": ("final_blows", int),
    "assists": ("assists", int),
    "deaths": ("deaths", int),
    "k/d": ("kd", float),
    "ka/d": ("ka_d", float),
    "1st death %": ("first_death_pct", "percent"),
    "team 1st death %": ("team_first_death_pct", "percent"),
    "damage dealt": ("damage_dealt", float),
    "damage received": ("damage_received", float),
    "healing received": ("healing_received", float),
    "healing dealt": ("healing_dealt", float),
    "dd/hr": ("dd_hr", float),
    "ults charged": ("ults_charged", int),
    "ults used": ("ults_used", int),
}
METRIC_KEYS = [key for key, _ in METRIC_LABELS.values()]


def parse_value(raw: str, kind, line_number: int):
    value = raw.strip()
    if kind == "percent":
        if value.lower() == MISSING:
            return "0.0%"
        if not re.fullmatch(r"\d+(?:\.\d+)?%", value):
            raise ValueError(f"Line {line_number}: expected a percentage, got {raw!r}.")
        return value

    if value.lower() == MISSING:
        return kind(0)
    number = value.replace(",", "")
    try:
        return kind(number)
    except ValueError as exc:
        expected = "a whole number" if kind is int else "a number"
        raise ValueError(f"Line {line_number}: expected {expected}, got {raw!r}.") from exc


def parse_summary_line(line: str, line_number: int) -> tuple[str, str, str]:
    parts = [part.strip() for part in line.split("·")]
    if len(parts) != 3 or not all(parts):
        raise ValueError(
            f"Line {line_number}: expected 'Role · Team · time played', got {line!r}."
        )
    return parts[0], parts[1], parts[2]


def parse_map_stats_text(
    text: str,
    player: str = DEFAULT_PLAYER,
    team_id: str = PARSERTIME_TEAM_ID,
) -> dict:
    """Return a dict shaped like {"player": ..., "maps": [...]} from export text."""
    lines = [
        (number, line.strip())
        for number, line in enumerate(text.splitlines(), start=1)
        if line.strip()
    ]
    maps: list[dict] = []
    current: dict | None = None
    index = 0

    def finish(map_stat: dict | None) -> None:
        if map_stat is None:
            return
        missing = [key for key in METRIC_KEYS if key not in map_stat["metrics"]]
        if missing:
            raise ValueError(
                f"Map {map_stat['map_id']} is missing: {', '.join(missing)}."
            )
        maps.append(map_stat)

    while index < len(lines):
        line_number, line = lines[index]

        header = MAP_HEADER.fullmatch(line)
        if header:
            finish(current)
            scrim_id, map_id = header.groups()
            if index + 1 >= len(lines):
                raise ValueError(f"Line {line_number}: map header has no summary line.")
            summary_number, summary = lines[index + 1]
            role, team, time_played = parse_summary_line(summary, summary_number)
            current = {
                "scrim_id": scrim_id,
                "map_id": map_id,
                "source_url": SOURCE_URL_TEMPLATE.format(
                    team_id=team_id, scrim_id=scrim_id, map_id=map_id, player=player
                ),
                "role": role,
                "team": team,
                "time_played": time_played,
                "metrics": {},
            }
            index += 2
            continue

        if line.lower() == LINK_LINE:
            index += 1
            continue

        if current is None:
            raise ValueError(
                f"Line {line_number}: expected a 'Scrim … · Map …' header, got {line!r}."
            )

        label = METRIC_LABELS.get(line.lower())
        if label is None:
            raise ValueError(f"Line {line_number}: unknown stat label {line!r}.")
        if index + 1 >= len(lines):
            raise ValueError(f"Line {line_number}: {line!r} has no value.")
        key, kind = label
        value_number, raw_value = lines[index + 1]
        current["metrics"][key] = parse_value(raw_value, kind, value_number)
        index += 2

    finish(current)
    if not maps:
        raise ValueError("No maps found in the stats file.")
    return {"player": player, "maps": maps}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert a ParserTime per-map stats export into JSON."
    )
    parser.add_argument("source", type=Path, help="Path to the exported .txt file")
    parser.add_argument("--player", default=DEFAULT_PLAYER)
    args = parser.parse_args()
    data = parse_map_stats_text(args.source.read_text(encoding="utf-8"), player=args.player)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
