"""Clean an Overwatch map log into a tidy CSV file.

Each line of the raw log is one event, for example:

    [00:01:53] ,damage,15.17,Team 1,Arlanta,Kiriko,Team 2,GodBaby,D.Va,...,(-343.54, 13.04, 165.11)

This program turns every event into a row with the same eight columns, puts
the rows in a pandas DataFrame, and saves it as a CSV file.

The raw log is read with csv.reader, not pd.read_csv, because every event type
has a different number of fields and each (x, y, z) position is split across
three fields. pd.read_csv needs every line to have the same columns.

If the file was already cleaned (it starts with the cleaned CSV header), it
is checked and saved again as it is.

Run it from the terminal:

    python code/clean_map_log.py path/to/Log-2026-09-10-20-05-16.txt
    python code/clean_map_log.py path/to/log.txt path/to/output.csv
"""

import csv
import json
import sys
from pathlib import Path

import pandas as pd

# The columns of the cleaned CSV, in order.
CLEANED_COLUMNS = [
    "timestamp",
    "event_type",
    "elapsed_seconds",
    "team",
    "player",
    "hero",
    "fields_json",
    "positions_json",
]

# Where the cleaned CSV is saved if no output path is given.
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "cache" / "cleaned_map_log.csv"

# Events about one player. Their fields start with: team, player, hero.
PLAYER_EVENTS = [
    "ability_1_used",
    "ability_2_used",
    "damage",
    "defensive_assist",
    "healing",
    "hero_spawn",
    "kill",
    "offensive_assist",
    "ultimate_charged",
    "ultimate_end",
    "ultimate_start",
]


def is_digits(text):
    """Return True if text is one or more of the digits 0-9."""
    if text == "":
        return False
    for character in text:
        if character not in "0123456789":
            return False
    return True


def is_number(text):
    """Return True if text is a plain number such as 12, -1.5, .5 or 1e-05."""
    if text == "":
        return False
    # Only allow characters that can appear in a number.
    # (This rejects words that Python would accept, like "nan" or "inf".)
    for character in text:
        if character not in "0123456789+-.eE":
            return False
    try:
        float(text)
    except ValueError:
        return False
    return True


def is_timestamp(text):
    """Return True if text looks like [HH:MM:SS], for example [00:01:53]."""
    if len(text) != 10 or text[0] != "[" or text[-1] != "]":
        return False
    parts = text[1:-1].split(":")
    if len(parts) != 3:
        return False
    for part in parts:
        if len(part) != 2 or not is_digits(part):
            return False
    return True


def is_blank_row(row):
    """Return True if every field in the row is empty or only spaces."""
    for field in row:
        if field.strip() != "":
            return False
    return True


def read_coordinate(text):
    """Turn text like '(-1.25,2.5,3.75)' into a list of three numbers."""
    inside = text[1:-1]  # drop the ( and )
    parts = inside.split(",")
    if len(parts) != 3:
        raise ValueError(f"Invalid coordinate tuple in map log: '{text}'")

    numbers = []
    for part in parts:
        part = part.strip()
        if not is_number(part):
            raise ValueError(f"Invalid coordinate tuple in map log: '{text}'")
        numbers.append(float(part))
    return numbers


def split_positions(fields):
    """Separate coordinates from the other fields.

    The log writes a position as (x, y, z). Because the log is comma-separated,
    one position is split across three fields: "(x", "y", "z)". This joins
    them back together.

    Returns two lists: the other fields, and the positions.
    """
    other_fields = []
    positions = []
    index = 0

    while index < len(fields):
        field = fields[index].strip()

        # A normal field: keep it.
        if not field.startswith("("):
            other_fields.append(field)
            index = index + 1
            continue

        # The start of a position: collect pieces until one ends with ")".
        pieces = [field]
        while not pieces[-1].endswith(")"):
            index = index + 1
            if index >= len(fields):
                raise ValueError("Incomplete coordinate tuple in map log.")
            pieces.append(fields[index].strip())

        coordinate_text = ",".join(pieces)
        positions.append(read_coordinate(coordinate_text))
        index = index + 1

    return other_fields, positions


def find_player(event_type, fields):
    """Return the team, player and hero for an event about one player.

    Events that are not about one player get three empty strings.
    """
    # Work out which fields hold the team, player and hero.
    if event_type == "player_stat":
        team_index = 1
        player_index = 2
        hero_index = 3
    elif event_type == "hero_swap":
        team_index = 0
        player_index = 1
        hero_index = None  # hero_swap lists two heroes, so we leave hero empty
    elif event_type in PLAYER_EVENTS:
        team_index = 0
        player_index = 1
        hero_index = 2
    else:
        return "", "", ""

    # Too few fields to include a player.
    if len(fields) <= player_index:
        return "", "", ""

    team = fields[team_index]
    player = fields[player_index]
    hero = ""
    if hero_index is not None and len(fields) > hero_index:
        hero = fields[hero_index]

    # These are not real players.
    if team == "All Teams" or player == "" or player == "0":
        return "", "", ""
    return team, player, hero


def to_json(value):
    """Turn a list into compact JSON text for one CSV cell."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def clean_row(row, line_number):
    """Turn one raw log row into a dictionary with the cleaned columns."""
    if len(row) < 3:
        raise ValueError(f"Line {line_number} has fewer than three fields.")

    # Column 1: the timestamp, such as [00:01:53]
    timestamp_text = row[0].strip()
    if not is_timestamp(timestamp_text):
        raise ValueError(f"Line {line_number} has an invalid timestamp: '{row[0]}'")
    timestamp = timestamp_text[1:-1]  # drop the [ and ]

    # Column 2: the event type, such as damage
    event_type = row[1].strip()

    # Column 3: seconds since the round started
    try:
        elapsed_seconds = float(row[2].strip())
    except ValueError:
        raise ValueError(f"Line {line_number} has invalid elapsed seconds: '{row[2]}'")

    # Everything after that is event-specific.
    fields, positions = split_positions(row[3:])
    team, player, hero = find_player(event_type, fields)

    return {
        "timestamp": timestamp,
        "event_type": event_type,
        "elapsed_seconds": f"{elapsed_seconds:g}",  # 1.250 -> 1.25, 0010 -> 10
        "team": team,
        "player": player,
        "hero": hero,
        "fields_json": to_json(fields),
        "positions_json": to_json(positions),
    }


def is_already_cleaned(input_path):
    """Return True if the file's first non-blank line is the cleaned CSV header."""
    with open(input_path, newline="", encoding="utf-8-sig") as source:
        for row in csv.reader(source):
            if is_blank_row(row):
                continue
            columns = []
            for field in row:
                columns.append(field.strip())
            return columns == CLEANED_COLUMNS
    return False


def clean_map_log(input_path, output_path):
    """Read the raw log, write the cleaned CSV, and return how many events were written."""
    if is_already_cleaned(input_path):
        # Already in the cleaned columns: just load it so it is saved the same way.
        events = pd.read_csv(input_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        events.columns = CLEANED_COLUMNS
    else:
        cleaned_rows = []
        with open(input_path, newline="", encoding="utf-8") as source:
            reader = csv.reader(source)
            line_number = 0
            for row in reader:
                line_number = line_number + 1
                if is_blank_row(row):
                    continue
                cleaned_rows.append(clean_row(row, line_number))

        # Put the cleaned rows in a DataFrame (one row per event).
        events = pd.DataFrame(cleaned_rows, columns=CLEANED_COLUMNS)

    # Make sure the output folder exists, then save the DataFrame as a CSV.
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    events.to_csv(output_path, index=False, encoding="utf-8")

    return len(events)


if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print("Usage: python code/clean_map_log.py LOG_FILE [OUTPUT_CSV]")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = DEFAULT_OUTPUT
    if len(sys.argv) == 3:
        output_path = sys.argv[2]

    count = clean_map_log(input_path, output_path)
    print(f"Wrote {count} cleaned events to {output_path}")
