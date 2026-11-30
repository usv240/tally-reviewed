# Tally, re-reviewed: held, not skipped

**An AWS Well-Architected review found the one moment my agent's guarantee did not hold. Now the answer waits for its proof.**

| | |
|---|---|
| **Try an outage on your own question** | <https://dtvxrkiam6.us-east-1.awsapprunner.com/review.html> (no login) |
| **Video, 2:44** | <https://youtu.be/SRbXI8GMw3Y> |
| **What changed** | [`before-review...main`](https://github.com/usv240/tally-reviewed/compare/before-review...main), or the [fix in seven files](#the-fix-in-seven-files) |
| **The review itself** | [`review/before/`](review/before/) (run 1), [`review/after/`](review/after/) (run 2), [`review/TRANSCRIPT.md`](review/TRANSCRIPT.md) (the skill's tool calls) |
| **Challenge** | AWS Builder Center, *Let the Agent Review You*, November 2026 |

> The model drafts. The regulation decides. Code decides what she hears when the regulation cannot be asked.

---

## In one minute

**Tally** helps home child care providers in the USDA Child and Adult Care Food Program (CACFP). She photographs the plate and says who is here; Tally writes the meal record, checks allergies and works out the monthly claim. When she asks a food-program rule question, Tally's tool `prove_answer` checks the answer against the federal rule, [7 CFR 226.20](https://www.ecfr.gov/current/title-7/section-226.20), with **Amazon Bedrock Automated Reasoning checks** before she hears it. That tool won the October *Give your Agent a Tool* challenge.

I ran the **AWS Well-Architected Review skill** from **Agent Toolkit for AWS** on that winning code. It found the gap: if the proof service was throttled or down, the answer went out anyway, labelled "unchecked". A label is not a check. In a simulated outage the October build sent <!--n:A_heard-->30<!--/n--> of 30 rule answers unchecked, and <!--n:A_wrong-->3<!--/n--> were wrong.

Now the answer is **held** until it can be proved. During the same outage, wrong answers heard: <!--n:D_wrong-->0<!--/n-->. When AWS came back, the proof decided every held question. I ran the review a second time, and graceful degradation (REL05-BP01) moved from *Partially Implemented* to **Implemented**.

---

## What the review found

The skill ran in Claude Code, loaded through the AWS MCP Server. It read the Well-Architected Framework live: **261 of 261 best practices**, all six pillars, plus Cloud Foundations. It used full mode with criticality set to high, and I briefed it on what worried me: *"what happens when an AWS dependency fails."*

Its verdict was overall maturity 2 of 5, with Reliability at 1. Its *Do First* list named the problem in plain words:

- **F04, High:** "A Bedrock or guardrail outage silently turns every rule answer unchecked, and nobody is told."
- **F05, High:** Bedrock was an untimed dependency, with default retries stacked under the agent's own and one lock across every request. "When the guardrail call raises, the proof becomes SKIPPED and the agent answers marked unchecked."
- **F02, Critical:** a hardcoded signing secret and a shared API key.

Its own trade-off analysis set the design brief: *"size timeouts from measured p99, alarm on the SKIPPED rate, and define what the agent may say when a proof times out."*

I had seen this failure once already. On 24 October the first live deploy reported a proof-service failure as "switched off". I fixed the label that day (`a9664b8`) and kept the behaviour. The tool's first commit even had a test asserting it: `test_a_service_error_degrades_to_skipped`.

## What I changed

**Principle: degrade the service, never the guarantee.**

| Change | What it does | Review item |
|---|---|---|
| **One retry layer** | At most 3 attempts inside an 18-second budget, with full-jitter backoff. Botocore's own retries are off. Read timeouts are capped at 15 s, above October's slowest measured check (10.2 s). | F05, [REL05-BP03](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_mitigate_interaction_failure_limit_retries.html), [REL05-BP05](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_mitigate_interaction_failure_client_timeouts.html) |
| **Held, not skipped** | A new verdict, `HELD`, with one reason code per error the [ApplyGuardrail API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ApplyGuardrail.html) documents. A hold is never a verdict. | F04, F05 |
| **Code writes what she hears** | While a question is held she hears a fixed line: "I've saved your question, and I'll answer it once I can check it against the food program rule, at the latest in tonight's summary." The model's draft is kept and never said. | [REL05-BP01](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_mitigate_interaction_failure_graceful_degradation.html) |
| **The proof decides on recovery** | The held question is rechecked on her next request and before the evening summary, with the service lock released around the proof call. | F05 |
| **The promise survives a restart** | Each held question is written to the S3 Object Lock ledger (`held/`), where proof receipts already go, before she hears it is saved, and is read back at startup. | F01, REL05-BP06 |
| **A circuit breaker** | After 3 checks in a row cannot run, the next ones are held at once for 30 s, and then one check is let through. A long outage costs no waiting. | REL05-BP01 |
| **One contract everywhere** | `/api/prove` and the public Lambda return HTTP 503, `Retry-After` and `"verdict": "HELD"`, so no caller can mistake a hold for a pass. | F04 |
| **A photo that cannot be read** | The meal is kept as pending, she is asked what is on the plate, and the allergy check runs on her words. Before, this returned HTTP 500. | F05 |
| **Six alarms** | Built in the skill's guardrails path ([`review/TRANSCRIPT.md`](review/TRANSCRIPT.md#the-guardrails-path-f04-alarms)): App Runner 5xx and p95 latency, Lambda errors and throttles, proofs held, and receipts unfiled. They go to a KMS-encrypted SNS topic. Every hold is a [CloudWatch EMF](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Specification.html) metric. | F04 |
| **Secrets** | Both secrets moved to AWS Secrets Manager, startup is refused without them, and CI runs a secret scan. | F02 |
| **One instance** | App Runner is pinned to one instance, because the demo day lives in one container's memory. This is the interim step the report gave. | F01 |

### The fix in seven files

| File | What to look at |
|---|---|
| [`src/tally/prove.py`](src/tally/prove.py) | `prove_within_budget`, `ProofUnavailable`, `classify`, `Breaker` |
| [`src/tally/tools/prove.py`](src/tally/tools/prove.py) | `hold()`: a hold does not use an attempt, and the agent is told what to say |
| [`src/tally/agents/graph.py`](src/tally/agents/graph.py) | the gate in `ask()` that swaps a held draft for the code-written line |
| [`src/tally/recheck.py`](src/tally/recheck.py) | the recheck, with the proof called outside the lock |
| [`src/tally/held_ledger.py`](src/tally/held_ledger.py) | held questions saved to S3 and restored at startup |
| [`lambda/handler.py`](lambda/handler.py) | the public 503 `HELD` contract |
| [`deploy/guardrails/f04-alarms.yaml`](deploy/guardrails/f04-alarms.yaml) | the six alarms and the encrypted topic |

## Architecture

```mermaid
flowchart LR
    P["Provider<br/>photo and voice"] --> A["Tally on AWS App Runner<br/>Strands agents"]
    A -->|"drafts an answer"| M["Amazon Bedrock<br/>Claude models"]
    A -->|"prove_answer"| B{"Proof within budget<br/>3 tries, 18 s, breaker"}
    B -->|"proof ran"| G["Bedrock Guardrails<br/>Automated Reasoning<br/>7 CFR 226.20"]
    G -->|"VALID, INVALID or<br/>needs a fact"| A
    B -->|"proof could not run"| H["HELD<br/>code-written reply"]
    H --> S3[("S3 Object Lock ledger<br/>receipts and held questions")]
    H -->|"recheck on next request<br/>or tonight's summary"| B
    A -.->|"EMF metrics"| CW["CloudWatch<br/>6 alarms"] -.-> SNS["SNS<br/>KMS-encrypted"]
    SM["Secrets Manager"] -.-> A
```

The same proof is also a public API: an AWS Lambda Function URL that any agent can call. It answers 503 `HELD` under the same rules.

## Before and after

### How it was measured

- **Questions:** 30 food-program rule questions that USDA itself has answered (the set October used, with [sources](reasoning/SOURCES.md)).
- **Agent:** the real Day agent, making real model calls.
- **Outage:** every proof call failed with a locally built `ClientError` in the exact ApplyGuardrail error shape.
- **Builds compared:**
  - *October* is the real code at tag `before-review`, run from a git worktree.
  - *Retries only* adds the review's retry layer but keeps October's fail-open path.
  - *Held* is this build.
- **Judging:** afterwards, every answer was checked by the solver on a healthy service.

### Results

| During a simulated outage | October | Retries only | Held |
|---|---|---|---|
| Rule answers she heard unchecked | <!--n:A_heard-->30<!--/n--> | <!--n:B_heard-->30<!--/n--> | <!--n:D_heard-->0<!--/n--> |
| Of those, the model said "unchecked" | <!--n:A_labelled-->30<!--/n--> | <!--n:B_labelled-->30<!--/n--> | |
| Wrong rule answers she heard | <!--n:A_wrong-->3<!--/n--> | <!--n:B_wrong-->8<!--/n--> | <!--n:D_wrong-->0<!--/n--> |
| Held, then on recovery: proved and said | | | <!--n:D_proved-->3<!--/n--> |
| Held, then on recovery: corrected with the rule | | | <!--n:D_rule-->8<!--/n--> |
| Held, then on recovery: asked for the one fact that decides it | | | <!--n:D_asked-->19<!--/n--> |

**The trade, stated plainly.** During the outage the held build gives her no rule answer. When the service returns, the proof decides each question. October gave her 30 answers: when re-checked on a healthy service, 10 could be proved right and 3 were contradicted, and she had no way to tell which was which. Model drafts vary between runs (October's second run had 2 wrong), so read the fail-open columns as a range; neither reaches 0. The review's own trade-off chose correctness for this path, and so did I.

**A real refusal from AWS, not a simulation.** I asked AWS STS for temporary credentials whose policy denies `bedrock:ApplyGuardrail`; nothing new was created. AWS refused all 20 calls (10 per build) with `AccessDeniedException`. October's own `prove_answer`, run unchanged with those credentials, told the agent to "answer as you would have" 10 times of 10. The held build held 10 of 10, with one call each, because a refusal is not retried. The results are in [`evals/outage_real.json`](evals/outage_real.json).

**More checks:**

- **A brief throttle** (the first call fails): <!--n:burst_held-->0<!--/n--> of 30 held, because the retry absorbed it.
- **AWS healthy, the control:** <!--n:none_held-->0<!--/n--> of 30 newly held, in both runs. Wrong answers heard were 0 and 1 for each build, the same residual October measured with the tool on a healthy day.
- **Run twice, because model drafts vary.** In the second outage run October's agent said "unchecked" <!--n:A2_labelled-->27<!--/n--> times of 30, and <!--n:A2_wrong-->2<!--/n--> wrong answers reached her. The held build again held all 30 and served <!--n:D2_wrong-->0<!--/n--> wrong.
- **The live record:** the public Lambda's own logs show 808 calls in 60 days with no Bedrock throttling, quota or availability errors. On 24 November Lambda's concurrency limit turned away 88 requests; `wa-f04-lambda-throttles` now watches for that ([`evals/lambda_logs.json`](evals/lambda_logs.json)).

## The review, run again

I ran the same skill a second time, scoped to the two pillars this change touches, Reliability and Operational Excellence: 91 of 91 best practices, read live, with run 1's folder kept out of its evidence. The **Reliability pillar score went from 1 to 2**, and its key strength now reads: "Proof-path dependency failures degrade predictably: budgeted single-layer retries, classified errors, HELD with code-written replies, tested by fault injection." [`evals/review_diff.py`](evals/review_diff.py) compares the two runs from the skill's own JSON. It counts a row as citing this change only when run 2's evidence points at a line this change wrote, or names something it added.

| Best practice | Run 1 | Run 2 |
|---|---|---|
| REL05-BP01 Graceful degradation | Partially Implemented, Medium | **Implemented** |
| REL06-BP03, REL11-BP06, OPS06-BP01 Alerting and notification | Not Implemented, High | Partially Implemented |
| OPS02-BP01 Key performance indicators | Not Implemented, High | Partially Implemented, Medium |
| OPS01-BP03 dependency telemetry, REL05-BP02 throttling, REL05-BP05 client timeouts | High | Medium |

Run 2's evidence for REL05-BP01 reads: "tools/prove.py:174-187 proof failure->HELD; tools/day.py:66-73 plate pending".

Across all 91 rows: 31 better (17 whose evidence points at lines this change wrote), 5 worse, 1 mixed, 5 reassessed, 49 unchanged ([`review/diff.txt`](review/diff.txt)). The skill is an agent's judgement, so two runs differ on rows outside this change; I claim only the rows whose evidence names the fix.

What run 2 asked for next:

- **Alerting:** a confirmed alarm subscriber and a runbook.
- **REL05-BP06:** a durable store for every record. The held queue is now durable; the demo day is next.
- **Capacity planning (REL07-BP01):** rated High for one pinned instance. That is the trade a single instance implies.

**Done after run 2, from its own list:** held questions on the S3 ledger, the circuit breaker, and explicit timeouts on every model client. Run 2 did not see these; a third run would.

## Research this rests on

1. **The rule.** [7 CFR 226.20](https://www.ecfr.gov/current/title-7/section-226.20), the CACFP meal pattern, and the 2024 final rule that changed the yogurt and cereal sugar limits from October 1, 2025 ([89 FR 31962](https://www.federalregister.gov/d/2024-08098)). Every rule in the policy cites its paragraph in [`reasoning/SOURCES.md`](reasoning/SOURCES.md).
2. **The questions.** 30 rule questions USDA has answered in its CACFP memoranda and Q&As, from [`evals/cases/prove_cases.json`](evals/cases/prove_cases.json).
3. **The proof.** [Amazon Bedrock Automated Reasoning checks](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-automated-reasoning-checks.html), and the [ApplyGuardrail API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ApplyGuardrail.html), whose documented errors became the reason codes.
4. **The resilience pattern.** Well-Architected [REL05-BP01 graceful degradation](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_mitigate_interaction_failure_graceful_degradation.html), [REL05-BP03 control and limit retry calls](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_mitigate_interaction_failure_limit_retries.html) and [REL05-BP05 client timeouts](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_mitigate_interaction_failure_client_timeouts.html), and the Amazon Builders' Library article [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/).
5. **The durable record.** [S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html) in compliance mode, for proof receipts and held questions.
6. **The skill.** [`aws-well-architected-review`](https://github.com/aws/agent-toolkit-for-aws/tree/main/skills/core-skills/aws-well-architected-review) from Agent Toolkit for AWS.
7. **Who it is for.** Home child care providers carry a heavy CACFP paperwork load; the sources are in [`docs/HISTORY.md`](docs/HISTORY.md#references).

## Try it and recount it

**In a browser.** Open <https://dtvxrkiam6.us-east-1.awsapprunner.com/review.html>, type a rule question (or pick one), choose a fault, and press run. You will see October's answer and the held answer side by side. Press *End the outage* to let the proof decide. Every outage on that page is simulated, per visitor, and touches no shared state.

**From the command line, no AWS account needed.** These recount every number on this page from the saved runs:

```bash
git clone https://github.com/usv240/tally-reviewed && cd tally-reviewed
pip install -e ".[dev]"
python -m evals.score --outage     # the before and after tables
python -m evals.review_diff        # run 1 against run 2 of the review
pytest -q                          # 283 tests; no model or AWS calls
```

`tests/test_readme_numbers.py` checks every marked number on this page against the saved results, so this page cannot drift from the measurement.

**The finding, kept as a check.** [`tests/test_outage_replay.py`](tests/test_outage_replay.py) replays the 30 answers October's agent actually gave during the outage through today's code, with the proof throttled. All 30 must come out held, in the code-written words, with the draft unsaid. It runs on every push.

**Re-run the measurements yourself.** This needs AWS credentials with Bedrock access in `us-east-1`:

```bash
git worktree add ../tally-october before-review
python -m evals.outage_eval --design A --fault throttle   # October, the real code
python -m evals.outage_eval --design D --fault throttle   # held
python -m evals.outage_real --n 10                        # the real AccessDenied run
```

**Run the app locally:** `pip install -e ".[dev]"`, then `uvicorn tally.api:app --port 8001`, then open <http://localhost:8001>.

## Repository map

| Path | What is there |
|---|---|
| `review/` | Both review runs as the skill wrote them (account id redacted), the run diff, and the skill's tool calls |
| `src/tally/` | The agent, the proof, the hold, the recheck and the API |
| `evals/` | The outage evaluation, the real-refusal run, the review diff and the saved results |
| `deploy/` | App Runner, Lambda, Secrets Manager, metric filters, and the F04 alarms |
| `reasoning/` | The rulebook, its sources and the Automated Reasoning policy |
| `web/` | The landing page, the outage simulator and the provider app |
| `docs/HISTORY.md` | The October and September write-ups |

## A note on what is public

The review report is marked confidential by the skill, as its default. I published it on purpose, so judges can read exactly what the agent said:

- All data in Tally is synthetic; Rosa's Family Child Care and every child are fictional.
- The AWS account id and the service id are redacted.
- The findings still open are listed above, each with its next step: F01 durable store, F03 sign-in with Amazon Cognito, F09 a dedicated role, F10 a WAF ACL.

The API key path is a demo sandbox; real access control is F03.

**Built with:** Agent Toolkit for AWS, AWS MCP Server, Amazon Bedrock, Bedrock Guardrails Automated Reasoning checks, Strands Agents SDK, AWS App Runner, AWS Lambda, Amazon S3, Amazon CloudWatch, Amazon SNS, AWS KMS, AWS Secrets Manager, Claude Code.

Licence: MIT. See [LICENSE](LICENSE).
