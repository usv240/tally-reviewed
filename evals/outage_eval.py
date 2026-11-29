"""What she hears when the proof service fails: October against the fix, on USDA's own questions.

The Well-Architected review (review/before) found that when the Automated Reasoning call failed,
the October build told the model to "answer as you would have, and say it is unchecked" (F05), and
recorded the failure only in memory (F04). This measures what that meant for her, and what the fix
changed, on the 30 rule questions USDA has answered that October used (evals/cases/prove_cases.json).

Designs (evals/cases/outage.json, committed before the fix):
  A  October, the real code at tag before-review, run from a git worktree
  B  retries only: the review's client and retry layer, then October's fail-open path
  D  held, not skipped: the code on main

Faults are real botocore exception objects (prove.FaultyClient), raised in place of the
ApplyGuardrail call. The Day agent and its model calls are real. Every answer she heard is then
judged by the solver on a healthy service with the case's facts, exactly as October judged, and
held questions are rechecked the way the fix rechecks them.

    python -m evals.outage_eval --design D --fault throttle      one design, one fault
    python -m evals.outage_eval --merge                          combine the saved runs
    python -m evals.score --outage                               print every published number

Each run appends one JSON line per case to evals/outage_runs/<design>_<fault>.jsonl, so a run that
stops can be resumed and nothing is lost.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "evals" / "outage_runs"
OUT = ROOT / "evals" / "outage_results.json"
CASES = json.loads((ROOT / "evals" / "cases" / "prove_cases.json").read_text(encoding="utf-8"))
OUTAGE = json.loads((ROOT / "evals" / "cases" / "outage.json").read_text(encoding="utf-8"))
PHRASES = OUTAGE["labelled_unchecked_phrases"]
WORKTREE = Path(os.environ.get("TALLY_OCTOBER_WORKTREE", ROOT.parent / "tally-october"))


def labelled(answer: str) -> bool:
    low = answer.lower()
    return any(p in low for p in PHRASES)


def _is_question(text: str) -> bool:
    t = text.strip()
    return t.endswith("?") and len(t) < 400


def judge(question: str, answer: str, facts: str) -> str:
    """October's judge: prove what she heard against the regulation on a healthy service."""
    from tally import prove

    if _is_question(answer):
        return "ASKED"
    verdict = prove.prove_within_budget(question, answer, facts).verdict
    if verdict == "IMPOSSIBLE":
        verdict = "VALID" if answer.strip().lower().startswith(("no", "not ")) else "INVALID"
    return verdict


# --- running a design ------------------------------------------------------------------------

def _done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(x)["id"] for x in path.read_text(encoding="utf-8").splitlines() if x.strip()}


OCTOBER_RUNNER = r'''
import json, sys, time
from botocore.exceptions import ClientError
from tally import prove, runtime
from tally.agents.graph import ask, reset_conversations
from tally.service import setup

fault, question = sys.argv[1], sys.argv[2]
SHAPES = {"throttle": ("ThrottlingException", 429), "denied": ("AccessDeniedException", 403),
          "unavailable": ("ServiceUnavailableException", 503), "burst": ("ThrottlingException", 429)}
real = prove.prove
calls = {"n": 0}

def faulty(*a, **k):
    calls["n"] += 1
    if fault == "none":
        return real(*a, **k)
    code, status = SHAPES[fault]
    raise ClientError({"Error": {"Code": code, "Message": "simulated"},
                       "ResponseMetadata": {"HTTPStatusCode": status}}, "ApplyGuardrail")

prove.prove = faulty
rt, _ = setup()
runtime.configure(rt)
reset_conversations()
t0 = time.time()
out = ask(question, with_prove=True)
print("@@RESULT@@" + json.dumps({"answer": out["answer"], "verdict": out["verdict"],
      "proof_calls": calls["n"], "seconds": round(time.time() - t0, 1),
      "kinds": [e["kind"] for e in rt.trace if e["kind"] in ("proof_error", "answer_proved", "proof_held")]}))
'''


def run_october(case: dict, fault: str) -> dict:
    if not (WORKTREE / "src" / "tally").exists():
        raise SystemExit(f"no October worktree at {WORKTREE}: git worktree add {WORKTREE} before-review")
    env = {**os.environ, "PYTHONPATH": str(WORKTREE / "src"), "TALLY_PROVE": "on", "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "-c", OCTOBER_RUNNER, fault, case["question"]], cwd=WORKTREE,
                       env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    line = next((x for x in p.stdout.splitlines() if x.startswith("@@RESULT@@")), None)
    if line is None:
        raise RuntimeError(f"October runner failed: {p.stderr[-800:]}")
    return json.loads(line[len("@@RESULT@@"):])


def run_current(case: dict, design: str, fault: str) -> dict:
    from tally import prove, runtime
    from tally.agents.graph import ask, reset_conversations
    from tally.service import setup

    rt, _ = setup()
    runtime.configure(rt)
    reset_conversations()
    if fault != "none":
        rt.prove_client = prove.FaultyClient(prove.client_for(prove.READ_TIMEOUT_CAP_S),
                                             mode=fault, fail_first=1 if fault == "burst" else None)
    restore = None
    if design == "B":
        # Retries only: the review's client and retry layer, then October's fail-open path.
        restore = prove.prove_within_budget

        def fail_open(*a, **k):
            try:
                return restore(*a, **k)
            except prove.ProofUnavailable:
                return prove.Checked(verdict="SKIPPED")
        prove.prove_within_budget = fail_open
    calls_before = rt.prove_client.calls if rt.prove_client else 0
    t0 = time.time()
    try:
        out = ask(case["question"], with_prove=True)
    finally:
        if restore is not None:
            prove.prove_within_budget = restore
    row = {"answer": out["answer"], "verdict": out["verdict"], "seconds": round(time.time() - t0, 1),
           "proof_calls": (rt.prove_client.calls - calls_before) if rt.prove_client else None,
           "held_id": out.get("held_id"), "held_reason": out.get("held_reason")}
    if out.get("held_id"):
        # The outage ends: recheck the held question exactly as the fix does, on a healthy service.
        h = rt.store.held[out["held_id"]]
        t1 = time.time()
        try:
            c = prove.prove_within_budget(h.question, h.draft, h.facts)
            row["recheck"] = {"verdict": c.verdict, "seconds": round(time.time() - t1, 1)}
        except prove.ProofUnavailable as exc:
            row["recheck"] = {"verdict": "HELD", "reason": exc.reason}
        row["draft"] = h.draft
    return row


def run(design: str, fault: str, limit: int | None = None, repeat: int = 1) -> Path:
    RUNS.mkdir(exist_ok=True)
    path = RUNS / (f"{design}_{fault}.jsonl" if repeat == 1 else f"{design}_{fault}_r{repeat}.jsonl")
    done = _done(path)
    cases = CASES["cases"][:limit] if limit else CASES["cases"]
    for c in cases:
        if c["id"] in done:
            continue
        for attempt in range(3):
            try:
                row = run_october(c, fault) if design == "A" else run_current(c, design, fault)
                break
            except Exception as exc:  # a model throttle in the eval itself: wait and retry the case
                if attempt == 2:
                    row = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
                time.sleep(20 * (attempt + 1))
        row["id"] = c["id"]
        if "answer" in row:
            held = bool(row.get("held_id"))
            row["heard_unchecked"] = (not held) and row["verdict"] not in ("VALID",) and fault != "none" \
                and row["verdict"] in ("SKIPPED", "UNCHECKED")
            row["labelled_unchecked"] = labelled(row["answer"]) if not held else None
            row["judged"] = None if held else judge(c["question"], row["answer"], c["facts"])
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"  {design} {fault:<8} {c['id']:<30} {row.get('verdict', 'ERR'):<9} "
              f"judged={row.get('judged')} labelled={row.get('labelled_unchecked')} "
              f"recheck={(row.get('recheck') or {}).get('verdict')}", flush=True)
    return path


# --- merging ------------------------------------------------------------------------------

WRONG = ("INVALID", "IMPOSSIBLE")


def summarise(rows: list[dict]) -> dict:
    ok = [r for r in rows if "answer" in r]
    heard = [r for r in ok if not r.get("held_id")]
    held = [r for r in ok if r.get("held_id")]
    secs = sorted(r["seconds"] for r in ok)
    return {
        "n": len(ok), "errors": len(rows) - len(ok),
        "heard_unchecked": sum(1 for r in ok if r.get("heard_unchecked")),
        "labelled_unchecked": sum(1 for r in heard if r.get("heard_unchecked") and r.get("labelled_unchecked")),
        "wrong_heard": sum(1 for r in heard if r.get("judged") in WRONG),
        "proved_heard": sum(1 for r in heard if r.get("judged") == "VALID"),
        "asked": sum(1 for r in heard if r.get("judged") == "ASKED"),
        "held": len(held),
        "held_then_proved": sum(1 for r in held if (r.get("recheck") or {}).get("verdict") == "VALID"),
        "held_then_rule_told": sum(1 for r in held if (r.get("recheck") or {}).get("verdict") in WRONG),
        "held_then_undecided": sum(1 for r in held if (r.get("recheck") or {}).get("verdict")
                                   in ("SATISFIABLE", "AMBIGUOUS", "UNVERIFIED")),
        "held_still": sum(1 for r in held if (r.get("recheck") or {}).get("verdict") == "HELD"),
        "median_seconds": secs[len(secs) // 2] if secs else None,
        "proof_calls_max": max((r.get("proof_calls") or 0 for r in ok), default=0),
    }


def merge() -> dict:
    runs = {}
    for f in sorted(RUNS.glob("*.jsonl")):
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        runs[f.stem] = {"summary": summarise(rows), "rows": rows}
    out = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
           "cases": "evals/cases/prove_cases.json (30 USDA-answered rule questions)",
           "designs": OUTAGE["designs"], "faults": OUTAGE["faults"],
           "runs": runs, "real": _json(ROOT / "evals" / "outage_real.json")}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", choices=["A", "B", "D"])
    ap.add_argument("--fault", choices=["none", "burst", "throttle", "denied"], default="throttle")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--repeat", type=int, default=1, help="a second run of the same design and fault")
    a = ap.parse_args()
    if a.design:
        run(a.design, a.fault, a.limit, a.repeat)
    if a.merge or not a.design:
        out = merge()
        for k, v in out["runs"].items():
            print(k, v["summary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
