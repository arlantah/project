import pytest

from parse_map_stats import parse_map_stats_text

ONE_MAP = """Scrim 4864 · Map 17524
Support · Team 2 · 14m 15s

Eliminations
17
Final blows
6
Assists
N/A
Deaths
7
K/D
0.86
KA/D
0.86
1st death %
N/A
Team 1st death %
5.9%
Damage dealt
8,313.06
Damage received
6,013.98
Healing received
2,946.26
Healing dealt
N/A
DD/HR
2.82
Ults charged
5
Ults used
5
Open ParserTime record
"""


def test_parses_one_map_block():
    data = parse_map_stats_text(ONE_MAP)

    assert data["player"] == "Arlanta"
    [map_stat] = data["maps"]
    assert map_stat["scrim_id"] == "4864"
    assert map_stat["map_id"] == "17524"
    assert map_stat["source_url"] == (
        "https://parsertime.app/886/scrim/4864/map/17524/player/Arlanta"
    )
    assert (map_stat["role"], map_stat["team"], map_stat["time_played"]) == (
        "Support",
        "Team 2",
        "14m 15s",
    )
    metrics = map_stat["metrics"]
    assert metrics["damage_dealt"] == 8313.06
    assert metrics["assists"] == 0
    assert metrics["healing_dealt"] == 0
    assert metrics["first_death_pct"] == "0.0%"
    assert metrics["team_first_death_pct"] == "5.9%"


def test_parses_sample_export_file():
    with open("tests/fixtures/map_stats_sample.txt", encoding="utf-8") as source:
        data = parse_map_stats_text(source.read())

    assert len(data["maps"]) == 16


def test_reports_unknown_label_with_line_number():
    text = ONE_MAP.replace("Ults used", "Ultimates used")

    with pytest.raises(ValueError, match=r"Line 32: unknown stat label 'Ultimates used'"):
        parse_map_stats_text(text)


def test_reports_missing_metric():
    text = ONE_MAP.replace("Deaths\n7\n", "")

    with pytest.raises(ValueError, match="Map 17524 is missing: deaths"):
        parse_map_stats_text(text)
