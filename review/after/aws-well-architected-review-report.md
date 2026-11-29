# Well-Architected Review: Tally

> **Classification: CONFIDENTIAL** — This report contains sensitive infrastructure details and unremediated security findings. Restrict distribution to authorized personnel. Do not post to broadly visible channels or ticketing systems without explicit approval.

## Coverage Audit
- Review status: COMPLETE — 91 of 91 in-scope BPs read in full, self-checked and spot-checked
- Run: 20261129T212944Z-r8m2, started 2026-11-29T21:29:44Z — every count in this audit covers this run id only
- Review Integrity: no embedded instructions found
- Review mode: pillar-scoped (units: Reliability, Operational Excellence; 91 of 261 framework BPs)
- Cloud Foundations: not in scope (pillar-scoped review that did not name Cloud Foundations)
- BP pages read: 91 / 91 in scope (pages read in this run's own shards; never rows of an earlier run)
- Unreadable BP pages (page_unreadable): none (cap 5; user-accepted degraded run: no)
- Read proof (agent-checked, not machine-verified): 91 rows with end_index == total_length and truncated false copied from the tool response, and two verbatim quotes (opening and tail) · retrieval_method: mcp_read 91, web_fetch 0
- Read proof unverified (a check still failed after one re-read; the status was judged from the page as read): none
- Spot-check: 10 pages re-read (fixed sample: the first BP of 10 shards, `S01` and 9 evenly spaced ones, up to 5 web_fetch rows and every page_unreadable row; this run had none of either), 10 passed, 0 shards redone; it confirms the sampled quotes are on the page, not every row (agent-checked by the reviewing agent; the sample is fixed by the shard plan and known in advance)
- Framework version source: live AWS Well-Architected Framework table of contents, `https://docs.aws.amazon.com/wellarchitected/latest/framework/toc-contents.json` (index total_length 34791), read 2026-11-29T21:31:00Z with `aws___read_documentation` (manifest retrieval_method `mcp_toc_index`); manifest self-check valid
- Units, Capabilities, Best practices: framework 7 units, 57 capabilities, 261 BPs; in scope 2 units, 20 capabilities, 91 BPs (Reliability 13 / 63, Operational Excellence 7 / 28)
- Status distribution (91): Implemented 1, Partially Implemented 65, Not Implemented 16, Not Applicable 2, Cannot Determine 7
- Evidence scope: the repository (branch main) except `review/`, which holds an earlier review's output and was not read or used as evidence; plus read-only Describe/List/Get calls against the live account in us-east-1 on 2026-11-29. Org-level evidence: none. The user's description of what changed is recorded as [User stated] and was checked against code and account.
- Scratch directory permissions could not be restricted to owner-only on this client; it was created under the per-user temporary directory with the run id in its name.
- Evidence ledger: `C:/Hackathons/Other sites/Let the Agent Review you/tally-reviewed/review/after/aws-well-architected-review-ledger/` — 24 shard files, 91 rows (one per in-scope BP: URL, retrieval_method, read proof, verbatim opening and tail quotes, status, evidence), spot-check.md

## Executive Summary
- **Date**: 2026-11-29
- **Workload**: Tally — a hands-free agent for home child care providers in the USDA CACFP food program, whose prove_answer tool checks rule answers against 7 CFR 226.20 with Amazon Bedrock Guardrails Automated Reasoning checks
- **Business Criticality**: high
- **Lens Applied**: General
- **Packages Analyzed**: the whole repository except `review/` (`src/tally/`, `lambda/`, `deploy/`, `deploy/guardrails/`, `.github/workflows/`, `tests/`, `evals/`, `Dockerfile`, `pyproject.toml`, docs), plus read-only live inspection of App Runner, Lambda, CloudWatch, SNS, CloudFormation, S3, Secrets Manager, ECR, Bedrock and AgentCore in us-east-1
- **Capabilities Assessed**: 20/20 in scope (13 Reliability, 7 Operational Excellence) of 57 in the live framework
- **Findings**: 1 Critical, 8 High, 7 Medium, 1 Low (no review-integrity findings)
- **Overall Maturity**: 2 — scored from the two in-scope workload pillars only: the proof path now degrades well, but every record except the proof receipts lives in one container's memory, the new alarms reach nobody, and deploys, recovery and incident response are manual and undocumented

The user's statement for this run, recorded as [User stated] and then checked: "Since the last review we changed how the build handles AWS dependency failures, added alarms and moved secrets to Secrets Manager." The code and the account bear out all three. Dependency failures on the proof path are handled to the letter of REL05: one retry layer with botocore retries off, classified error codes, full-jitter backoff, an 18 s budget and a HELD state that code (not the model) explains to the provider (`src/tally/prove.py:291-425`, `src/tally/tools/prove.py:174-187`, `src/tally/agents/graph.py:166-181`); a failed plate read keeps the meal and still runs the allergy check (`src/tally/tools/day.py:66-73`); AgentCore Memory and Code Interpreter fall back locally. REL05-BP01 is the one Implemented best practice of the 91. Six CloudWatch alarms and an SSE-KMS SNS topic were deployed as stack `wa-f04-tally-alarms` at 20:44 UTC, EMF metric filters exist, and the two secrets reach the container from Secrets Manager.

What the account shows next to that: the alarm topic's only subscription is still `PendingConfirmation`, so when `wa-f04-proof-held` went to ALARM at 21:24:55 UTC the notification reached nobody (F02). The Critical gap is state: meals, attendance, claims and held questions exist only in one App Runner instance's memory, pinned to Min 1 / Max 1, with no backup and no RPO, and a manual deploy at 21:16 to 21:20 UTC today replaced that instance (F01). No RTO, RPO or availability target exists (F03), production changes are hand-run scripts with no staged rollout or automated rollback (F04), and there are no runbooks or incident playbooks (F05). Tracing is off (F06) and `/api/health` always returns ok (F07).

**Strengths to keep:** budgeted, single-layer, classified retries on the Guardrails call; HELD instead of an unchecked answer; graceful degradation tested in `tests/test_held.py` and by fault injection (`src/tally/demo.py`, `evals/outage_eval.py`, `evals/outage_real.py`); an Object Lock COMPLIANCE ledger for proof receipts; the image pinned by digest on every deploy; secrets required at startup in production (`src/tally/keys.py:48-53`); detective alarms defined as CloudFormation with an encrypted, source-restricted topic.

## Architecture Overview

```plantuml
@startuml Tally
skinparam componentStyle rectangle
actor "Provider (phone/browser)" as P
actor "Sponsor / developer caller" as D
rectangle "AWS account (us-east-1)" {
  rectangle "App Runner service tally (1 instance, Min 1 / Max 1)" as AR {
    component "FastAPI app (uvicorn, 1 worker)\napi.py + service.py (global RLock)" as API
    component "In-memory MemoryStore\n(meals, attendance, claims, proofs, held questions)" as MEM
    component "Strands agents\nDay agent, nightly Graph" as AG
    component "prove_within_budget\n(18 s budget, 3 tries, HELD)" as PRV
    component "limits.py token bucket\n10/min per IP" as RL
  }
  component "Lambda tally-prove-answer\nFunction URL AuthType NONE, concurrency 5" as LAM
  database "S3 tally-proof-ledger\nObject Lock COMPLIANCE 1095 d" as S3
  component "Amazon Bedrock models\n(Sonnet / Haiku, SDK defaults)" as BR
  component "Bedrock Guardrails\nAutomated Reasoning (cross-Region profile)" as GR
  component "AgentCore Memory\n+ Code Interpreter (local fallbacks)" as AC
  component "Secrets Manager\n(2 secrets, RuntimeEnvironmentSecrets)" as SM
  component "CloudWatch Logs (EMF) -> metric filters\n-> 6 alarms -> SNS (KMS)\nemail subscriber PendingConfirmation" as CW
  component "ECR repo tally" as ECR
}
P --> API : HTTPS (public)
D --> API : HTTPS /api/prove, /api/meals
D --> LAM : HTTPS POST
API --> RL
API --> MEM
API --> AG
AG --> BR : model calls
AG --> PRV
PRV --> GR : ApplyGuardrail
PRV --> S3 : receipts (PutObject)
LAM --> GR : ApplyGuardrail
AG --> AC
AR --> SM : secrets at start
AR --> CW : stdout logs + EMF
LAM --> CW : logs + EMF
ECR --> AR : image pinned by digest (manual deploy)
@enduml
```

One public App Runner service (1 vCPU, 2 GB, one instance) runs the FastAPI app, the Strands Day agent and nightly Graph, and an in-memory store that holds every provider record. Rule answers are proved through Amazon Bedrock Guardrails Automated Reasoning on a cross-Region guardrail profile; each proof receipt is written to an S3 bucket with Object Lock in compliance mode. The same proof is exposed as a Lambda Function URL (AWS SAM, reserved concurrency 5). AgentCore Memory and Code Interpreter are optional dependencies with local fallbacks. Telemetry leaves the process as CloudWatch EMF lines on stdout, turned into metrics by four metric filters and watched by six alarms that notify an SSE-KMS SNS topic. Deploys are run by hand from `deploy/*.py`.

## Pillar Scorecard
| Pillar | Score (1-5) | Capabilities Assessed | Key Strength | Key Gap |
| -------- | ------------- | ------------------- | -------------- | --------- |
| Reliability | 2 | 13/13 | Proof-path dependency failures degrade predictably: budgeted single-layer retries, classified errors, HELD with code-written replies, tested by fault injection (REL05-BP01 Implemented) | All records except proof receipts live in one instance's memory with no backup, RPO, RTO or DR plan (F01, F03) |
| Operational Excellence | 2 | 7/7 | Detective alarms, EMF metrics and metric filters now exist as code and are deployed; CI runs tests, evals and secret scanning on every push | Alarms reach no confirmed subscriber; no runbooks, playbooks, escalation path, tracing, dashboard or automated deploy and rollback (F02, F04, F05, F06) |

## Per-Question Assessment
| ID | Capability | Status | Risk | Key Evidence |
| --- | --- | --- | --- | --- |
| REL01 | Manage service quotas and constraints | Partially Implemented | High | I/PI/NI/NA/CD 0/3/1/1/1; worst REL01-BP06 (Not Implemented, High) |
| REL02 | Plan your network topology | Partially Implemented | Medium | 0/1/0/1/0; worst REL02-BP01 (Partially Implemented, Medium) |
| REL03 | Design your workload service architecture | Partially Implemented | High | 0/3/0/0/0; worst REL03-BP01 (High) |
| REL04 | Design interactions in a distributed system to prevent failures | Partially Implemented | Medium | 0/4/0/0/0; worst REL04-BP01 (Medium) |
| REL05 | Design interactions in a distributed system to mitigate or withstand failures | Partially Implemented | Critical | 1/6/0/0/0; worst REL05-BP06 (Critical); REL05-BP01 Implemented |
| REL06 | Monitor workload resources | Partially Implemented | High | 0/6/1/0/0; worst REL06-BP03 (High) |
| REL07 | Design your workload to adapt to changes in demand | Partially Implemented | High | 0/3/0/0/1; worst REL07-BP01 (High) |
| REL08 | Implement change | Partially Implemented | High | 0/5/0/0/0; worst REL08-BP05 (High) |
| REL09 | Back up data | Partially Implemented | Critical | 0/4/1/0/0; worst REL09-BP01 (Critical) |
| REL10 | Use fault isolation to protect your workload | Partially Implemented | Critical | 0/3/0/0/0; worst REL10-BP02 (Critical) |
| REL11 | Design your workload to withstand component failures | Partially Implemented | High | 0/6/1/0/0; worst REL11-BP01 (High) |
| REL12 | Test reliability | Partially Implemented | High | 0/2/2/0/1; worst REL12-BP01 (Not Implemented, High) |
| REL13 | Plan for Disaster Recovery (DR) | Partially Implemented | Critical | 0/1/4/0/0; worst REL13-BP02 (Not Implemented, Critical) |
| OPS01 | Observe from multiple perspectives | Partially Implemented | High | 0/2/1/0/1; worst OPS01-BP04 (Not Implemented, High) |
| OPS02 | Derive essential insights | Partially Implemented | Medium | 0/3/2/0/1; worst OPS02-BP02 (Not Implemented, Medium) |
| OPS03 | Adopt change flow processes with quality gates | Partially Implemented | Medium | 0/4/0/0/1; worst OPS03-BP01 (Medium) |
| OPS04 | Mitigate deployment risks | Partially Implemented | High | 0/2/1/0/0; worst OPS04-BP01 (Not Implemented, High) |
| OPS05 | Establish workload supportability for production | Partially Implemented | High | 0/2/1/0/1; worst OPS05-BP02 (Not Implemented, High) |
| OPS06 | Create an effective event response | Partially Implemented | High | 0/2/1/0/0; worst OPS06-BP03 (Not Implemented, High) |
| OPS07 | Learn and evolve from events | Partially Implemented | Medium | 0/3/0/0/0; worst OPS07-BP01 (Medium) |

## BP Ledger (compact: every in-scope BP)

**Operational Excellence (28)**

| BP ID | Status | Risk |
| --- | --- | --- |
| OPS01-BP01 | Partially Implemented | Medium |
| OPS01-BP02 | Cannot Determine | - |
| OPS01-BP03 | Partially Implemented | Medium |
| OPS01-BP04 | Not Implemented | High |
| OPS02-BP01 | Partially Implemented | Medium |
| OPS02-BP02 | Not Implemented | Medium |
| OPS02-BP03 | Partially Implemented | Medium |
| OPS02-BP04 | Partially Implemented | Medium |
| OPS02-BP05 | Not Implemented | Medium |
| OPS02-BP06 | Cannot Determine | - |
| OPS03-BP01 | Partially Implemented | Medium |
| OPS03-BP02 | Partially Implemented | Medium |
| OPS03-BP03 | Cannot Determine | - |
| OPS03-BP04 | Partially Implemented | Medium |
| OPS03-BP05 | Partially Implemented | Medium |
| OPS04-BP01 | Not Implemented | High |
| OPS04-BP02 | Partially Implemented | High |
| OPS04-BP03 | Partially Implemented | Medium |
| OPS05-BP01 | Partially Implemented | High |
| OPS05-BP02 | Not Implemented | High |
| OPS05-BP03 | Cannot Determine | - |
| OPS05-BP04 | Partially Implemented | High |
| OPS06-BP01 | Partially Implemented | High |
| OPS06-BP02 | Partially Implemented | Medium |
| OPS06-BP03 | Not Implemented | High |
| OPS07-BP01 | Partially Implemented | Medium |
| OPS07-BP02 | Partially Implemented | Medium |
| OPS07-BP03 | Partially Implemented | Medium |

**Reliability (63)**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL01-BP01 | Partially Implemented | High |
| REL01-BP02 | Not Applicable | - |
| REL01-BP03 | Partially Implemented | Medium |
| REL01-BP04 | Partially Implemented | High |
| REL01-BP05 | Cannot Determine | - |
| REL01-BP06 | Not Implemented | High |
| REL02-BP01 | Partially Implemented | Medium |
| REL02-BP02 | Not Applicable | - |
| REL03-BP01 | Partially Implemented | High |
| REL03-BP02 | Partially Implemented | Medium |
| REL03-BP03 | Partially Implemented | Medium |
| REL04-BP01 | Partially Implemented | Medium |
| REL04-BP02 | Partially Implemented | Medium |
| REL04-BP03 | Partially Implemented | Low |
| REL04-BP04 | Partially Implemented | Medium |
| REL05-BP01 | Implemented | - |
| REL05-BP02 | Partially Implemented | Medium |
| REL05-BP03 | Partially Implemented | Medium |
| REL05-BP04 | Partially Implemented | Medium |
| REL05-BP05 | Partially Implemented | Medium |
| REL05-BP06 | Partially Implemented | Critical |
| REL05-BP07 | Partially Implemented | Medium |
| REL06-BP01 | Partially Implemented | Medium |
| REL06-BP02 | Partially Implemented | Medium |
| REL06-BP03 | Partially Implemented | High |
| REL06-BP04 | Partially Implemented | Medium |
| REL06-BP05 | Partially Implemented | Medium |
| REL06-BP06 | Partially Implemented | Medium |
| REL06-BP07 | Not Implemented | Medium |
| REL07-BP01 | Partially Implemented | High |
| REL07-BP02 | Partially Implemented | High |
| REL07-BP03 | Partially Implemented | High |
| REL07-BP04 | Cannot Determine | - |
| REL08-BP01 | Partially Implemented | Medium |
| REL08-BP02 | Partially Implemented | Medium |
| REL08-BP03 | Partially Implemented | Medium |
| REL08-BP04 | Partially Implemented | Medium |
| REL08-BP05 | Partially Implemented | High |
| REL09-BP01 | Partially Implemented | Critical |
| REL09-BP02 | Partially Implemented | Medium |
| REL09-BP03 | Partially Implemented | Critical |
| REL09-BP04 | Not Implemented | Medium |
| REL09-BP05 | Partially Implemented | High |
| REL10-BP01 | Partially Implemented | High |
| REL10-BP02 | Partially Implemented | Critical |
| REL10-BP03 | Partially Implemented | Medium |
| REL11-BP01 | Partially Implemented | High |
| REL11-BP02 | Partially Implemented | High |
| REL11-BP03 | Partially Implemented | High |
| REL11-BP04 | Partially Implemented | Medium |
| REL11-BP05 | Partially Implemented | High |
| REL11-BP06 | Partially Implemented | High |
| REL11-BP07 | Not Implemented | Medium |
| REL12-BP01 | Not Implemented | High |
| REL12-BP02 | Partially Implemented | Medium |
| REL12-BP03 | Not Implemented | High |
| REL12-BP04 | Partially Implemented | Medium |
| REL12-BP05 | Cannot Determine | - |
| REL13-BP01 | Not Implemented | High |
| REL13-BP02 | Not Implemented | Critical |
| REL13-BP03 | Not Implemented | High |
| REL13-BP04 | Not Implemented | Medium |
| REL13-BP05 | Partially Implemented | High |

Evidence ledger: `C:/Hackathons/Other sites/Let the Agent Review you/tally-reviewed/review/after/aws-well-architected-review-ledger/` (24 shard files, `spot-check.md`)

## Critical and High Risk Findings

### F01 — Critical — Reliability — System-of-record data lives only in one App Runner instance's memory, with no backup
- **Description**: Meals, attendance, claims, proofs and held questions are kept in a process-local `MemoryStore`; only proof receipts reach durable storage. To keep that state consistent the service is pinned to one instance, so a restart, a health replacement or a deploy erases every provider record. A deploy replaced the instance today (21:16 to 21:20 UTC).
- **BP text**: REL05-BP06 desired outcome: "Your components hold no session or user data locally between requests, so any node can serve any request." Anti-pattern matched: "Applications store session data on the local disk or in the memory of the node that handled the first request."
- **Evidence**: `src/tally/store.py:34-46`; `deploy/apprunner.py:61-79` (MinSize 1, MaxSize 1); [Verified live] auto scaling `tally-single` Min 1 / Max 1, no AWS Backup plan, ledger bucket not replicated.
- **Impact**: Impact Severe, Likelihood High: a claim record that disappears at the next deploy is lost reimbursement and lost audit evidence.
- **Recommendation**: Move the store to a durable, multi-AZ data store (for example Amazon DynamoDB with point-in-time recovery), define an RPO for it, then raise MaxSize above 1 and test replacing an instance mid-session.
- **Effort**: High · **AWS services**: Amazon DynamoDB, AWS Backup, AWS App Runner
- **BPs**: REL05-BP06, REL09-BP01, REL09-BP03, REL10-BP02, REL13-BP02 (Critical); REL10-BP01, REL11-BP02, REL11-BP03, REL11-BP05, REL03-BP01 (High); REL11-BP04 (Medium)

### F02 — High — Operational Excellence / Reliability — The new alarms notify nobody
- **Description**: The six `wa-f04-*` alarms are deployed and working, but the SSE-KMS topic they notify has one email subscription and it is `PendingConfirmation`. `wa-f04-proof-held` went OK to ALARM at 21:24:55 UTC and its SNS action ran with no confirmed recipient. There is no second channel, no escalation tier and no runbook link in any alarm description.
- **BP text**: REL06-BP03 desired outcome: "When an alarm threshold is breached, the appropriate personnel and systems are notified promptly." OPS06-BP03: "Your escalation paths move incidents to the right people quickly, with no confusion about who to involve next."
- **Evidence**: [Verified live] SNS `wa-f04-tally-alarms` SubscriptionsConfirmed 0, SubscriptionsPending 1; alarm history 21:24:55 action executed; `deploy/guardrails/f04-alarms.yaml:121-126` single email endpoint; `deploy/guardrails/README.md:77` PlateUnread and AgentCore fallbacks unalarmed.
- **Impact**: Impact Moderate, Likelihood High: a Guardrails or ledger outage is detected and then heard by no one.
- **Recommendation**: Confirm the subscription today, add a second channel (chat or SMS paging), name a backup responder and an escalation tier, and put a runbook link in each alarm description.
- **Effort**: Low · **AWS services**: Amazon SNS, Amazon CloudWatch, AWS Chatbot / AWS Systems Manager Incident Manager
- **BPs**: REL06-BP03, REL11-BP06, OPS06-BP01, OPS06-BP03, REL11-BP01 (all High)

### F03 — High — Reliability — No RTO, RPO, availability target or tested recovery
- **Description**: Nothing in the repository or the user's statement sets a recovery time, a recovery point, an SLO or an availability target for a workload declared high criticality, so neither the single-instance design nor its recovery has a target to meet or a test to pass. Recovery is App Runner replacement plus a hand-run deploy script.
- **BP text**: REL13-BP01 desired outcome: "Every workload has an assigned RTO and RPO derived from business impact and technical constraints." Anti-pattern matched: "Teams set no recovery objectives, or pick arbitrary values with no link to business impact."
- **Evidence**: [Not observed] no RTO/RPO/SLO in README.md, TECHNICAL_DESIGN.md or deploy docs; `TECHNICAL_DESIGN.md:240` plans a status page and CDK stacks that do not exist; [Verified live] one Region, no Backup plan, no AWS Config recorder.
- **Impact**: Impact Severe, Likelihood Medium: an outage lasts as long as a person takes to notice and redeploy, with an unknown data loss.
- **Recommendation**: Agree RTO and RPO with the sponsor-facing owner, pick a recovery strategy that meets them (Multi-AZ backup and restore is likely enough), and run a timed restore test each quarter.
- **Effort**: Medium · **AWS services**: AWS Backup, AWS Resilience Hub
- **BPs**: REL13-BP01, REL13-BP03, REL13-BP05 (High); REL11-BP07, REL13-BP04, REL09-BP04 (Medium)

### F04 — High — Operational Excellence / Reliability — Production changes are hand-run scripts with no staged rollout or automated rollback
- **Description**: CI tests every push but has no build or deploy stage. App Runner auto-deploy is off and every release is `python -m deploy.apprunner`, which replaces the only instance at once behind a health check that cannot fail. IAM roles, secrets and metric filters are also changed by scripts outside CloudFormation.
- **BP text**: OPS04-BP01 anti-pattern matched: "Teams deploy a change to all of production at once, so a defect reaches every customer at the same time." REL08-BP05 anti-pattern matched: "Teams make manual changes to production."
- **Evidence**: `.github/workflows/ci.yml` (no deploy job); `deploy/apprunner.py:110` `AutoDeploymentsEnabled False`, `:133-151` manual update and start_deployment; `deploy/roles.py`, `deploy/secrets.py`, `deploy/metric_filters.py`; [Verified live] manual UPDATE_SERVICE 2026-11-29 21:16.
- **Impact**: Impact Moderate, Likelihood High: a bad build reaches every user, and reverting it is another manual run.
- **Recommendation**: Add a pipeline stage that builds the image, deploys only when tests pass, and rolls back to the previous digest automatically when the 5xx or latency alarm fires; move App Runner, IAM and metric filters into IaC.
- **Effort**: High · **AWS services**: AWS CodePipeline, AWS CodeBuild, AWS CloudFormation or AWS CDK
- **BPs**: OPS04-BP01, OPS04-BP02, REL08-BP05, REL07-BP01 (High); OPS03-BP01, OPS03-BP02, OPS03-BP04, REL08-BP02, REL08-BP04 (Medium)

### F05 — High — Operational Excellence — No runbooks, incident playbooks or readiness review for a production service
- **Description**: The only written procedure is the deploy, test and rollback steps for the alarm stack. There is no runbook for the app deploy, secret rotation or a restart, no playbook for a ProofHeld or ReceiptUnfiled alarm, and the one incident (24 October) is an informal README section with no tracked actions.
- **BP text**: OPS05-BP04 anti-pattern matched: "Workloads launch without the required operational procedures in place." REL12-BP01 anti-pattern matched: "Investigation depends on tribal knowledge held by a few experienced engineers."
- **Evidence**: `deploy/guardrails/README.md:53-69` (alarm stack only); `README.md:39-55` incident write-up; [Verified live] `TALLY_ENV=production`, wa-f04-proof-held in ALARM with no playbook.
- **Impact**: Impact Moderate, Likelihood High: the responder for a live alarm has no procedure, and only the author can recover the service.
- **Recommendation**: Write one runbook per standard activity (deploy, rollback, secret rotation, restart) and one playbook per alarm, link them from the alarm descriptions, and review them in a short readiness checklist before each release.
- **Effort**: Medium · **AWS services**: AWS Systems Manager Automation, AWS Systems Manager OpsCenter
- **BPs**: OPS05-BP01, OPS05-BP02, OPS05-BP04, REL12-BP01 (High); REL08-BP01, REL05-BP07, REL06-BP04, OPS06-BP02, OPS07-BP01, OPS07-BP03, REL12-BP02 (Medium)

### F06 — High — Operational Excellence — Distributed tracing is off in production
- **Description**: Strands emits OpenTelemetry spans, but `observability.setup()` turns export on only when `OTEL_EXPORTER_OTLP_ENDPOINT` or `TALLY_TRACE_CONSOLE` is set, and the deploy script sets neither. App Runner has no X-Ray observability configuration and the Lambda runs with tracing PassThrough, so a slow Bedrock or Guardrails call cannot be located.
- **BP text**: OPS01-BP04 desired outcome: "You can locate the exact service and operation where latency or errors originate." REL06-BP07 anti-pattern matched: "Teams treat tracing as optional instrumentation and add it only after an incident exposes the gap."
- **Evidence**: `src/tally/observability.py:42-81`; `deploy/apprunner.py:47-50`; [Verified live] only `DefaultConfiguration` observability config, not attached; Lambda TracingConfig PassThrough.
- **Impact**: Impact Moderate, Likelihood High: the p95 latency alarm can fire with no way to say which dependency caused it.
- **Recommendation**: Attach an App Runner observability configuration with X-Ray tracing, set the OTLP endpoint in the service environment, enable Lambda active tracing, and turn on CloudWatch Transaction Search.
- **Effort**: Low · **AWS services**: AWS X-Ray, Amazon CloudWatch Application Signals, AWS Distro for OpenTelemetry
- **BPs**: OPS01-BP04 (High); REL06-BP07, OPS02-BP05 (Medium)

### F07 — High — Reliability — /api/health is a liveness check that always returns ok
- **Description**: The App Runner health check calls `/api/health`, which returns `ok: true` whatever the state of Bedrock, the guardrail, the ledger or AgentCore. There is no synthetic canary on the public endpoints, so impairment is detected only by real traffic and the new alarms.
- **BP text**: REL07-BP02 anti-pattern matched: "Health checks confirm only that a process is running, not that it can serve requests correctly." REL06-BP01 anti-pattern matched: "Teams depend on production traffic and simple health checks to judge workload state."
- **Evidence**: `src/tally/api.py:85-93`; `deploy/apprunner.py:158-159`; [Verified live] health check HTTP `/api/health`, no CloudWatch Synthetics canary.
- **Impact**: Impact Severe, Likelihood Medium: a service that cannot prove or read plates stays "healthy" and is never replaced or reported.
- **Recommendation**: Keep `/api/health` shallow for App Runner, add a separate dependency-aware readiness endpoint, and run a CloudWatch Synthetics canary against `/api/prove` and the Lambda URL with an alarm on it.
- **Effort**: Low · **AWS services**: Amazon CloudWatch Synthetics, AWS App Runner
- **BPs**: REL07-BP02 (High); REL06-BP01 (Medium)

### F08 — High — Reliability — Capacity is fixed at its limits with no quota headroom or load test
- **Description**: App Runner is fixed at one instance and the public Lambda at reserved concurrency 5, which was exhausted on 2026-11-24 (88 throttles). No alarm compares usage with a quota before it is reached, no performance target exists, and no load test has found the first component to fail.
- **BP text**: REL01-BP06 anti-pattern matched: "Teams set quotas to current needs and leave no room for a failover." REL01-BP04 anti-pattern matched: "Teams set no monitoring for quota thresholds and discover exhaustion only when an operation fails."
- **Evidence**: `lambda/template.yaml:27-32`; `deploy/apprunner.py:61-79`; [Verified live] Lambda Throttles 88 on 2026-11-24; alarms fire only after throttling.
- **Impact**: Impact Moderate, Likelihood High: a burst of sponsor traffic is refused with no warning beforehand.
- **Recommendation**: Set a target load, load test the Lambda URL and App Runner to find their limits, size concurrency and the Bedrock and Guardrails quotas with headroom, and alarm on usage at 70 to 80 percent of each quota.
- **Effort**: Medium · **AWS services**: Service Quotas, Amazon CloudWatch, AWS Lambda
- **BPs**: REL01-BP06, REL01-BP04, REL01-BP01, REL07-BP03, REL12-BP03 (High); REL01-BP03 (Medium)

### F14 — High — Reliability — The proof ledger, the only durable store, is not isolated or audited
- **Description**: The Object Lock COMPLIANCE ledger protects receipts against deletion, but it sits in the same account and Region as the service, has no replication, uses SSE-S3 rather than a customer managed key, and no CloudTrail trail records who reads it.
- **BP text**: REL09-BP05 desired outcome: "Every critical data source has at least one recovery path whose backup data is protected by service-enforced deletion controls." REL09-BP02: "Access to backups and restoration tooling is separated from access to the production data itself."
- **Evidence**: [Verified live] bucket versioning Enabled, Object Lock COMPLIANCE 1095 days, SSE AES256, no replication, no lifecycle; no CloudTrail trail; `deploy/ledger.py:29-47`.
- **Impact**: Impact Severe, Likelihood Low: a Regional or account-level event leaves the three-year audit evidence unreachable.
- **Recommendation**: Replicate the ledger to a bucket in a separate account with its own Object Lock, encrypt with a customer managed KMS key, and enable a CloudTrail trail with S3 data events for the bucket.
- **Effort**: Medium · **AWS services**: Amazon S3 Replication, AWS KMS, AWS CloudTrail
- **BPs**: REL09-BP05 (High); REL09-BP02 (Medium)

## Medium Risk Findings

- **F09 — Reliability — Bedrock model and AgentCore calls run on SDK default timeouts and retries, under one global lock.** Impact Moderate, Likelihood Medium. The Guardrails client is tuned, but `BedrockModel(...)` gets no client config (`src/tally/agents/models.py:17-28`), AgentCore clients use defaults (`src/tally/agentcore/memory.py:61-67`), and `service.py:165-186` holds one RLock across whole agent runs and `/api/prove`. REL05-BP05: "Your service dependency calls have explicit connection and request timeouts based on measured, normal completion times." Pass a botocore Config with measured timeouts and one retry layer; release the lock around model calls as recheck already does. BPs: REL05-BP03, REL05-BP05, REL05-BP04, REL04-BP01, REL04-BP02, REL03-BP02, REL10-BP03.
- **F10 — Reliability — Rate limits cover only the solver routes.** Impact Moderate, Likelihood Medium. `limits.py` guards `/api/prove`, recheck and the demo outage routes, but `/api/ask` and `/api/step` (Bedrock, global lock) and the Function URL (AuthType NONE) have no per-caller limit, and there is no WAF (`src/tally/limits.py:12-13`). REL05-BP02 anti-pattern matched: "Rate limiting on a per-IP-address basis is missing." Apply the limiter to every Bedrock-backed route and put a WAF rate-based rule in front of the service. BPs: REL05-BP02, REL02-BP01.
- **F11 — Operational Excellence — KPIs without targets, no dashboard, no proven review cadence, logs kept forever.** Impact Moderate, Likelihood Medium. EMF metrics and filters exist, but no KPI has a target or owner, no Tally dashboard exists, the monthly review (`deploy/guardrails/README.md:74`) has no record of running, and every log group has no retention. OPS02-BP04 anti-pattern matched: "Every log group is retained indefinitely in full-price storage regardless of how it is used." Define two or three KPIs with targets, build one dashboard, set retention, log the monthly review. BPs: OPS02-BP01, OPS02-BP02, OPS02-BP03, OPS02-BP04, REL06-BP02, REL06-BP05, REL06-BP06, OPS07-BP02.
- **F12 — Operational Excellence — Telemetry covers the proof path but not model calls or AgentCore fallbacks.** Impact Moderate, Likelihood Medium. ProofHeld, ProofChecked and ReceiptUnfiled are metered (`src/tally/observability.py:95-111`); Bedrock model latency and errors and AgentCore `local_fallback` events are not, and PlateUnread has a filter but no alarm. OPS01-BP03: "You know the health, latency, and error rates of every dependency your workload relies on, internal and external." Emit per-dependency latency and error metrics and alarm on PlateUnread and fallbacks. BPs: OPS01-BP01, OPS01-BP03.
- **F13 — Operational Excellence — Unpinned dependencies, ECR scanning off, mutable tags.** Impact Moderate, Likelihood Medium. `pyproject.toml:8-24` leaves boto3, fastapi and uvicorn unpinned with no lock file, so each manual image build can resolve versions CI never tested; [Verified live] ECR scan on push off, tags MUTABLE, no lifecycle policy. OPS04-BP03 anti-pattern matched: "Teams accept every vendor update automatically, with no validation or staged rollout." Commit a lock file, build from it in CI, and enable ECR enhanced scanning. BPs: OPS04-BP03, OPS03-BP05.
- **F15 — Reliability — Fault-injection tests are not part of deployment or run on a cadence.** Impact Moderate, Likelihood Medium. `src/tally/demo.py`, `evals/outage_eval.py` and `evals/outage_real.py` inject real dependency faults, and `tests/test_held.py` runs in CI, but the outage evals are not in `ci.yml`, run under no load, and have no steady-state hypothesis or schedule. REL12-BP04 anti-pattern matched: "Experiments never run under real-world conditions or expected load." Run the outage eval in the pipeline and an AWS FIS experiment on a schedule. BPs: REL08-BP03, REL12-BP04.
- **F16 — Reliability — Untyped API bodies; a retried /api/prove creates a second locked receipt.** Impact Moderate, Likelihood Medium. Request bodies are `body: dict` (`src/tally/api.py:210,315,341`) and each `/api/prove` call is a new turn and a new proof id with an undeletable S3 receipt (`src/tally/tools/prove.py:57,67`; `service.py:183`). REL03-BP03 anti-pattern matched: "Teams create APIs without strongly typed schemas, so bindings cannot be generated and payloads cannot be validated programmatically." Add Pydantic request models and an idempotency key. BPs: REL03-BP03, REL04-BP04.

## Low Risk Findings
| ID | Pillar | Title | Recommendation |
| --- | --- | --- | --- |
| F17 | Reliability | Each request during an outage adds a recheck call to the failing dependency (REL04-BP03; `src/tally/service.py:102-114`) | Rate-limit rechecks globally (for example one per 30 s while the last recheck failed) so outage load stays flat |

## Cross-Pillar Trade-offs
1. **Durability against simplicity and cost (F01 with F08 and F09).** REL05-BP06 ("Your components hold no session or user data locally between requests, so any node can serve any request.") and REL07-BP03 (anti-pattern "Teams provision a fixed number of resources and treat elastic capacity as static.") both point to moving state out of the container. That adds a data store, its cost and a network call per request, which works against the Performance pillar's simplicity and the Cost pillar's spend. Resolution: an on-demand DynamoDB table costs little at this traffic and is the precondition for every other reliability fix (MaxSize above 1, safe deploys, restore tests).
2. **Short proof budgets against answer coverage (F09 and REL05-BP01).** The 18 s budget and three-try cap fail fast, which REL05-BP04 asks for ("Your services fail fast under resource contention, timeouts, or grey failures, so the system recovers sooner."), at the cost of holding more answers during a slow Bedrock minute. The HELD path makes that trade explicit and safe; extend the same measured-timeout treatment to model calls rather than lengthening budgets.
3. **Open demo endpoints against throttling and cost (F10 with F08).** The public Function URL (AuthType NONE) and unauthenticated demo routes are a deliberate product choice for judges and sponsors, but REL05-BP02's outcome ("Your workload continues normal processing of its supported request volume during sudden or sustained spikes.") and the 88 throttles of 2026-11-24 show the cap is already being hit. Resolution: keep the endpoints open, but put per-caller limits and a WAF rate rule in front of them so one caller cannot exhaust the shared capacity.

## Prioritize Improvements — Eisenhower Matrix

Not all findings should be addressed at once. Focus on a selected number of issues that make the most business impact and are easiest to implement. Then iterate.

Classify each finding by **importance** (business value) and **effort** (time, complexity, headcount):

        HIGH IMPORTANCE
             │
   ┌─────────┼─────────┐
   │  DO     │  PLAN   │
   │  FIRST  │         │
   │         │         │
───┼─────────┼─────────┼───
   │         │         │
   │DELEGATE │  DEFER  │
   │         │         │
   └─────────┼─────────┘
             │
        LOW IMPORTANCE
   LOW EFFORT    HIGH EFFORT

| Quadrant | Action | Findings |
| ---------- | -------- | ---------- |
| **Do First** (High Importance, Low Effort) | Implement immediately | F02, F06, F07, F09 |
| **Plan** (High Importance, High Effort) | Schedule in roadmap, break into phases | F01, F03, F04, F05, F08, F14 |
| **Delegate** (Low Importance, Low Effort) | Batch together, assign to available team member | F10, F11, F12, F13, F17 |
| **Defer** (Low Importance, High Effort) | Revisit in next iteration | F15, F16 |

### Solution Characteristics
- **F02**: SMART goal: by 2026-12-01, the wa-f04 topic has at least two confirmed subscribers on two channels, verified with `set-alarm-state` on one alarm. Owner: developer on call. Simple: confirm and add a subscription. Two-way door: subscribers can be changed at any time.
- **F06**: SMART goal: by 2026-12-04, 100 percent of `/api/prove` and `/api/ask` requests produce an X-Ray trace with Bedrock and Guardrails spans. Owner: app developer. Pattern: App Runner observability configuration plus Strands OTLP export.
- **F07**: SMART goal: by 2026-12-06, a Synthetics canary calls `/api/prove` and the Lambda URL every 5 minutes with an alarm on two consecutive failures. Owner: app developer.
- **F09**: SMART goal: by 2026-12-06, every Bedrock and AgentCore client has explicit connect and read timeouts from measured p99 and one retry layer, with a fault test per client. Owner: app developer.
- **F01**: SMART goal: by 2026-12-31, no provider record is lost across a deploy (tested by deploying mid-day), with an RPO of at most 5 minutes from point-in-time recovery. Owner: app developer with sponsor-facing owner. Two-way door: introduce the store behind the existing `MemoryStore` interface.
- **F03, F04, F05, F08, F14**: each gets an owner and a dated milestone in the plan below; prefer the simplest pattern (backup and restore, a single pipeline, one runbook per alarm) that meets the RTO and RPO once they are agreed.

## Prioritized Remediation Plan

### Quick Wins (< 1 week) — "Do First" quadrant
| Finding | Action | SMART Goal | Owner Suggestion | Effort |
| --------- | -------- | ----------- | ----------------- | -------- |
| F02 | Confirm the email subscription, add a chat or SMS channel and a backup responder, link runbooks in alarm descriptions | Two confirmed subscribers by 2026-12-01, verified by a test alarm | Developer on call | Low |
| F06 | Attach App Runner X-Ray observability, set the OTLP endpoint, enable Lambda active tracing | Traces for all prove and ask requests by 2026-12-04 | App developer | Low |
| F07 | Add a dependency-aware readiness endpoint and a Synthetics canary on `/api/prove` and the Lambda URL | Canary every 5 minutes with an alarm by 2026-12-06 | App developer | Low |
| F09 | Pass botocore Config with measured timeouts to BedrockModel and AgentCore clients; release the lock around model calls | All clients configured and fault-tested by 2026-12-06 | App developer | Low |

### Foundation (1-4 weeks) — "Plan" quadrant
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F03 | Agree RTO, RPO and an availability target; choose a recovery strategy | 1. Business impact session 2. Record objectives 3. First timed restore test | Medium | Sponsor-facing owner |
| F04 | Build a pipeline: image build, test gate, deploy, alarm-triggered rollback to the previous digest; App Runner, IAM, metric filters into IaC | 1. Build and test stage 2. Deploy stage with rollback 3. IaC for remaining scripts | High | F02 (alarms must reach someone) |
| F05 | Runbooks for deploy, rollback, secret rotation, restart; playbooks for each wa-f04 alarm; a readiness checklist | 1. Playbooks for ProofHeld and ReceiptUnfiled 2. Runbooks 3. Readiness checklist per release | Medium | F02 |
| F08 | Set a target load, load test, resize Lambda concurrency and quotas with headroom, alarm on quota usage | 1. Target and load test 2. Resize 3. Quota alarms | Medium | F03 (targets) |

### Strategic (1-3 months) — "Plan" quadrant (complex)
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F01 | Move provider records to a durable multi-AZ store with point-in-time recovery, then scale App Runner above one instance | 1. Store behind the MemoryStore interface 2. Backups and PITR 3. MaxSize 2+ and an instance-replacement test | High | F03 (RPO), F04 (safe deploys) |
| F14 | Replicate the ledger to a separate account with its own Object Lock, customer managed KMS key, CloudTrail S3 data events | 1. CloudTrail trail 2. KMS key 3. Cross-account replication | Medium | None |

### Delegate (batch & assign) — "Delegate" quadrant
| Finding | Action | Owner Suggestion | Effort |
| --------- | -------- | ----------------- | -------- |
| F10 | Apply the per-IP limiter to all Bedrock-backed routes; add a WAF rate rule | App developer | Low |
| F11 | Two or three KPIs with targets, one dashboard, log retention, a logged monthly review | Developer on call | Low |
| F12 | Per-dependency latency and error metrics; alarms on PlateUnread and AgentCore fallbacks | App developer | Low |
| F13 | Commit a lock file, build from it, enable ECR enhanced scanning and a lifecycle policy | App developer | Low |
| F17 | Global recheck rate limit while the last recheck failed | App developer | Low |

### Deferred — Revisit Next Iteration
- **F15** (resilience tests in the pipeline, scheduled FIS experiments): valuable once F04's pipeline exists; until then the outage evals can be run by hand before each release.
- **F16** (typed request models, idempotency keys): the duplicate-receipt risk is low at current traffic; revisit when sponsor integrations go beyond the demo.

## Next Steps
1. Confirm the `wa-f04-tally-alarms` email subscription and add a second channel and responder (F02).
2. Turn on tracing: App Runner X-Ray observability, the OTLP endpoint, Lambda active tracing (F06).
3. Add a Synthetics canary on `/api/prove` and the Lambda URL with an alarm (F07).
4. Give every Bedrock and AgentCore client measured timeouts and one retry layer, and stop holding the service lock across model calls (F09).
5. Book the RTO and RPO session with the sponsor-facing owner, the first step to F01 and F03.
