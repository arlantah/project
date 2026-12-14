from pathlib import Path

import pytest

from parse_match_log import date_from_file_name, looks_like_match_log, parse_match_log_text

SAMPLE_LOG = Path(__file__).parent / "fixtures" / "match_log_sample.txt"


def test_match_log_gives_one_map_of_arlanta_stats():
    text = SAMPLE_LOG.read_text(encoding="utf-8")
    data = parse_match_log_text(text, file_name="Log-2026-09-10-20-05-16.txt")

    assert data["player"] == "Arlanta"
    assert len(data["maps"]) == 1
    map_stat = data["maps"][0]
    assert map_stat["map_id"] == "Busan"
    assert map_stat["scrim_id"] == "2026-09-10 20:05"
    assert map_stat["title"] == "Busan · Control · 2026-09-10 20:05"
    assert map_stat["source_url"] is None
    assert map_stat["role"] == "Kiriko"
    assert map_stat["team"] == "Team 1"
    assert map_stat["time_played"] == "3m 24s"
    assert map_stat["metrics"] == {
        "eliminations": 8,
        "final_blows": 2,
        "assists": 10,
        "deaths": 1,
        "kd": 2.0,
        "ka_d": 12.0,
        "first_death_pct": "0.0%",
        "team_first_death_pct": "0.0%",
        "damage_dealt": 2129.6,
        "damage_received": 1018.4,
        "healing_received": 587.35,
        "healing_dealt": 2837.79,
        "dd_hr": 3.63,
        "ults_charged": 1,
        "ults_used": 2,
    }


def test_last_round_stats_are_used_and_heroes_are_added():
    zeros = ",".join(["0"] * 32)
    text = "\n".join([
        "[00:00:00] ,match_start,0,Ilios,Control,Team 1,Team 2",
        f"[00:05:00] ,player_stat,200,1,Team 1,Arlanta,Kiriko,3,1,1,{','.join(['0'] * 29)},100",
        f"[00:10:00] ,player_stat,400,2,Team 1,Arlanta,Kiriko,5,2,2,{','.join(['0'] * 29)},300",
        f"[00:10:00] ,player_stat,400,2,Team 1,Arlanta,Ana,4,1,0,{','.join(['0'] * 29)},100",
        f"[00:10:00] ,player_stat,400,2,Team 1,Arlanta,Mercy,{zeros},0",
    ])
    map_stat = parse_match_log_text(text, file_name="my-log.txt")["maps"][0]

    assert map_stat["metrics"]["eliminations"] == 9
    assert map_stat["metrics"]["deaths"] == 2
    assert map_stat["role"] == "Kiriko / Ana"
    assert map_stat["time_played"] == "6m 40s"
    assert map_stat["scrim_id"] == "Match log"


def test_log_without_the_player_is_rejected():
    text = "[00:00:00] ,match_start,0,Busan,Control,Team 1,Team 2\n"
    with pytest.raises(ValueError, match="No player_stat lines for Arlanta"):
        parse_match_log_text(text)


def test_match_logs_are_told_apart_from_parsertime_exports():
    assert looks_like_match_log("\n[00:00:00] ,match_start,0,Busan,Control,Team 1,Team 2\n")
    assert not looks_like_match_log("Scrim 4866 · Map 17531\nSupport · Team 2 · 15m 10s\n")


def test_date_comes_from_the_log_file_name():
    assert date_from_file_name("Log-2026-09-10-20-05-16.txt") == "2026-09-10 20:05"
    assert date_from_file_name("stats.txt") is None
    assert date_from_file_name(None) is None


def test_cleaned_csv_gives_the_same_stats_as_the_raw_log(tmp_path):
    from clean_map_log import clean_map_log

    raw = tmp_path / "raw.txt"
    raw.write_text(
        "[00:00:00] ,match_start,0,Ilios,Control,Team 1,Team 2\n"
        f"[00:05:00] ,player_stat,200,1,Team 1,Arlanta,Kiriko,3,1,1,{','.join(['0'] * 29)},100\n",
        encoding="utf-8",
    )
    cleaned = tmp_path / "cleaned.txt"
    clean_map_log(raw, cleaned)
    cleaned_text = cleaned.read_text(encoding="utf-8")

    assert looks_like_match_log(cleaned_text)
    assert parse_match_log_text(cleaned_text) == parse_match_log_text(raw.read_text(encoding="utf-8"))
