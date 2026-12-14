"""Read Arlanta's stats from an Overwatch match log (Log-....txt).

A match log has one event per line, for example:

    [00:00:00] ,match_start,0,Busan,Control,Team 1,Team 2
    [00:05:02] ,player_stat,204.34,1,Team 1,Arlanta,Kiriko,8,2,1,2849.60,...

It can also read a match log that was already cleaned by clean_map_log.py
(the CSV with the columns timestamp,event_type,...,fields_json,positions_json),
even if it was saved as a .txt file.

At the end of every round the log writes a "player_stat" line for each player
and hero they played. Those numbers add up everything so far in the match, so
we use the player_stat lines from the LAST round in the file.

The result has the same shape as one map from parse_map_stats.py, so the
website can show a match log and a ParserTime export the same way.

Run it from the terminal to check a file:

    python code/parse_match_log.py path/to/Log-2026-09-10-20-05-16.txt
"""

import csv
import json
import sys

from clean_map_log import CLEANED_COLUMNS, is_timestamp
from parse_map_stats import DEFAULT_PLAYER

# The numbers on a player_stat line, in order, after: time, round, team, player, hero.
PLAYER_STAT_COLUMNS = [
    "eliminations",
    "final_blows",
    "deaths",
    "all_damage_dealt",
    "barrier_damage_dealt",
    "hero_damage_dealt",
    "healing_dealt",
    "healing_received",
    "self_healing",
    "damage_taken",
    "damage_blocked",
    "defensive_assists",
    "offensive_assists",
    "ultimates_earned",
    "ultimates_used",
    "multikill_best",
    "multikills",
    "solo_kills",
    "objective_kills",
    "environmental_kills",
    "environmental_deaths",
    "critical_hits",
    "critical_hit_accuracy",
    "scoped_accuracy",
    "scoped_critical_hit_accuracy",
    "scoped_critical_hit_kills",
    "shots_fired",
    "shots_hit",
    "shots_missed",
    "scoped_shots",
    "scoped_shots_hit",
    "weapon_accuracy",
    "hero_time_played",
]


def is_cleaned_header(line):
    """Return True if the line is the header of a cleaned map log CSV."""
    columns = []
    for column in line.strip().split(","):
        columns.append(column.strip())
    return columns == CLEANED_COLUMNS


def looks_like_match_log(text):
    """Return True if the first non-blank line starts with a timestamp like [00:00:00],
    or is the header of a cleaned map log CSV."""
    for line in text.splitlines():
        line = line.strip()
        if line == "":
            continue
        if is_cleaned_header(line):
            return True
        first_field = line.split(",")[0].strip()
        return is_timestamp(first_field)
    return False


def read_log_rows(text):
    """Return [line_number, row] for every line, with each row laid out like a raw log line:
    [timestamp, event_type, elapsed_seconds, field, field, ...].

    A cleaned CSV keeps the event's fields in its fields_json column, so those
    are put back after the first three columns.
    """
    rows = []
    is_cleaned = None  # we find out from the first non-blank line
    fields_column = CLEANED_COLUMNS.index("fields_json")

    line_number = 0
    for row in csv.reader(text.splitlines()):
        line_number = line_number + 1
        if len(row) == 0 or ",".join(row).strip() == "":
            continue

        if is_cleaned is None:
            is_cleaned = is_cleaned_header(",".join(row))
            if is_cleaned:
                continue  # skip the header line

        if not is_cleaned:
            rows.append([line_number, row])
            continue

        if len(row) != len(CLEANED_COLUMNS):
            raise ValueError(
                f"Line {line_number}: expected {len(CLEANED_COLUMNS)} columns, got {len(row)}."
            )
        try:
            fields = json.loads(row[fields_column])
        except json.JSONDecodeError:
            raise ValueError(f"Line {line_number}: fields_json is not valid JSON.")
        if not isinstance(fields, list):
            raise ValueError(f"Line {line_number}: fields_json should be a list.")

        raw_row = [row[0], row[1], row[2]]
        for field in fields:
            raw_row.append(str(field))
        rows.append([line_number, raw_row])

    return rows


def date_from_file_name(file_name):
    """Turn 'Log-2026-09-10-20-05-16.txt' into '2026-09-10 20:05'.

    Returns None if the name is not in that form.
    """
    if not file_name:
        return None
    name = file_name.split("/")[-1].split("\\")[-1]  # drop any folder names
    if name.lower().endswith(".txt"):
        name = name[:-4]
    parts = name.split("-")  # ["Log", "2026", "09", "10", "20", "05", "16"]
    if len(parts) != 7 or parts[0].lower() != "log":
        return None
    for part in parts[1:]:
        if not part.isdigit():
            return None
    return f"{parts[1]}-{parts[2]}-{parts[3]} {parts[4]}:{parts[5]}"


def to_number(text, line_number):
    """Turn text like '2849.60' into a number."""
    try:
        return float(text.strip())
    except ValueError:
        raise ValueError(f"Line {line_number}: expected a number, got '{text}'.")


def format_time_played(seconds):
    """Turn 204.34 seconds into '3m 24s'."""
    whole_seconds = int(round(seconds))
    return f"{whole_seconds // 60}m {whole_seconds % 60}s"


def divide_or_zero(top, bottom):
    """Divide and round to 2 decimals, or 0 when dividing by zero (shown as N/A)."""
    if bottom == 0:
        return 0.0
    return round(top / bottom, 2)


def parse_match_log_text(text, player=DEFAULT_PLAYER, file_name=None):
    """Read a whole match log and return {"player": ..., "maps": [one map]}."""
    map_name = "Unknown map"
    mode = ""
    # round number -> list of [hero, stats] for the player in that round
    stats_by_round = {}

    for line_number, row in read_log_rows(text):
        if len(row) < 2:
            continue
        event_type = row[1].strip()

        if event_type == "match_start" and len(row) >= 5:
            map_name = row[3].strip()
            mode = row[4].strip()

        if event_type != "player_stat":
            continue
        if len(row) < 7 + len(PLAYER_STAT_COLUMNS):
            raise ValueError(f"Line {line_number}: player_stat line has too few values.")

        round_number = row[3].strip()
        team = row[4].strip()
        name = row[5].strip()
        hero = row[6].strip()
        if name != player:
            continue

        stats = {"team": team}
        index = 7
        for column in PLAYER_STAT_COLUMNS:
            stats[column] = to_number(row[index], line_number)
            index = index + 1

        if round_number not in stats_by_round:
            stats_by_round[round_number] = []
        stats_by_round[round_number].append([hero, stats])

    if len(stats_by_round) == 0:
        raise ValueError(f"No player_stat lines for {player} were found in the match log.")

    # The last round in the file has the match totals so far.
    last_round = None
    for round_number in stats_by_round:
        if last_round is None or int(round_number) > int(last_round):
            last_round = round_number

    # Add up every hero the player was on (heroes they never played have 0 time).
    totals = {}
    for column in PLAYER_STAT_COLUMNS:
        totals[column] = 0.0
    heroes = []
    team = ""
    for hero_and_stats in stats_by_round[last_round]:
        hero = hero_and_stats[0]
        stats = hero_and_stats[1]
        team = stats["team"]
        if stats["hero_time_played"] > 0:
            heroes.append(hero)
        for column in PLAYER_STAT_COLUMNS:
            totals[column] = totals[column] + stats[column]

    final_blows = int(totals["final_blows"])
    deaths = int(totals["deaths"])
    assists = int(totals["defensive_assists"] + totals["offensive_assists"])
    damage_dealt = round(totals["hero_damage_dealt"], 2)
    healing_received = round(totals["healing_received"], 2)

    hero_text = "No hero"
    if len(heroes) > 0:
        hero_text = " / ".join(heroes)

    played_at = date_from_file_name(file_name)
    if played_at is None:
        played_at = "Match log"
    title = map_name
    if mode != "":
        title = f"{map_name} · {mode}"

    map_stat = {
        "scrim_id": played_at,
        "map_id": map_name,
        "title": f"{title} · {played_at}",
        "source_url": None,
        "role": hero_text,
        "team": team,
        "time_played": format_time_played(totals["hero_time_played"]),
        # Same stats, in the same order, as a ParserTime export.
        # The log has no first-death data, so those are "0.0%" (shown as N/A).
        "metrics": {
            "eliminations": int(totals["eliminations"]),
            "final_blows": final_blows,
            "assists": assists,
            "deaths": deaths,
            "kd": divide_or_zero(final_blows, deaths),
            "ka_d": divide_or_zero(final_blows + assists, deaths),
            "first_death_pct": "0.0%",
            "team_first_death_pct": "0.0%",
            "damage_dealt": damage_dealt,
            "damage_received": round(totals["damage_taken"], 2),
            "healing_received": healing_received,
            "healing_dealt": round(totals["healing_dealt"], 2),
            "dd_hr": divide_or_zero(damage_dealt, healing_received),
            "ults_charged": int(totals["ultimates_earned"]),
            "ults_used": int(totals["ultimates_used"]),
        },
    }
    return {"player": player, "maps": [map_stat]}


if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print("Usage: python code/parse_match_log.py LOG_FILE [PLAYER]")
        sys.exit(1)

    player = DEFAULT_PLAYER
    if len(sys.argv) == 3:
        player = sys.argv[2]

    with open(sys.argv[1], encoding="utf-8-sig") as file:
        data = parse_match_log_text(file.read(), player, sys.argv[1])
    print(json.dumps(data, indent=2, ensure_ascii=False))
