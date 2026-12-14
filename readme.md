# IST356 Project

This is an **empty project repository**. Fork it to start your IST356 project. It has the same development environment as the course repository and the assignments, so everything you used in class (Python, pandas, Streamlit, FastAPI, Playwright, Jupyter, pytest) is ready to go.

**Project details, requirements, what to turn in, and the rubric are in the syllabus:**
https://mafudge.github.io/ist356/syllabus.html#project

## Getting Started

1. Fork this repository to your own GitHub account.
2. Open your fork in a GitHub Codespace, or clone it and choose **Reopen in Container** in VS Code (you need Docker Desktop). It uses the same `mafudge/ist356` image as the course.
3. If your project needs a package the image doesn't have, add it to `requirements.txt`. It is installed when the container is created, or you can run `pip install -r requirements.txt` yourself.

## Folder Layout

| Folder / File | What goes there |
| --- | --- |
| `code/` | Your project's Python code. `code/project.py` is a small example; replace it with your own. |
| `tests/` | Your tests. `test_unit.py` and `test_smoke.py` are examples to copy. |
| `cache/` | Files your programs save, such as data you download and the output of each pipeline step. |
| `requirements.txt` | Any extra packages your project needs. |

## Running Your Code

These are the same launch configurations as the course repo. From the VS Code **Run and Debug** panel, open a file and choose:

- **Python Debugger: Current File** runs the open file as a Python program.
- **Streamlit Run: Current File** runs the open file as a Streamlit app.
- **FastAPI Run: Current File** runs the open file as a FastAPI app with auto-reload.

From a terminal, run the commands from the repository root:

```bash
python code/project.py
streamlit run code/your_app.py
```

## Player Stats API

The local stats dashboard uses a JSON file that you can populate with manually
entered or exported data. It does not automatically access Liquipedia.

Run the app from the repository root:

```bash
uvicorn stats_api:app --app-dir code --host 0.0.0.0 --port 8000 --reload
```

Open `http://127.0.0.1:8000/` for the dashboard or
`http://127.0.0.1:8000/docs` for the interactive API documentation.
`GET /api/stats` returns the contents of `cache/player_stats.json`. The file
contains the expected structure and can be updated with player details,
statistics, team history, achievements, and recent matches.
In the VS Code dev container, port 8000 is configured to forward automatically;
use the forwarded URL shown in the **Ports** view.

To add a player picture, place an image file (for example
`portrait.jpg`) in `code/static/` and set `"image": "/static/portrait.jpg"`
inside the `player` object in `cache/player_stats.json`. Commit the image along
with the JSON file so it is included when deploying.

### Total Stats

The **Total Stats** tab summarizes Arlanta's entered map data and keeps a
per-map breakdown below it. The app does not scrape ParserTime; add each
user-provided map record to `cache/map_stats.json`. Counts, damage, healing,
and ultimate values are summed; K/D, KA/D, and DD/HR are recalculated from
combined counts. The Per 10 Minutes section divides each nonzero metric's
combined value by the playtime of maps where that metric is nonzero, then
multiplies by 10. Zero values display as N/A and their map time is excluded
for that metric. First-death percentages are simple averages of nonzero map
values because event counts are not provided. `GET /api/map-stats` returns
both the map records and calculated totals.

The Overview page's **Tournament Results** table is stored in the
`tournament_results` array in `cache/player_stats.json`.

The **Charts** tab compares healing dealt for each map, grouped by scrim.
Zero values are shown as N/A.

### Map-Log Data Cleaning Example

The user-provided `Log-2026-09-10-20-05-16.txt` map log demonstrates the data
pipeline from source file to dashboard:

1. **Acquire:** `code/clean_map_log.py` reads the supplied log file. It is a
   headerless, comma-separated event log; the original attachment is not
   included in the repository, so provide its path when rerunning the pipeline.
2. **Transform:** the script trims fields, normalizes bracketed clock strings,
   parses elapsed seconds, restores coordinate tuples split by embedded commas,
   and reshapes each event into shared columns plus JSON fields for
   event-specific values and positions. Unknown event values are preserved
   rather than assigned undocumented meanings.
3. **Save:** the transformed rows are written as `cache/cleaned_map_log.csv`,
   a consistent CSV suitable for downstream processing.
4. **Visualize:** `GET /api/map-log` aggregates event counts from that CSV. The
   **Charts** tab visualizes Arlanta-attributed event counts alongside the
   healing-by-map chart; `GET /api/map-log/cleaned.csv` serves the cleaned data.

These are appropriate course techniques for this source: string and numeric
conversion, data cleaning, reshaping heterogeneous rows, and aggregation by
event type. The original source is required to regenerate the output:

```bash
python code/clean_map_log.py path/to/Log-2026-09-10-20-05-16.txt
```

`tests/test_clean_map_log.py` preserves representative input/output cases,
including the coordinate-splitting problem. The Git history preserves project
iterations; inspect it with `git log --oneline`.

### Deploying on Render

The repository includes a Render Blueprint in `render.yaml`. To publish the
site, push the project to a GitHub repository, then create a new Blueprint in
Render and select that repository. Render will build and start the FastAPI
service using the Blueprint. The site will be public at its Render URL:

- `/` — stats dashboard
- `/api/stats` — stats JSON
- `/api/map-log` — cleaned map-log summary
- `/api/map-log/cleaned.csv` — cleaned event data
- `/docs` — interactive API documentation

The stats file is read from the repository, so changes to
`cache/player_stats.json` must be committed and pushed to update the deployed
site. Don't include private information in this public data.

## Running Tests

The tests work the same way as in the assignments. Use the **Testing** panel in VS Code, or run this from the repository root:

```bash
pytest tests
```

There are two kinds of example tests:

- **Unit tests** (`tests/test_unit.py`) check one function at a time on small inputs you can work out by hand.
- **Smoke tests** (`tests/test_smoke.py`) run a whole program and check that it finishes without crashing.

`conftest.py` makes the modules in `code/` importable from your tests (`from project import word_count`). It also runs every test from the repository root, so paths like `cache/data.csv` work the same in your tests and your programs.

## Your README

When you turn in your project, replace this file with your own `README.md`. See the syllabus for what it must include.
