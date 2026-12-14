# Arlanta Overwatch Stats: IST356 Project

A data pipeline and website for the Overwatch player **Arlanta**. It reads raw
game files, cleans them into tables, saves the cleaned output, and shows the
results on a FastAPI dashboard with totals, per-scrim summaries and charts.

```
raw match log (.txt) ──► clean_map_log.py ──► cache/cleaned_map_log.csv ──► /api/map-log
ParserTime export or match log ──► upload ──► parse + pandas totals ──► Total Stats and Charts tabs
cache/player_stats.json ──► /api/stats ──► Overview tab
```

## Quick start

These steps were tested in the course dev container (GitHub Codespaces). Run
every command from the repository root.

1. Install the packages (the course image already has most of them):

   ```bash
   pip install -r requirements.txt
   ```

2. Start the website:

   ```bash
   uvicorn stats_api:app --app-dir code --host 0.0.0.0 --port 8000
   ```

3. Open `http://127.0.0.1:8000/`. In Codespaces, use the forwarded port 8000 in
   the **Ports** view.

4. Open the **Total Stats** tab, choose
   `tests/fixtures/map_stats_sample.txt` (16 maps from 3 scrims), and click
   **Upload stats**. The combined totals, per-10-minute rates, totals by
   scrim, per-map details and the **Charts** tab fill in. You can also upload
   `tests/fixtures/match_log_sample.txt` (a raw match log).

5. Run the tests:

   ```bash
   pytest tests
   ```

## The pipeline

### 1. Acquire

| Source | Read by | What it is |
| --- | --- | --- |
| Raw match log (`Log-YYYY-MM-DD-HH-MM-SS.txt`) | `code/clean_map_log.py`, `code/parse_match_log.py` | A headerless, comma-separated event log written during a match. Each line is one event (damage, healing, kill, player_stat, …). |
| ParserTime per-map export (`.txt`) | `code/parse_map_stats.py` | Per-map stats copied from ParserTime as plain text: a `Scrim … · Map …` header, then label and value lines. |
| `cache/player_stats.json` | `code/stats_api.py` | Profile, team history, achievements and tournament results, entered from Liquipedia. The app does not scrape Liquipedia. |

### 2. Transform

- **Cleaning raw logs** (`clean_map_log.py`): checks and strips the `[HH:MM:SS]`
  timestamps, converts elapsed seconds to numbers, and skips blank lines. It
  also joins `(x, y, z)` positions back together (the commas inside them split
  each one across three fields) and finds the team, player and hero for each
  event type. Every event is reshaped into the same eight columns, and
  event-specific values are kept as JSON.
- **Parsing stats** (`parse_map_stats.py`, `parse_match_log.py`): turns text
  into numbers and percentages, treats `N/A` as zero, and reports the line
  number of anything it can't read. For match logs it takes Arlanta's
  `player_stat` rows from the last round, adds them up across heroes, and
  reads the match date from the filename.
- **Totals with pandas** (`stats_api.py`): puts the maps in a DataFrame and
  sums the stats. It recalculates K/D, KA/D and DD/HR from the combined
  counts, computes per-10-minute rates over the maps where a stat is nonzero,
  and uses `groupby("scrim_id").agg(...)` for totals by scrim.

### 3. Save

`clean_map_log.py` saves the cleaned events with pandas `to_csv` to
`cache/cleaned_map_log.csv`. The API reads that file back with `pd.read_csv`.
The committed CSV was made from the full log of a match on Busan (2,648
events). The full log isn't in the repository, so to rerun this step use the
sample:

```bash
python code/clean_map_log.py tests/fixtures/match_log_sample.txt cache/sample_cleaned.csv
```

Running it with only a log path overwrites `cache/cleaned_map_log.csv`.

Uploaded files are processed in memory and **not** saved, so the results
disappear when the page is refreshed. This was a deliberate choice: uploads
are personal stats files, not shared data.

### 4. Serve and visualize

| Route | What it returns |
| --- | --- |
| `/` | The dashboard (Overview, Total Stats and Charts tabs) |
| `GET /api/stats` | The contents of `cache/player_stats.json` |
| `POST /api/map-stats/upload` | Per-map stats, combined totals and per-scrim totals for an uploaded file |
| `GET /api/map-log` | Event counts from the cleaned CSV (pandas `value_counts`) |
| `GET /api/map-log/cleaned.csv` | Download of the cleaned CSV |
| `/docs` | Interactive API documentation |

The **Charts** tab draws eliminations, damage dealt and healing dealt for each
map, grouped by scrim. The best map in each scrim is shown in gold. The chart
code is in `code/static/charts.js` and `code/static/charts.css`.

## Course techniques used

| Technique | Where | Why it fits |
| --- | --- | --- |
| Reading files and string handling | `clean_map_log.py`, `parse_map_stats.py` | Both sources are messy text: brackets around timestamps, `15m 10s` durations, `16.7%` percentages, `N/A` values. |
| Data cleaning and reshaping | `clean_map_log.py` | Every event type has a different number of fields. Reshaping them into shared columns makes the log loadable as a table. |
| Date handling | `parse_match_log.py` | The match date is only in the log's filename. |
| pandas: DataFrame, `to_csv`, `read_csv`, filters, `value_counts`, `groupby` | `clean_map_log.py`, `stats_api.py` | Totals, per-scrim summaries and event counts are column operations over many rows, which is what pandas is for. |
| JSON | `cache/player_stats.json`, `fields_json` column | Nested profile data, and event values that don't share columns. |
| Web API with FastAPI | `stats_api.py` | Lets the dashboard, and anyone else, get the data as JSON and upload new files. |
| Error handling | All modules | Bad files return clear 400 or 413 messages with line numbers instead of crashing. |
| Testing with pytest | `tests/` | Unit tests for each parser, API tests and a smoke test that runs the cleaner from the terminal. |

The raw log is read with `csv.reader`, not `pd.read_csv`. `read_csv` needs
every line to have the same columns, and the log doesn't, so pandas starts
after the rows are cleaned.

## Project layout

| Path | Contents |
| --- | --- |
| `code/clean_map_log.py` | Raw match log → cleaned CSV |
| `code/parse_match_log.py` | Raw match log → Arlanta's stats for that map |
| `code/parse_map_stats.py` | ParserTime export → per-map stats |
| `code/stats_api.py` | FastAPI app: routes, pandas totals, per-scrim totals |
| `code/templates/stats.html` | Dashboard page |
| `code/static/` | Chart code, logos and the player picture |
| `cache/` | Saved pipeline output and the player profile JSON |
| `tests/` | pytest tests and sample input files in `tests/fixtures/` |
| `render.yaml` | Optional deployment to Render |

## Development history

The steps toward the final version are in the commit history
(`git log --oneline`). It goes from a hard-coded JSON stats page, to file
uploads with nothing stored on the server, to separate cleaning and parsing
modules, to the chart file, match-log support and pandas totals.

## Deploying (optional)

`render.yaml` is a Render Blueprint. Push the repository to GitHub, create a new
Blueprint in Render, and select the repository. The data in
`cache/player_stats.json` becomes public, so keep private information out of it.

## AI use statement

> **Draft. Edit this so it accurately describes how you worked before turning it in.**

I used Claude (Anthropic) in Claude Code as a coding assistant on this project.
It helped write and refactor code, including:

- the match-log parser
- moving the charts into their own file
- switching the totals and the saving of the cleaned CSV to pandas
- the dashboard styling
- tests and this README

I chose the data sources, decided what the site should show, and gave the
requirements. I reviewed and ran all the code myself and can explain how each
part works. I also asked for the code to be rewritten in the beginner style used
in IST356, so it matches what we learned in class. *[Add anything you wrote or
designed without AI, and anything you changed after reviewing its output.]*
