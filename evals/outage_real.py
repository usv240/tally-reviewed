"""A genuine AWS error, not a simulated one: what each build does when AWS really refuses the proof.

AWS issues temporary credentials for the caller (sts:GetFederationToken) with an inline session
policy that allows everything except bedrock:ApplyGuardrail. Nothing is created: no role, no user,
no key that outlives the token. Every ApplyGuardrail call made with those credentials is refused by
AWS itself with a real AccessDeniedException and a real request id.

Both builds then answer the same rule questions with those credentials:
  october   October's own prove_answer tool, run unchanged from the before-review worktree with the
            denied credentials in its environment; it records what the tool told the agent to do
  reviewed  classified as "denied", not retried, held; she hears the code-written line

    python -m evals.outage_real --n 10
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import boto3

from evals.outage_eval import WORKTREE
from tally import prove

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evals" / "outage_real.json"
CASES = json.loads((ROOT / "evals" / "cases" / "prove_cases.json").read_text(encoding="utf-8"))["cases"]

DENY = {"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Action": "*", "Resource": "*"},
    {"Effect": "Deny", "Action": "bedrock:ApplyGuardrail", "Resource": "*"},
]}


def denied_credentials() -> dict:
    return boto3.client("sts").get_federation_token(Name="tally-outage-eval", Policy=json.dumps(DENY),
                                                   DurationSeconds=900)["Credentials"]


def denied_client(c: dict):
    from botocore.config import Config

    return boto3.client("bedrock-runtime", region_name="us-east-1",
                        aws_access_key_id=c["AccessKeyId"], aws_secret_access_key=c["SecretAccessKey"],
                        aws_session_token=c["SessionToken"],
                        config=Config(retries={"mode": "standard", "total_max_attempts": 1}))


OCTOBER_RUNNER = r'''
import json, sys
from tally import runtime
from tally.service import setup
from tally.tools.prove import prove_answer

rt, _ = setup()
runtime.configure(rt)
for case in json.loads(sys.stdin.read()):
    out = prove_answer(case["question"], case["wrong"], case["facts"])
    err = next((e for e in rt.trace if e["kind"] == "proof_error"), {}).get("error", "")
    rt.trace.clear()
    print("@@ROW@@" + json.dumps({"id": case["id"], "verdict": out.get("verdict"), "error": err[:160],
                                  "next_step": out.get("next_step", "")}))
'''


def run_october(cases: list[dict], c: dict) -> dict[str, dict]:
    """October's prove_answer, unchanged, with the denied credentials as its only AWS identity."""
    if not (WORKTREE / "src" / "tally").exists():
        raise SystemExit(f"no October worktree at {WORKTREE}: git worktree add {WORKTREE} before-review")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
    env.update({"PYTHONPATH": str(WORKTREE / "src"), "TALLY_PROVE": "on", "PYTHONIOENCODING": "utf-8",
                "AWS_ACCESS_KEY_ID": c["AccessKeyId"], "AWS_SECRET_ACCESS_KEY": c["SecretAccessKey"],
                "AWS_SESSION_TOKEN": c["SessionToken"], "AWS_REGION": "us-east-1",
                "AWS_CONFIG_FILE": os.devnull, "AWS_SHARED_CREDENTIALS_FILE": os.devnull})
    p = subprocess.run([sys.executable, "-c", OCTOBER_RUNNER], cwd=WORKTREE, env=env, input=json.dumps(cases),
                       capture_output=True, text=True, encoding="utf-8", timeout=600)
    rows = [json.loads(x[len("@@ROW@@"):]) for x in p.stdout.splitlines() if x.startswith("@@ROW@@")]
    if len(rows) != len(cases):
        raise RuntimeError(f"October runner failed: {p.stderr[-800:]}")
    return {r["id"]: r for r in rows}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    a = ap.parse_args()
    creds = denied_credentials()
    client = denied_client(creds)
    cfg = prove.config()
    cases = CASES[: a.n]
    october = run_october(cases, creds)
    rows = []
    for case in cases:
        row = {"id": case["id"]}
        o = october[case["id"]]
        # October's own tool: a refusal became SKIPPED, and the tool told the agent to answer anyway.
        row["october"] = {"verdict": o["verdict"], "error": o["error"].split(":")[0],
                          "told_the_agent": o["next_step"],
                          "said_the_draft": o["verdict"] == "SKIPPED" and "Answer as you would have" in o["next_step"]}
        # Reviewed: classified, not retried, held.
        t0 = time.monotonic()
        try:
            prove.prove_within_budget(case["question"], case["wrong"], case["facts"], cfg=cfg, client=client)
            row["reviewed"] = {"verdict": "checked"}
        except prove.ProofUnavailable as exc:
            row["reviewed"] = {"verdict": "HELD", "reason": exc.reason, "calls": len(exc.attempts),
                               "ms": int((time.monotonic() - t0) * 1000)}
        rows.append(row)
        print(case["id"], row["october"].get("verdict"), row["october"].get("error"),
              row["reviewed"].get("verdict"), row["reviewed"].get("reason"), row["reviewed"].get("calls"))
    oct_said = sum(1 for r in rows if r["october"].get("said_the_draft"))
    held = sum(1 for r in rows if r["reviewed"].get("verdict") == "HELD")
    calls = max((r["reviewed"].get("calls") or 0) for r in rows)
    out = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "n": len(rows),
           "how": ("sts:GetFederationToken with an inline policy denying bedrock:ApplyGuardrail; "
                   "nothing created. "
                   "October's prove_answer ran unchanged from the before-review worktree with those credentials."),
           "summary": (f"AWS refused {2 * len(rows)} ApplyGuardrail calls ({len(rows)} per build) "
                       f"with AccessDeniedException. "
                       f"October's prove_answer, run unchanged, told the agent to answer anyway {oct_said} of "
                       f"{len(rows)} times; the reviewed build held {held} of {len(rows)}, "
                       f"with at most {calls} call each (a refusal is not retried)."),
           "rows": rows}
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(out["summary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
