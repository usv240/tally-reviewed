"""Every number in the README's November section is the one python -m evals.score --outage prints.

Each number sits between <!--n:KEY--> markers. This reads them and checks each against the saved
results, so the page cannot drift from the measurement.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def expected() -> dict:
    runs = json.loads((ROOT / "evals" / "outage_results.json").read_text(encoding="utf-8"))["runs"]
    s = {k: v["summary"] for k, v in runs.items()}
    return {
        "A_heard": s["A_throttle"]["heard_unchecked"], "B_heard": s["B_throttle"]["heard_unchecked"],
        "D_heard": s["D_throttle"]["heard_unchecked"],
        "A_labelled": s["A_throttle"]["labelled_unchecked"], "B_labelled": s["B_throttle"]["labelled_unchecked"],
        "A_wrong": s["A_throttle"]["wrong_heard"], "B_wrong": s["B_throttle"]["wrong_heard"],
        "D_wrong": s["D_throttle"]["wrong_heard"],
        "D_proved": s["D_throttle"]["held_then_proved"], "D_rule": s["D_throttle"]["held_then_rule_told"],
        "D_asked": s["D_throttle"]["held_then_undecided"],
        "burst_held": s["D_burst"]["held"], "none_held": s["D_none"]["held"],
        "A2_labelled": s["A_throttle_r2"]["labelled_unchecked"], "A2_wrong": s["A_throttle_r2"]["wrong_heard"],
        "D2_wrong": s["D_throttle_r2"]["wrong_heard"],
    }


def test_readme_numbers_match_the_saved_results():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    found = re.findall(r"<!--n:(\w+)-->(\d+)<!--/n-->", text)
    assert found, "the README has no marked numbers"
    want = expected()
    for key, value in found:
        assert int(value) == want[key], f"README says {key}={value}; the results say {want[key]}"
