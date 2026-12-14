import json
from pathlib import Path

from fastapi.testclient import TestClient

import stats_api


client = TestClient(stats_api.app)


def test_stats_api_returns_local_data(tmp_path, monkeypatch):
    data = {
        "source_url": "https://liquipedia.net/overwatch/Arlanta",
        "attribution": "Source: Liquipedia.",
        "player": {
            "handle": "Arlanta",
            "image": "/static/portrait.jpg",
            "details": {"role": "Support"},
        },
        "statistics": {"wins": 12},
        "team_history": [{"team": "Example"}],
        "achievements": [],
        "tournament_results": [],
        "recent_matches": [],
    }
    stats_file = tmp_path / "player_stats.json"
    stats_file.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(stats_api, "STATS_FILE", stats_file)

    response = client.get("/api/stats")

    assert response.status_code == 200
    assert response.json() == data


def test_stats_dashboard_is_served():
    response = client.get("/")

    assert response.status_code == 200
    assert "Overwatch player stats" in response.text
    assert 'id="portrait"' in response.text
    assert 'data-panel="map-stats-panel"' in response.text
    assert 'data-panel="charts-panel"' in response.text
    assert 'data-panel="data-cleaning-panel"' not in response.text
    assert 'id="healing-chart"' in response.text
    assert 'id="eliminations-chart"' in response.text
    assert 'id="damage-chart"' in response.text
    assert 'src="/static/charts.js"' in response.text
    assert 'href="/static/charts.css"' in response.text
    assert "function renderBarChart" not in response.text
    assert 'id="stats-upload-form"' in response.text
    assert 'id="map-log-event-chart"' not in response.text
    assert 'fetch("/api/map-log")' not in response.text
    assert 'id="tournament-results"' in response.text
    assert "/api/stats" in response.text


def test_chart_files_are_served():
    script = client.get("/static/charts.js")
    assert script.status_code == 200
    assert "function renderCharts" in script.text
    assert 'HIDDEN_SCRIMS = ["4864"]' in script.text

    styles = client.get("/static/charts.css")
    assert styles.status_code == 200
    assert ".chart-row.best" in styles.text


def test_tournament_results_are_in_api():
    response = client.get("/api/stats")

    assert response.status_code == 200
    results = response.json()["tournament_results"]
    assert len(results) == 10
    assert results[0]["tournament"] == "Overwatch Collegiate: Fall 2026 Open"
    assert results[6]["placement"] == "1st"


SAMPLE_EXPORT = Path(__file__).parent / "fixtures" / "map_stats_sample.txt"


def upload_sample_export():
    with open(SAMPLE_EXPORT, "rb") as export:
        return client.post(
            "/api/map-stats/upload",
            files={"file": ("OW Arlanta Stats.txt", export.read(), "text/plain")},
        )


def test_uploaded_map_stats_return_map_metrics():
    response = upload_sample_export()

    assert response.status_code == 200
    assert response.json()["player"] == "Arlanta"
    maps = response.json()["maps"]
    assert [map_stats["map_id"] for map_stats in maps] == [
        "17531",
        "17532",
        "17533",
        "17534",
        "17519",
        "17520",
        "17521",
        "17522",
        "17523",
        "17524",
        "17405",
        "17406",
        "17407",
        "17408",
        "17409",
        "17410",
    ]
    assert maps[0]["metrics"]["ka_d"] == 2.71
    assert maps[1]["metrics"]["ults_used"] == 6
    totals = response.json()["totals"]
    assert totals["maps_played"] == 16
    assert totals["total_time_played"] == "3h 24m 42s"
    assert totals["final_blows"] == 80
    assert totals["kd"] == 0.71
    assert totals["ka_d"] == 1.37
    assert totals["first_death_pct_avg"] == 8.3
    assert totals["team_first_death_pct_avg"] == 11.6
    assert totals["per_10_minutes"] == {
        "eliminations": 12.51,
        "assists": 5.43,
        "deaths": 5.52,
        "damage_dealt": 4697.35,
        "healing_dealt": 9551.76,
    }


def test_upload_groups_totals_by_scrim():
    response = upload_sample_export()

    scrims = response.json()["scrim_totals"]
    assert [scrim["scrim"] for scrim in scrims] == ["4866", "4864", "4842"]
    assert scrims[0] == {
        "scrim": "4866",
        "maps": 4,
        "time_played": "56m 9s",
        "eliminations": 83,
        "deaths": 29,
        "damage_dealt": 30564.47,
        "healing_dealt": 42285.92,
    }
    # Every map is counted once across the scrims.
    total_maps = 0
    for scrim in scrims:
        total_maps = total_maps + scrim["maps"]
    assert total_maps == response.json()["totals"]["maps_played"]


def test_stats_api_reports_missing_local_data(tmp_path, monkeypatch):
    monkeypatch.setattr(stats_api, "STATS_FILE", tmp_path / "missing.json")

    response = client.get("/api/stats")

    assert response.status_code == 503
    assert "Could not load valid player stats" in response.json()["detail"]


def test_map_log_api_summarizes_cleaned_data(tmp_path, monkeypatch):
    cleaned_file = tmp_path / "cleaned_map_log.csv"
    cleaned_file.write_text(
        "timestamp,event_type,elapsed_seconds,team,player,hero,fields_json,positions_json\n"
        '00:00:00,match_start,0,,,,"[""Busan"",""Control"",""Team 1"",""Team 2""]",[]\n'
        '00:00:01,damage,1,Team 1,Arlanta,Kiriko,"[""Team 1"",""Arlanta"",""Kiriko"",""Team 2"",""Enemy"",""Ana"",""Primary Fire"",""12"",""0"",""0""]","[[-1,2,3],[4,5,6]]"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(stats_api, "MAP_LOG_FILE", cleaned_file)

    response = client.get("/api/map-log")

    assert response.status_code == 200
    assert response.json() == {
        "source_filename": "Log-2026-09-10-20-05-16.txt",
        "map_name": "Busan",
        "game_mode": "Control",
        "total_events": 2,
        "event_counts": {"match_start": 1, "damage": 1},
        "arlanta_events": 1,
        "arlanta_event_counts": {"damage": 1},
    }


def test_cleaned_map_log_download_returns_csv(tmp_path, monkeypatch):
    cleaned_file = tmp_path / "cleaned_map_log.csv"
    cleaned_file.write_text("timestamp,event_type\n00:00:00,match_start\n", encoding="utf-8")
    monkeypatch.setattr(stats_api, "MAP_LOG_FILE", cleaned_file)

    response = client.get("/api/map-log/cleaned.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].endswith('filename="cleaned_map_log.csv"')


def test_uploaded_stats_are_not_kept_between_page_loads():
    cache_dir = stats_api.ROOT / "cache"
    before = {path.name: path.stat().st_mtime_ns for path in cache_dir.iterdir()}

    assert upload_sample_export().status_code == 200

    # The upload wrote nothing, and no endpoint serves previously uploaded stats.
    after = {path.name: path.stat().st_mtime_ns for path in cache_dir.iterdir()}
    assert after == before
    assert client.get("/api/map-stats").status_code in (404, 405)


def test_upload_rejects_unreadable_file():
    response = client.post(
        "/api/map-stats/upload",
        files={"file": ("notes.txt", b"Scrim 1 \xc2\xb7 Map 2\nSupport \xc2\xb7 Team 1 \xc2\xb7 1m 0s\nWins\n3\n", "text/plain")},
    )

    assert response.status_code == 400
    assert "Line 3: unknown stat label 'Wins'" in response.json()["detail"]


def test_upload_rejects_oversized_file():
    response = client.post(
        "/api/map-stats/upload",
        files={"file": ("big.txt", b"x" * (stats_api.MAX_UPLOAD_BYTES + 1), "text/plain")},
    )

    assert response.status_code == 413


SAMPLE_MATCH_LOG = Path(__file__).parent / "fixtures" / "match_log_sample.txt"


def test_upload_accepts_a_match_log():
    response = client.post(
        "/api/map-stats/upload",
        files={"file": ("Log-2026-09-10-20-05-16.txt", SAMPLE_MATCH_LOG.read_bytes(), "text/plain")},
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["maps"]) == 1
    assert data["maps"][0]["title"] == "Busan · Control · 2026-09-10 20:05"
    assert data["maps"][0]["metrics"]["healing_dealt"] == 2837.79
    assert data["totals"]["maps_played"] == 1
    assert data["totals"]["total_time_played"] == "3m 24s"
    assert data["totals"]["eliminations"] == 8
    assert data["scrim_totals"] == [
        {
            "scrim": "2026-09-10 20:05",
            "maps": 1,
            "time_played": "3m 24s",
            "eliminations": 8,
            "deaths": data["totals"]["deaths"],
            "damage_dealt": data["totals"]["damage_dealt"],
            "healing_dealt": 2837.79,
        }
    ]
