"""Normalize event records from an Overwatch map log into a tidy CSV."""

import argparse
import csv
import json
import re
from pathlib import Path

CLEANED_COLUMNS = (
    "timestamp",
    "event_type",
    "elapsed_seconds",
    "team",
    "player",
    "hero",
    "fields_json",
    "positions_json",
)

TIMESTAMP_PATTERN = re.compile(r"\[(\d{2}:\d{2}:\d{2})\]")
COORDINATE_PATTERN = re.compile(
    r"\(\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*,"
    r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*,"
    r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*\)"
)

PLAYER_FIELD_OFFSETS = {
    "ability_1_used": (0, 1, 2),
    "ability_2_used": (0, 1, 2),
    "damage": (0, 1, 2),
    "defensive_assist": (0, 1, 2),
    "healing": (0, 1, 2),
    "hero_spawn": (0, 1, 2),
    "kill": (0, 1, 2),
    "offensive_assist": (0, 1, 2),
    "ultimate_charged": (0, 1, 2),
    "ultimate_end": (0, 1, 2),
    "ultimate_start": (0, 1, 2),
}


def _extract_positions(fields: list[str]) -> tuple[list[str], list[list[float]]]:
    remaining_fields = []
    positions = []
    index = 0

    while index < len(fields):
        field = fields[index].strip()
        if not field.startswith("("):
            remaining_fields.append(field)
            index += 1
            continue

        fragments = [field]
        while not fragments[-1].endswith(")"):
            index += 1
            if index >= len(fields):
                raise ValueError("Incomplete coordinate tuple in map log.")
            fragments.append(fields[index].strip())

        coordinate_text = ",".join(fragments)
        match = COORDINATE_PATTERN.fullmatch(coordinate_text)
        if match is None:
            raise ValueError(f"Invalid coordinate tuple in map log: {coordinate_text!r}")
        positions.append([float(value) for value in match.groups()])
        index += 1

    return remaining_fields, positions


def _player_fields(event_type: str, fields: list[str]) -> tuple[str | None, str | None, str | None]:
    if event_type == "player_stat":
        offsets = (1, 2, 3)
    elif event_type == "hero_swap":
        offsets = (0, 1, None)
    else:
        offsets = PLAYER_FIELD_OFFSETS.get(event_type)
        if offsets is None:
            return None, None, None

    team_index, player_index, hero_index = offsets
    if len(fields) <= player_index:
        return None, None, None

    team = fields[team_index] if len(fields) > team_index else None
    player = fields[player_index]
    hero = fields[hero_index] if hero_index is not None and len(fields) > hero_index else None
    if team == "All Teams" or player in {"", "0"}:
        return None, None, None
    return team, player, hero


def clean_map_log(input_path: Path, output_path: Path) -> int:
    """Write a normalized CSV and return its event-row count."""
    cleaned_rows = []
    with input_path.open(newline="", encoding="utf-8") as source:
        for line_number, row in enumerate(csv.reader(source), start=1):
            if not row or all(not field.strip() for field in row):
                continue
            if len(row) < 3:
                raise ValueError(f"Line {line_number} has fewer than three fields.")

            timestamp_match = TIMESTAMP_PATTERN.fullmatch(row[0].strip())
            if timestamp_match is None:
                raise ValueError(f"Line {line_number} has an invalid timestamp: {row[0]!r}")
            event_type = row[1].strip()
            try:
                elapsed_seconds = float(row[2].strip())
            except ValueError as exc:
                raise ValueError(
                    f"Line {line_number} has invalid elapsed seconds: {row[2]!r}"
                ) from exc

            fields, positions = _extract_positions(row[3:])
            team, player, hero = _player_fields(event_type, fields)
            cleaned_rows.append(
                {
                    "timestamp": timestamp_match.group(1),
                    "event_type": event_type,
                    "elapsed_seconds": f"{elapsed_seconds:g}",
                    "team": team or "",
                    "player": player or "",
                    "hero": hero or "",
                    "fields_json": json.dumps(fields, separators=(",", ":"), ensure_ascii=False),
                    "positions_json": json.dumps(
                        positions, separators=(",", ":"), ensure_ascii=False
                    ),
                }
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=CLEANED_COLUMNS)
        writer.writeheader()
        writer.writerows(cleaned_rows)
    return len(cleaned_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Path to the original map log")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "cache" / "cleaned_map_log.csv",
        help="Path for the cleaned CSV",
    )
    arguments = parser.parse_args()
    count = clean_map_log(arguments.input, arguments.output)
    print(f"Wrote {count} cleaned events to {arguments.output}")


if __name__ == "__main__":
    main()
