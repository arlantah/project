"""Read a ParserTime per-map stats export (a plain text file).

The export has one block per map, like this:

    Scrim 4866 · Map 17531
    Support · Team 2 · 15m 10s

    Eliminations
    16
    ...
    Ults used
    7
    Open ParserTime record

After the two header lines, each stat is a label line followed by a value line.
"N/A" is stored as 0 (or "0.0%" for percentages), and commas are removed from
numbers, so "8,924.27" becomes 8924.27.

Run it from the terminal to check a file:

    python code/parse_map_stats.py path/to/file.txt
"""

import json
import sys

DEFAULT_PLAYER = "Arlanta"
PARSERTIME_TEAM_ID = "886"

# Each label in the export -> [the key we save it under, what kind of value it is]
METRIC_LABELS = {
    "eliminations": ["eliminations", "whole number"],
    "final blows": ["final_blows", "whole number"],
    "assists": ["assists", "whole number"],
    "deaths": ["deaths", "whole number"],
    "k/d": ["kd", "number"],
    "ka/d": ["ka_d", "number"],
    "1st death %": ["first_death_pct", "percent"],
    "team 1st death %": ["team_first_death_pct", "percent"],
    "damage dealt": ["damage_dealt", "number"],
    "damage received": ["damage_received", "number"],
    "healing received": ["healing_received", "number"],
    "healing dealt": ["healing_dealt", "number"],
    "dd/hr": ["dd_hr", "number"],
    "ults charged": ["ults_charged", "whole number"],
    "ults used": ["ults_used", "whole number"],
}


def is_digits(text):
    """Return True if text is one or more of the digits 0-9."""
    if text == "":
        return False
    for character in text:
        if character not in "0123456789":
            return False
    return True


def is_percentage(text):
    """Return True for percentages like '16.7%' or '17%'."""
    if not text.endswith("%"):
        return False
    number = text[:-1]
    parts = number.split(".")
    if len(parts) > 2:
        return False
    for part in parts:
        if not is_digits(part):
            return False
    return True


def parse_value(text, kind, line_number):
    """Turn the text of one stat value into a number (or a percentage string)."""
    value = text.strip()
    is_missing = value.lower() == "n/a"

    if kind == "percent":
        if is_missing:
            return "0.0%"
        if not is_percentage(value):
            raise ValueError(f"Line {line_number}: expected a percentage, got '{text}'.")
        return value

    if is_missing:
        if kind == "whole number":
            return 0
        return 0.0

    number = value.replace(",", "")  # "8,924.27" -> "8924.27"
    try:
        if kind == "whole number":
            return int(number)
        return float(number)
    except ValueError:
        raise ValueError(f"Line {line_number}: expected a {kind}, got '{text}'.")


def read_map_header(line):
    """If the line is a map header like 'Scrim 4866 · Map 17531',
    return [scrim_id, map_id]. Otherwise return None."""
    parts = line.split("·")
    if len(parts) != 2:
        return None

    scrim_words = parts[0].split()  # ["Scrim", "4866"]
    map_words = parts[1].split()  # ["Map", "17531"]
    if len(scrim_words) != 2 or len(map_words) != 2:
        return None
    if scrim_words[0].lower() != "scrim" or map_words[0].lower() != "map":
        return None
    if not is_digits(scrim_words[1]) or not is_digits(map_words[1]):
        return None
    return [scrim_words[1], map_words[1]]


def read_summary_line(line, line_number):
    """Split 'Support · Team 2 · 15m 10s' into [role, team, time played]."""
    parts = line.split("·")
    if len(parts) != 3:
        raise ValueError(
            f"Line {line_number}: expected 'Role · Team · time played', got '{line}'."
        )

    role = parts[0].strip()
    team = parts[1].strip()
    time_played = parts[2].strip()
    if role == "" or team == "" or time_played == "":
        raise ValueError(
            f"Line {line_number}: expected 'Role · Team · time played', got '{line}'."
        )
    return [role, team, time_played]


def finish_map(map_stat):
    """Check that a map has every stat, and put its stats in the standard order."""
    missing = []
    ordered_metrics = {}
    for label in METRIC_LABELS:
        key = METRIC_LABELS[label][0]
        if key in map_stat["metrics"]:
            ordered_metrics[key] = map_stat["metrics"][key]
        else:
            missing.append(key)

    if len(missing) > 0:
        raise ValueError(f"Map {map_stat['map_id']} is missing: {', '.join(missing)}.")
    map_stat["metrics"] = ordered_metrics
    return map_stat


def parse_map_stats_text(text, player=DEFAULT_PLAYER, team_id=PARSERTIME_TEAM_ID):
    """Read the whole export and return {"player": ..., "maps": [...]}."""
    # Keep the non-blank lines, remembering each one's line number for error messages.
    lines = []
    line_number = 0
    for line in text.splitlines():
        line_number = line_number + 1
        if line.strip() != "":
            lines.append([line_number, line.strip()])

    maps = []
    current_map = None  # the map we are reading right now
    index = 0

    while index < len(lines):
        line_number = lines[index][0]
        line = lines[index][1]

        # A new map starts: "Scrim 4866 · Map 17531"
        header = read_map_header(line)
        if header is not None:
            if current_map is not None:
                maps.append(finish_map(current_map))

            if index + 1 >= len(lines):
                raise ValueError(f"Line {line_number}: map header has no summary line.")
            summary = read_summary_line(lines[index + 1][1], lines[index + 1][0])

            scrim_id = header[0]
            map_id = header[1]
            current_map = {
                "scrim_id": scrim_id,
                "map_id": map_id,
                "source_url": f"https://parsertime.app/{team_id}/scrim/{scrim_id}/map/{map_id}/player/{player}",
                "role": summary[0],
                "team": summary[1],
                "time_played": summary[2],
                "metrics": {},
            }
            index = index + 2
            continue

        # The link text at the end of each map: skip it.
        if line.lower() == "open parsertime record":
            index = index + 1
            continue

        if current_map is None:
            raise ValueError(
                f"Line {line_number}: expected a 'Scrim … · Map …' header, got '{line}'."
            )

        # A stat: the label is on this line and its value is on the next line.
        label = line.lower()
        if label not in METRIC_LABELS:
            raise ValueError(f"Line {line_number}: unknown stat label '{line}'.")
        if index + 1 >= len(lines):
            raise ValueError(f"Line {line_number}: '{line}' has no value.")

        key = METRIC_LABELS[label][0]
        kind = METRIC_LABELS[label][1]
        value_line_number = lines[index + 1][0]
        value_text = lines[index + 1][1]
        current_map["metrics"][key] = parse_value(value_text, kind, value_line_number)
        index = index + 2

    if current_map is not None:
        maps.append(finish_map(current_map))
    if len(maps) == 0:
        raise ValueError("No maps found in the stats file.")
    return {"player": player, "maps": maps}


if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print("Usage: python code/parse_map_stats.py STATS_FILE [PLAYER]")
        sys.exit(1)

    player = DEFAULT_PLAYER
    if len(sys.argv) == 3:
        player = sys.argv[2]

    with open(sys.argv[1], encoding="utf-8") as file:
        data = parse_map_stats_text(file.read(), player)
    print(json.dumps(data, indent=2))
