# Overwatch Stats: IST356 Project

This project takes my Overwatch game files, cleans them up, and shows my stats
on a website. The site has totals, stats for each scrim, and charts.

```
match log (.txt)            ──► clean_map_log.py ──► cache/cleaned_map_log.csv
ParserTime file or log      ──► upload on website ──► totals + charts
cache/player_stats.json     ──► Overview tab
```

## How to run it

Run these commands from the main project folder (they were tested in GitHub
Codespaces).

1. Install what the project needs:

   ```bash
   pip install -r requirements.txt
   ```

2. Start the website. If it doesn't work, run the debugger and try again.

   ```bash
   uvicorn stats_api:app --app-dir code --host 0.0.0.0 --port 8000
   ```

3. Open `http://127.0.0.1:8000/`. In Codespaces, open port 8000 from the
   **Ports** tab.

4. Go to the **Total Stats** tab, pick `tests/fixtures/map_stats_sample.txt`,
   and click **Upload stats**. The totals, scrim table, map details and
   **Charts** tab will fill in. You can also upload
   `tests/fixtures/match_log_sample.txt`, which is a match log that was already
  cleaned. Raw match logs (`Log-....txt`) work too.

5. Run the tests:

   ```bash
   pytest tests
   ```

## How it works

### 1. Get the data

The project uses three kinds of files:

- **Match logs** (`Log-....txt`): the game writes one line for every event,
  like damage, healing or a kill. A match log that was already cleaned by
  `clean_map_log.py` (the CSV with `timestamp,event_type,...` columns) can be
  used the same way, even if it is saved as `.txt`.
- **ParserTime files** (`.txt`): stats for each map, copied from ParserTime.
- **`cache/player_stats.json`**: my profile, teams and tournament results,
  typed in from Liquipedia.

### 2. Clean and change the data

- `clean_map_log.py` fixes the messy match log. It removes the brackets from
  times, turns text into numbers, skips blank lines, and puts every event into
  the same 8 columns.
- `parse_map_stats.py` and `parse_match_log.py` read the stat files. They
  turn text like `15m 10s` and `16.7%` into numbers and treat `N/A` as 0. If a
  line is wrong, they say which line.
- `stats_api.py` uses **pandas** to add up the stats, work out K/D and
  per-10-minute numbers, and group the maps by scrim.

### 3. Save the data

The cleaned match log is saved as `cache/cleaned_map_log.csv`. To try the
cleaning step yourself, run:

```bash
python code/clean_map_log.py tests/fixtures/match_log_sample.txt cache/sample_cleaned.csv
```

Files you upload on the website are **not** saved. They go away when you
refresh the page.

### 4. Show the data

The website has three tabs:

- **Overview**: my profile, teams and tournament results.
- **Total Stats**: upload a file to see totals, stats per scrim and each map.
- **Charts**: eliminations, damage and healing for each map. The best map in
  each scrim is gold.

You can also see the raw data at `/api/stats`, `/api/map-log` and `/docs`.

## What I used from class

| Technique | Where | Why |
| --- | --- | --- |
| Reading files and working with text | `clean_map_log.py`, `parse_map_stats.py` | The game files are messy text. |
| Cleaning and reshaping data | `clean_map_log.py` | Each event has a different number of fields, so they need to be put in the same columns. |
| Dates | `parse_match_log.py` | The match date is in the file name. |
| pandas | `clean_map_log.py`, `stats_api.py` | Easy way to add up, count and group lots of rows. |
| JSON | `cache/player_stats.json` | Stores my profile info. |
| FastAPI | `stats_api.py` | Runs the website and lets you upload files. |
| Error handling | All files | Bad files show a clear message instead of crashing. |
| pytest | `tests/` | Checks that each part works. |

The raw match log is read with `csv.reader` instead of pandas. pandas needs
every line to have the same number of columns, and the log doesn't.

## Files

| File | What it does |
| --- | --- |
| `code/clean_map_log.py` | Cleans a match log and saves it as a CSV |
| `code/parse_match_log.py` | Gets my stats from a match log |
| `code/parse_map_stats.py` | Gets my stats from a ParserTime file |
| `code/stats_api.py` | Runs the website and adds up the stats |
| `code/templates/stats.html` | The website page |
| `code/static/` | Charts, logos and my picture |
| `cache/` | Saved data |
| `tests/` | Tests and sample files |

## How I built it

You can see each step in the commit history. I started with a stats page
using a fixed JSON file. Then I added file uploads, split the code into
cleaning and reading files, and added charts, match log support and pandas.

## AI use statement

I used Claude (Anthropic) in Claude Code as a coding assistant on this project.
It helped with:

- the match log reader
- switching the totals and the cleaned CSV to pandas
- the website styling
- this README
- debugging when code wasn't working or showed errors
- repetitive code

I chose the data sources, decided what the site should show, and gave the
requirements. I reviewed and ran all the code myself and can explain how each
part works. I pulled files from ParserTime to use in this example, but the raw
files still work. AI designed the website's look with the colors and style I
asked for, based on what I wanted and how I wanted it shown.
