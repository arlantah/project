import csv
import json

import pytest

from clean_map_log import clean_map_log


def test_clean_map_log_normalizes_rows_and_recovers_coordinates(tmp_path):
    source = tmp_path / "raw.txt"
    output = tmp_path / "cleaned.csv"
    source.write_text(
        "[00:00:00] ,match_start,0,Busan,Control,Team 1,Team 2\n"
        "[00:00:01] ,damage,1.25,Team 1,Arlanta,Kiriko,Team 2,Enemy,Ana,Primary Fire,12,0,0,(-1.25, 2.50, 3.75),(4.00, 5.00, 6.00)\n",
        encoding="utf-8",
    )

    count = clean_map_log(source, output)

    with output.open(newline="", encoding="utf-8") as cleaned:
        rows = list(csv.DictReader(cleaned))
    assert count == 2
    assert rows[0]["timestamp"] == "00:00:00"
    assert json.loads(rows[0]["fields_json"]) == ["Busan", "Control", "Team 1", "Team 2"]
    assert rows[1]["elapsed_seconds"] == "1.25"
    assert (rows[1]["team"], rows[1]["player"], rows[1]["hero"]) == (
        "Team 1",
        "Arlanta",
        "Kiriko",
    )
    assert json.loads(rows[1]["positions_json"]) == [
        [-1.25, 2.5, 3.75],
        [4.0, 5.0, 6.0],
    ]
    assert json.loads(rows[1]["fields_json"])[-3:] == ["12", "0", "0"]


def test_clean_map_log_rejects_incomplete_coordinate_tuple(tmp_path):
    source = tmp_path / "raw.txt"
    output = tmp_path / "cleaned.csv"
    source.write_text(
        "[00:00:00] ,damage,1,Team 1,Arlanta,Kiriko,(-1.0, 2.0\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Incomplete coordinate tuple"):
        clean_map_log(source, output)


def test_clean_map_log_output_loads_with_pandas(tmp_path):
    import pandas as pd

    source = tmp_path / "raw.txt"
    output = tmp_path / "cleaned.csv"
    source.write_text(
        "[00:00:00] ,match_start,0,Busan,Control,Team 1,Team 2\n"
        "\n"
        "[00:00:02] ,ultimate_charged,2,Team 1,Arlanta,Kiriko,1\n",
        encoding="utf-8",
    )

    count = clean_map_log(source, output)
    events = pd.read_csv(output, dtype=str, keep_default_na=False)

    assert count == 2  # the blank line is skipped
    assert list(events["event_type"]) == ["match_start", "ultimate_charged"]
    assert list(events["player"]) == ["", "Arlanta"]
