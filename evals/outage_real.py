"""A genuine AWS error, not a simulated one: what each build does when AWS really refuses the proof.

AWS issues temporary credentials for the caller (sts:GetFederationToken) with an inline session
policy that allows everything except bedrock:ApplyGuardrail. Nothing is created: no role, no user,
no key that outlives the token. Every ApplyGuardrail call made with those credentials is refused by
AWS itself with a real AccessDeniedException and a real request id.

Both builds then answer the same rule questions through that client:
  october   one call, any exception becomes SKIPPED, the answer is said anyway
  reviewed  classified as "denied", not retried, held; she hears the code-written line

    python -m evals.outage_real --n 10
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import boto3

from tally import prove

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evals" / "outage_real.json"
CASES = json.loads((ROOT / "evals" / "cases" / "prove_cases.json").read_text(encoding="utf-8"))["cases"]

DENY = {"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Action": "*", "Resource": "*"},
    {"Effect": "Deny", "Action": "bedrock:ApplyGuardrail", "Resource": "*"},
]}


def denied_client():
    c = boto3.client("sts").get_federation_token(Name="tally-outage-eval", Policy=json.dumps(DENY),
                                                DurationSeconds=900)["Credentials"]
    from botocore.config import Config

    return boto3.client("bedrock-runtime", region_name="us-east-1",
                        aws_access_key_id=c["AccessKeyId"], aws_secret_access_key=c["SecretAccessKey"],
                        aws_session_token=c["SessionToken"],
                        config=Config(retries={"mode": "standard", "total_max_attempts": 1}))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    a = ap.parse_args()
    client = denied_client()
    cfg = prove.config()
    rows = []
    for case in CASES[: a.n]:
        row = {"id": case["id"]}
        # October: one call, any exception becomes SKIPPED and the draft is said.
        try:
            prove.prove(case["question"], case["wrong"], case["facts"], client=client, cfg=cfg)
            row["october"] = {"verdict": "checked"}
        except Exception as exc:
            err = getattr(exc, "response", {}) or {}
            row["october"] = {"verdict": "SKIPPED", "said_the_draft": True,
                              "error": (err.get("Error") or {}).get("Code", type(exc).__name__),
                              "request_id": (err.get("ResponseMetadata") or {}).get("RequestId", "")}
        # Reviewed: classified, not retried, held.
        t0 = time.monotonic()
        try:
            prove.prove_within_budget(case["question"], case["wrong"], case["facts"], cfg=cfg, client=client)
            row["reviewed"] = {"verdict": "checked"}
        except prove.ProofUnavailable as exc:
            row["reviewed"] = {"verdict": "HELD", "reason": exc.reason, "calls": len(exc.attempts),
                               "ms": int((time.monotonic() - t0) * 1000)}
        rows.append(row)
        print(case["id"], row["october"].get("error"), row["october"].get("request_id"),
              row["reviewed"].get("verdict"), row["reviewed"].get("reason"), row["reviewed"].get("calls"))
    oct_said = sum(1 for r in rows if r["october"].get("said_the_draft"))
    held = sum(1 for r in rows if r["reviewed"].get("verdict") == "HELD")
    calls = max((r["reviewed"].get("calls") or 0) for r in rows)
    out = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "n": len(rows),
           "how": "sts:GetFederationToken with an inline policy denying bedrock:ApplyGuardrail; nothing created",
           "summary": (f"{len(rows)} real AccessDeniedException responses from AWS. October's code passed the unproved "
                       f"draft on {oct_said} of {len(rows)} times; the reviewed build held {held} of {len(rows)}, "
                       f"with at most {calls} call each (a refusal is not retried)."),
           "rows": rows}
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(out["summary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
