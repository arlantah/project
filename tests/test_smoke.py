"""Smoke test: does the cleaning program run start to finish from the terminal?

It runs code/clean_map_log.py the same way the README does, on the sample
match log in tests/fixtures, and checks that it writes a CSV pandas can load.
"""

import subprocess
import sys
from pathlib import Path

import pandas as pd

SAMPLE_LOG = Path(__file__).parent / "fixtures" / "match_log_sample.txt"


def test_clean_map_log_runs_from_the_terminal(tmp_path):
    output = tmp_path / "cleaned.csv"
    result = subprocess.run(
        [sys.executable, "code/clean_map_log.py", str(SAMPLE_LOG), str(output)],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert "cleaned events" in result.stdout

    events = pd.read_csv(output, dtype=str, keep_default_na=False)
    assert events["event_type"].iloc[0] == "match_start"
    assert "Arlanta" in list(events["player"])
