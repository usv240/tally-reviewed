"""Which best practices changed between two runs of the Well-Architected Review skill.

Reads the skill's own JSON output (schema field names, not guesses) and compares every best
practice present in both runs. Run 1 was full (261 best practices); run 2 was pillar-scoped to
Reliability and Operational Excellence (91), so only those 91 can be compared, and the rest are
counted as "not in run 2" rather than as unchanged.

    python -m evals.review_diff                     review/before against review/after
    python -m evals.review_diff a.json b.json       any two runs
    python -m evals.review_diff --json              machine-readable, for the page
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEFORE = ROOT / "review" / "before" / "aws-well-architected-review.json"
AFTER = ROOT / "review" / "after" / "aws-well-architected-review.json"

STATUS_ORDER = ["Not Implemented", "Partially Implemented", "Implemented"]
RISK_ORDER = ["Critical", "High", "Medium", "Low", "None", None]


def _ledger_evidence(path: Path, row: dict) -> str:
    """The evidence line exactly as the skill wrote it in its ledger file (the JSON keeps a summary)."""
    f = path.parent / "aws-well-architected-review-ledger" / str(row.get("ledger_file") or "")
    if not f.is_file():
        return ""
    block = f.read_text(encoding="utf-8").split(f"## {row['bp_id']} ", 1)
    if len(block) < 2:
        return ""
    for line in block[1].split("\n## ", 1)[0].splitlines():
        if line.startswith("- evidence:"):
            return line[len("- evidence:"):].strip()
    return ""


def _rows(path: Path) -> tuple[dict, dict[str, dict]]:
    d = json.loads(path.read_text(encoding="utf-8"))
    rows = {r["bp_id"]: dict(r) for r in d.get("ledger", [])}
    for r in rows.values():
        r["evidence_line"] = _ledger_evidence(path, r)
    return d, rows


RUN2_COMMIT = "review-run-2"
"""The commit run 2 reviewed. This change wrote the lines that differ between before-review and it."""

FIX_WORDS = ("HELD", "ProofHeld", "wa-f04", "Secrets Manager", "RuntimeEnvironmentSecrets", "metric filter",
             "test_held", "tally-single", "circuit", "held/")
"""Names that exist only because of this change, for evidence that is a live fact rather than a file."""


def _changed_lines() -> dict[str, list[tuple[int, int]]]:
    """For each file, the line ranges (in run 2's copy) this change added or edited."""
    import re
    import subprocess

    saved = ROOT / "review" / "changed_lines.json"
    try:
        out = subprocess.run(["git", "diff", "-U0", "before-review", RUN2_COMMIT], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        # The container has no git history: it reads the ranges saved when the diff was last run.
        return {k: [tuple(r) for r in v] for k, v in json.loads(saved.read_text()).items()} if saved.exists() else {}
    ranges: dict[str, list[tuple[int, int]]] = {}
    current = None
    for line in out.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@") and current:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, n = int(m.group(1)), int(m.group(2) or 1)
            if n:
                ranges.setdefault(current, []).append((start, start + n - 1))
    saved.write_text(json.dumps(ranges, sort_keys=True), encoding="utf-8")
    return ranges


_CHANGED: dict[str, list[tuple[int, int]]] | None = None


def cites_this_change(row: dict) -> bool:
    """True when run 2's evidence points at a line this change wrote, or names something it added."""
    global _CHANGED
    if _CHANGED is None:
        _CHANGED = _changed_lines()
    for ev in row.get("evidence") or []:
        f, line = ev.get("file"), ev.get("line")
        if f and isinstance(line, int) and any(a <= line <= b for a, b in _CHANGED.get(f, [])):
            return True
    return any(w in (row.get("evidence_line") or "") for w in FIX_WORDS)


def _direction(b: dict, a: dict) -> str:
    sb, sa = b.get("status"), a.get("status")
    if (sb not in STATUS_ORDER or sa not in STATUS_ORDER) and sb != sa:
        # Into or out of Cannot Determine or Not Applicable: a different judgement of scope, not a
        # better or worse build.
        return "reassessed"
    rb, ra = b.get("risk_level"), a.get("risk_level")
    if sb in STATUS_ORDER and sa in STATUS_ORDER and sb != sa:
        up = STATUS_ORDER.index(sa) > STATUS_ORDER.index(sb)
        if rb != ra and rb in RISK_ORDER and ra in RISK_ORDER and (RISK_ORDER.index(ra) > RISK_ORDER.index(rb)) != up:
            return "mixed"  # status and risk moved opposite ways: counted as neither better nor worse
        return "better" if up else "worse"
    if rb != ra and rb in RISK_ORDER and ra in RISK_ORDER:
        return "better" if RISK_ORDER.index(ra) > RISK_ORDER.index(rb) else "worse"
    return "changed" if (sb, rb) != (sa, ra) else "same"


def diff(before: Path = BEFORE, after: Path = AFTER) -> dict:
    db, b = _rows(before)
    da, a = _rows(after)
    common = sorted(set(b) & set(a))
    changes = []
    for bp in common:
        d = _direction(b[bp], a[bp])
        if d != "same":
            changes.append({"bp_id": bp, "direction": d,
                            "before": [b[bp].get("status"), b[bp].get("risk_level")],
                            "after": [a[bp].get("status"), a[bp].get("risk_level")],
                            "evidence_after": a[bp]["evidence_line"],
                            "cites_this_change": cites_this_change(a[bp])})
    return {
        "before": {"run_id": db.get("run_id"), "mode": db.get("review_mode"), "bps": len(b)},
        "after": {"run_id": da.get("run_id"), "mode": da.get("review_mode"), "bps": len(a)},
        "compared": len(common), "not_in_after": len(set(b) - set(a)),
        "better": sum(1 for c in changes if c["direction"] == "better"),
        "worse": sum(1 for c in changes if c["direction"] == "worse"),
        "reassessed": sum(1 for c in changes if c["direction"] == "reassessed"),
        "mixed": sum(1 for c in changes if c["direction"] == "mixed"),
        "better_citing_this_change": sum(1 for c in changes if c["direction"] == "better" and c["cites_this_change"]),
        "unchanged": len(common) - len(changes),
        "changes": changes,
    }


def main() -> int:
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    out = diff(Path(args[0]), Path(args[1])) if len(args) == 2 else diff()
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
        return 0
    print(f"run 1 {out['before']['run_id']} ({out['before']['mode']}, {out['before']['bps']} best practices)")
    print(f"run 2 {out['after']['run_id']} ({out['after']['mode']}, {out['after']['bps']} best practices)")
    print(f"compared {out['compared']}: {out['better']} better ({out['better_citing_this_change']} whose run-2 "
          f"evidence points at lines this change wrote), {out['worse']} worse, {out['mixed']} mixed, "
          f"{out['reassessed']} reassessed, "
          f"{out['unchanged']} unchanged; {out['not_in_after']} not in run 2's scope")
    if not out["changes"]:
        print("0 changed")
    for c in out["changes"]:
        mark = "*" if c["cites_this_change"] else " "
        print(f" {mark}{c['direction']:<10} {c['bp_id']:<12} {c['before'][0]}, {c['before'][1]}  ->  "
              f"{c['after'][0]}, {c['after'][1]}")
    print("* run 2's evidence points at a line this change wrote, or names something it added")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
