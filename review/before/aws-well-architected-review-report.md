# Well-Architected Review: Tally

> **Classification: CONFIDENTIAL** — This report contains sensitive infrastructure details and unremediated security findings. Restrict distribution to authorized personnel. Do not post to broadly visible channels or ticketing systems without explicit approval.

## Coverage Audit
- Review status: COMPLETE — 261 of 261 in-scope BPs read in full, self-checked and spot-checked
- Run: 20261129T172244Z-t7q2, started 2026-11-29T17:22:44Z; continued in the same session after worker connections dropped (ECONNREFUSED) following shard S01, from shard S02 onward; no shard was read twice — every count in this audit covers this run id only
- Review Integrity: no embedded instructions found
- Review mode: full (261 BPs)
- Cloud Foundations: in scope (45 BPs; reported as its own scorecard row, excluded from the overall maturity score)
- BP pages read: 261 / 261 in scope (pages read in this run's own shards; never rows of an earlier run)
- Unreadable BP pages (page_unreadable): none (cap 14; user-accepted degraded run: no)
- Read proof (agent-checked, not machine-verified): 261 rows with end_index == total_length and truncated false copied from the tool response, and two verbatim quotes (opening and tail) · retrieval_method: mcp_read 261, web_fetch 0
- Read proof unverified (a check still failed after one re-read; the status was judged from the page as read): none
- Spot-check: 10 pages re-read (fixed sample: the first BP of 10 shards, `S01` and 9 evenly spaced ones: S01 S14 S21 S28 S35 S42 S49 S56 S63 S69; no web_fetch or page_unreadable rows existed), 10 passed, 0 shards redone; it confirms the sampled quotes are on the page, not every row (agent-checked by the reviewing agent; the sample is fixed by the shard plan and known in advance)
- Framework version source: live AWS Well-Architected Framework index `https://docs.aws.amazon.com/wellarchitected/latest/framework/toc-contents.json` (index_total_length 34791), retrieved 2026-11-29T17:24:00Z, retrieval_method mcp_toc_index (AWS MCP `aws___read_documentation`); skill loaded through AWS MCP `retrieve_skill` (aws-well-architected-review, SKILL.md plus every referenced file)
- Units 7 (Cloud Foundations + 6 workload pillars) · Capabilities 57 · Best practices 261 (OPS 28, SEC 52, REL 63, PERF 26, COST 33, SUS 14, FND 45)
- Status distribution: Implemented 4 · Partially Implemented 124 · Not Implemented 70 · Not Applicable 7 · Cannot Determine 56
- Evidence sources: repository code/IaC read-only; live account <account> us-east-1 inspected read-only (App Runner, Lambda, S3, CloudWatch, Logs, CloudTrail, GuardDuty, Config, Security Hub, Access Analyzer, Budgets, Bedrock guardrail, AgentCore memory, ECR, WAFv2, CloudFormation, IAM list calls only); no resource was changed. Org-level evidence: account-level only (not in an AWS Organization), no management or audit account access
- Evidence ledger: `C:\Hackathons\Other sites\Let the Agent Review you\tally-reviewed\aws-well-architected-review-ledger\` — 69 shard files, 261 rows (one per in-scope BP: URL, retrieval_method, read proof, verbatim opening and tail quotes, status, evidence), spot-check.md, index.md

## Executive Summary
- **Date**: 2026-11-29
- **Workload**: Tally — hands-free agent for home child care providers in the USDA CACFP (plate photo to meal record, one-sentence attendance, meal-pattern and allergy checks, monthly claim; `prove_answer` checks rule answers against 7 CFR 226.20 with Amazon Bedrock Guardrails Automated Reasoning before the provider hears them)
- **Business Criticality**: high (children's allergy data; federal reimbursement money)
- **Lens Applied**: General (no lens requested; the live lens catalog was not consulted because the user asked for the core framework only)
- **Packages Analyzed**: whole repository — `src/tally`, `lambda` (SAM), `deploy`, `web`, `evals`, `tests`, `rules`, `reasoning`, `.github/workflows`, `Dockerfile`, `pyproject.toml`, docs; plus the live account (read-only)
- **Capabilities Assessed**: 57/57 (every BP page of the live framework read: 261/261)
- **Findings**: 3 Critical, 10 High, 9 Medium, 3 Low (no review-integrity findings; 3 cross-pillar conflicts)
- **Overall Maturity**: 2 — a carefully engineered prototype (honest fallbacks, scoped Lambda IAM, Object Lock ledger, evals in CI) running as production on demo foundations: all records in one container's memory, hardcoded secrets, no user authentication, and no alarms (scored from the six workload pillars only; Cloud Foundations is not included)

The user's concern was where the build is weakest, especially when an AWS dependency fails. The review's answer, from the ledger rows: the weakest point is state, not a dependency. Every child, allergy, meal and claim record lives in `MemoryStore` inside one App Runner container (`src/tally/store.py:33-45`), so a restart, deploy or scale-out (live auto scaling allows up to 25 instances) loses or splits it (F01). When Bedrock fails, the paths differ: the AgentCore Code Interpreter and Memory paths fall back locally and say so (`agentcore/code.py:186-204`, `agentcore/memory.py:176-192`); a proof failure becomes verdict SKIPPED and the agent is told to answer and say it is unchecked (`tools/prove.py:153-170`); but a Bedrock vision failure is unhandled and fails `/api/meals` with HTTP 500 (`tools/day.py:66`), and all Bedrock clients use SDK-default timeouts behind one global lock (F05). None of these failures raises an alarm: the account has 34 CloudWatch alarms and none covers Tally (F04).

Strengths: AWS access uses role-based temporary credentials; the Lambda's IAM policy is scoped to one guardrail and one policy (`lambda/template.yaml:43-58`); the instance role's `InvokeModel` is scoped to listed models (`deploy/roles.py:66-80`); the proof ledger is S3 Object Lock COMPLIANCE for 3 years with public access blocked (verified live); images deploy by digest; CI runs lint, tests, refusal and baseline evals and an accessibility audit on every push; and the code reports degraded modes honestly instead of claiming success (`src/tally/prove.py:159-161`).

## Architecture Overview
```plantuml
@startuml Tally
title Tally - as built and deployed (us-east-1)
actor "Provider / judge\n(browser)" as user
actor "Other agents\n(any caller)" as ext
rectangle "Public internet (no WAF, no CloudFront)" {
  node "AWS App Runner service 'tally'\n1 vCPU / 2 GB, DefaultConfiguration autoscaling (min 1, max 25)\npublic ingress, health /api/health" as ar {
    component "uvicorn + FastAPI (api.py)\n1 worker, CORS *\noptional demo API key" as api
    component "DemoService (service.py)\nglobal RLock" as svc
    database "MemoryStore (store.py)\nchildren, allergies, meals,\nclaims, proofs, trace\n(in-process only)" as mem
    component "Strands agents (agents/*)\nPlate, Day, nightly Graph" as agents
    component "prove_answer tool\n(tools/prove.py)" as tool
  }
  node "AWS Lambda tally-prove-answer\nFunction URL AuthType NONE, CORS *\nreserved concurrency 5" as lam
}
cloud "Amazon Bedrock (us. cross-Region profiles)" {
  component "Claude Sonnet 4.6 / Haiku 4.5\n(InvokeModel)" as llm
  component "Guardrail + Automated Reasoning policy\n(ApplyGuardrail, us.guardrail.v1:0)" as ar_check
}
cloud "Amazon Bedrock AgentCore" {
  component "Memory (tally_rosa)" as acm
  component "Code Interpreter (claim kernel)" as aci
}
database "S3 tally-proof-ledger\nObject Lock COMPLIANCE 3y, SSE-S3" as s3
node "ECR repo 'tally'" as ecr
node "GitHub Actions CI\n(tests, lint, evals, a11y; no deploy)" as ci
actor "Developer laptop\n(deploy/*.py, sam deploy)" as dev
user --> api : HTTPS
ext --> lam : HTTPS POST
api --> svc
svc --> mem
svc --> agents
agents --> llm : vision / reasoning (no fallback)
agents --> tool
tool --> ar_check : ApplyGuardrail\n(exception -> SKIPPED)
tool --> s3 : PutObject (failure -> filed false)
lam --> ar_check : ApplyGuardrail (exception unhandled)
agents --> acm : events (failure -> local)
agents --> aci : claim kernel (failure -> local kernel)
dev --> ecr : docker push
dev --> ar : boto3 update_service
dev --> lam : sam deploy
ar --> ecr : pull by digest
@enduml
```
One App Runner container (FastAPI + Strands agents, single uvicorn worker) serves the web app and API and holds all state in memory. It calls Amazon Bedrock for plate vision and reasoning, Bedrock Guardrails Automated Reasoning for `prove_answer`, AgentCore Code Interpreter for the claim kernel and AgentCore Memory for answered questions, and writes each proof receipt to an Object Lock S3 bucket. A separate SAM-deployed Lambda exposes `prove_answer` to other agents through a public Function URL. Deploys are hand-run Python/boto3 and `sam deploy` from a developer machine; GitHub Actions only tests.

## Pillar Scorecard
| Pillar | Score (1-5) | Capabilities Assessed | Key Strength | Key Gap |
| -------- | ------------- | ------------------- | -------------- | --------- |
| Operational excellence | 2 | 7/7 | CI runs lint, tests, refusal/baseline evals and an a11y audit on every push | No alarms, no exported telemetry, hand-run deploys with no rollback (F04, F06) |
| Security | 2 | 11/11 | Role-based temporary AWS credentials; Lambda IAM scoped to one guardrail and policy; TLS endpoints | Hardcoded signing secret and default API key; no user authentication; public no-auth Function URL (F02, F03) |
| Reliability | 1 | 13/13 | AgentCore paths fall back locally and report it; proof failure never reported as verified | All records in one container's memory, no backup, RTO/RPO or DR; Bedrock vision is an untimed hard dependency (F01, F05) |
| Performance efficiency | 2 | 5/5 | Managed serverless compute (App Runner, Lambda); offline latency measured in evals | Stateful container cannot scale out safely; no production latency KPIs or alerts (F01, F04) |
| Cost optimization | 2 | 10/10 | Managed services, reserved concurrency 5 caps Function URL spend | No Tally-scoped budget, tags or lifecycle tracking in a shared account (F13, F22) |
| Sustainability | 3 | 4/4 | Right-sized model per task (Haiku for fast paths), serverless proof Lambda | Default scaling and capacity with no utilization view (F18, F23) |
| Cloud Foundations (not in overall maturity) | 1 | 7/7 | Workload and machine identities use roles, no IAM users in the workload path (FND02-BP10 Implemented) | Standalone account outside any Organization with no CloudTrail trail, Config, GuardDuty or Security Hub (F08) |

## Per-Question Assessment
Rows are capabilities (called questions in earlier framework versions). Status is the deterministic roll-up of the capability's BP rows; Key Evidence gives I/PI/NI/NA/CD counts and the worst BP.

| ID | Capability | Status | Risk | Key Evidence |
| --- | --- | --- | --- | --- |
| OPS01 | Observe from multiple perspectives | Partially Implemented | High | 0/2/1/0/1; worst OPS01-BP03 |
| OPS02 | Derive essential insights | Partially Implemented | High | 0/1/4/0/1; worst OPS02-BP01 |
| OPS03 | Adopt change flow processes with quality gates | Partially Implemented | High | 0/5/0/0/0; worst OPS03-BP01 |
| OPS04 | Mitigate deployment risks | Partially Implemented | High | 0/3/0/0/0; worst OPS04-BP02 |
| OPS05 | Establish workload supportability for production | Partially Implemented | High | 0/1/2/0/1; worst OPS05-BP02 |
| OPS06 | Create an effective event response | Partially Implemented | High | 0/1/2/0/0; worst OPS06-BP01 |
| OPS07 | Learn and evolve from events | Partially Implemented | High | 0/2/1/0/0; worst OPS07-BP01 |
| SEC01 | Securely operate your workload | Partially Implemented | High | 0/3/3/0/1; worst SEC01-BP01 |
| SEC02 | Identity management | Partially Implemented | Critical | 0/3/2/0/0; worst SEC02-BP03 |
| SEC03 | Permissions management | Partially Implemented | Critical | 0/1/2/1/1; worst SEC03-BP02 |
| SEC04 | Detection | Partially Implemented | High | 0/1/1/0/0; worst SEC04-BP02 |
| SEC05 | Protecting networks | Partially Implemented | High | 0/2/2/0/0; worst SEC05-BP03 |
| SEC06 | Protecting compute | Partially Implemented | High | 0/3/2/0/0; worst SEC06-BP01 |
| SEC07 | Data classification | Partially Implemented | High | 0/2/2/0/0; worst SEC07-BP01 |
| SEC08 | Protecting data at rest | Partially Implemented | Critical | 0/4/0/0/0; worst SEC08-BP01 |
| SEC09 | Protecting data in transit | Partially Implemented | Critical | 1/2/0/0/0; worst SEC09-BP03 |
| SEC10 | Incident response | Not Implemented | High | 0/0/2/0/3; worst SEC10-BP02 |
| SEC11 | Application security | Partially Implemented | High | 0/3/1/0/4; worst SEC11-BP06 |
| REL01 | Manage service quotas and constraints | Not Implemented | Medium | 0/0/2/1/3; worst REL01-BP01 |
| REL02 | Plan your network topology | Partially Implemented | Medium | 0/1/0/1/0; worst REL02-BP01 |
| REL03 | Design your workload service architecture | Partially Implemented | Critical | 0/3/0/0/0; worst REL03-BP01 |
| REL04 | Design interactions in a distributed system to prevent failures | Partially Implemented | High | 0/3/0/1/0; worst REL04-BP01 |
| REL05 | Design interactions in a distributed system to mitigate or withstand failures | Partially Implemented | Critical | 0/6/1/0/0; worst REL05-BP06 |
| REL06 | Monitor workload resources | Partially Implemented | High | 0/4/3/0/0; worst REL06-BP03 |
| REL07 | Design your workload to adapt to changes in demand | Partially Implemented | High | 0/3/1/0/0; worst REL07-BP03 |
| REL08 | Implement change | Partially Implemented | High | 0/4/1/0/0; worst REL08-BP03 |
| REL09 | Back up data | Partially Implemented | Critical | 0/3/2/0/0; worst REL09-BP01 |
| REL10 | Use fault isolation to protect your workload | Partially Implemented | Critical | 0/2/1/0/0; worst REL10-BP02 |
| REL11 | Design your workload to withstand component failures | Partially Implemented | High | 0/5/2/0/0; worst REL11-BP06 |
| REL12 | Test reliability | Not Implemented | High | 0/0/4/0/1; worst REL12-BP01 |
| REL13 | Plan for Disaster Recovery (DR) | Partially Implemented | Critical | 0/1/4/0/0; worst REL13-BP02 |
| PERF01 | Validate workload performance requirements | Partially Implemented | High | 0/3/1/0/0; worst PERF01-BP04 |
| PERF02 | Compute and hardware | Partially Implemented | High | 0/3/0/1/1; worst PERF02-BP04 |
| PERF03 | Data management | Partially Implemented | Critical | 0/2/1/1/1; worst PERF03-BP01 |
| PERF04 | Networking and content delivery | Partially Implemented | High | 0/2/1/1/3; worst PERF04-BP04 |
| PERF05 | Monitor, test, and improve workload performance | Partially Implemented | High | 0/4/0/0/1; worst PERF05-BP01 |
| COST01 | Practice cloud financial management | Partially Implemented | Medium | 0/2/0/0/2; worst COST01-BP01 |
| COST02 | Monitor cost and usage | Partially Implemented | High | 0/2/0/0/1; worst COST02-BP01 |
| COST03 | Manage the lifecycle of resources | Partially Implemented | High | 0/3/0/0/0; worst COST03-BP01 |
| COST04 | Plan for data transfer | Partially Implemented | Low | 0/1/2/0/0; worst COST04-BP01 |
| COST05 | Evaluate cost when selecting services | Partially Implemented | Medium | 1/2/0/0/3; worst COST05-BP05 |
| COST06 | Select the correct resource type, size, and number | Partially Implemented | Medium | 0/2/0/0/2; worst COST06-BP04 |
| COST07 | Select the best pricing model | Cannot Determine | - | 0/0/0/0/3; pricing model data not in scope |
| COST08 | Manage demand and supply resources | Partially Implemented | Medium | 0/2/0/0/1; worst COST08-BP02 |
| COST09 | Optimize over time | Cannot Determine | - | 0/0/0/0/2; no review process evidence in scope |
| COST10 | Automate operations | Partially Implemented | Medium | 0/1/0/0/1; worst COST10-BP01 |
| SUS01 | Measure and monitor sustainability | Cannot Determine | - | 0/0/0/0/3; no usage-efficiency data in scope |
| SUS02 | Optimize resource provisioning | Partially Implemented | Medium | 0/3/0/0/1; worst SUS02-BP01 |
| SUS03 | Enhance workload efficiency | Partially Implemented | Low | 1/3/0/0/0; worst SUS03-BP01 |
| SUS04 | Optimize data and processing | Partially Implemented | Medium | 0/2/0/0/1; worst SUS04-BP01 |
| FND01 | Multi-account environment | Partially Implemented | High | 0/3/1/0/0; worst FND01-BP01 |
| FND02 | Identity and access management | Partially Implemented | Critical | 1/2/4/0/3; worst FND02-BP02 |
| FND03 | Central observability management | Not Implemented | High | 0/0/1/0/2; worst FND03-BP01 |
| FND04 | Resource and inventory management | Partially Implemented | High | 0/3/3/0/2; worst FND04-BP06 |
| FND05 | Security and compliance | Partially Implemented | Critical | 0/3/7/0/1; worst FND05-BP11 |
| FND06 | Cloud financial management | Partially Implemented | Medium | 0/2/0/0/4; worst FND06-BP03 |
| FND07 | Networking and connectivity | Not Implemented | High | 0/0/1/0/2; worst FND07-BP02 |

## BP Ledger (compact: every in-scope BP)
Copied from the run's progress file, manifest order. Every BP was read with `mcp_read`.

### Operational excellence (28)
| BP ID | Status | Risk |
| --- | --- | --- |
| OPS01-BP01 | Partially Implemented | High |
| OPS01-BP02 | Cannot Determine | - |
| OPS01-BP03 | Partially Implemented | High |
| OPS01-BP04 | Not Implemented | High |
| OPS02-BP01 | Not Implemented | High |
| OPS02-BP02 | Not Implemented | Medium |
| OPS02-BP03 | Not Implemented | Medium |
| OPS02-BP04 | Partially Implemented | Medium |
| OPS02-BP05 | Not Implemented | High |
| OPS02-BP06 | Cannot Determine | - |
| OPS03-BP01 | Partially Implemented | High |
| OPS03-BP02 | Partially Implemented | Medium |
| OPS03-BP03 | Partially Implemented | High |
| OPS03-BP04 | Partially Implemented | Medium |
| OPS03-BP05 | Partially Implemented | Medium |
| OPS04-BP01 | Partially Implemented | High |
| OPS04-BP02 | Partially Implemented | High |
| OPS04-BP03 | Partially Implemented | High |
| OPS05-BP01 | Partially Implemented | Medium |
| OPS05-BP02 | Not Implemented | High |
| OPS05-BP03 | Cannot Determine | - |
| OPS05-BP04 | Not Implemented | High |
| OPS06-BP01 | Not Implemented | High |
| OPS06-BP02 | Partially Implemented | Medium |
| OPS06-BP03 | Not Implemented | Medium |
| OPS07-BP01 | Not Implemented | High |
| OPS07-BP02 | Partially Implemented | Medium |
| OPS07-BP03 | Partially Implemented | Medium |

### Security (52)
| BP ID | Status | Risk |
| --- | --- | --- |
| SEC01-BP01 | Not Implemented | High |
| SEC01-BP02 | Partially Implemented | Medium |
| SEC01-BP03 | Not Implemented | High |
| SEC01-BP04 | Partially Implemented | Medium |
| SEC01-BP05 | Partially Implemented | Medium |
| SEC01-BP06 | Not Implemented | High |
| SEC01-BP07 | Cannot Determine | - |
| SEC02-BP01 | Partially Implemented | High |
| SEC02-BP02 | Partially Implemented | Critical |
| SEC02-BP03 | Not Implemented | Critical |
| SEC02-BP04 | Partially Implemented | Critical |
| SEC02-BP05 | Not Implemented | Critical |
| SEC03-BP01 | Partially Implemented | High |
| SEC03-BP02 | Not Implemented | Critical |
| SEC03-BP03 | Not Implemented | High |
| SEC03-BP04 | Not Applicable | - |
| SEC03-BP05 | Cannot Determine | - |
| SEC04-BP01 | Partially Implemented | High |
| SEC04-BP02 | Not Implemented | High |
| SEC05-BP01 | Partially Implemented | High |
| SEC05-BP02 | Not Implemented | High |
| SEC05-BP03 | Not Implemented | High |
| SEC05-BP04 | Partially Implemented | Medium |
| SEC06-BP01 | Not Implemented | High |
| SEC06-BP02 | Partially Implemented | Medium |
| SEC06-BP03 | Partially Implemented | Medium |
| SEC06-BP04 | Partially Implemented | Medium |
| SEC06-BP05 | Not Implemented | High |
| SEC07-BP01 | Not Implemented | High |
| SEC07-BP02 | Partially Implemented | High |
| SEC07-BP03 | Not Implemented | Medium |
| SEC07-BP04 | Partially Implemented | High |
| SEC08-BP01 | Partially Implemented | Critical |
| SEC08-BP02 | Partially Implemented | Medium |
| SEC08-BP03 | Partially Implemented | High |
| SEC08-BP04 | Partially Implemented | Critical |
| SEC09-BP01 | Implemented | - |
| SEC09-BP02 | Partially Implemented | Medium |
| SEC09-BP03 | Partially Implemented | Critical |
| SEC10-BP01 | Cannot Determine | - |
| SEC10-BP02 | Not Implemented | High |
| SEC10-BP03 | Not Implemented | Medium |
| SEC10-BP04 | Cannot Determine | - |
| SEC10-BP05 | Cannot Determine | - |
| SEC11-BP01 | Cannot Determine | - |
| SEC11-BP02 | Cannot Determine | - |
| SEC11-BP03 | Partially Implemented | High |
| SEC11-BP04 | Cannot Determine | - |
| SEC11-BP05 | Cannot Determine | - |
| SEC11-BP06 | Not Implemented | High |
| SEC11-BP07 | Partially Implemented | High |
| SEC11-BP08 | Partially Implemented | Medium |

### Reliability (63)
| BP ID | Status | Risk |
| --- | --- | --- |
| REL01-BP01 | Not Implemented | Medium |
| REL01-BP02 | Not Applicable | - |
| REL01-BP03 | Not Implemented | Medium |
| REL01-BP04 | Cannot Determine | - |
| REL01-BP05 | Cannot Determine | - |
| REL01-BP06 | Cannot Determine | - |
| REL02-BP01 | Partially Implemented | Medium |
| REL02-BP02 | Not Applicable | - |
| REL03-BP01 | Partially Implemented | Critical |
| REL03-BP02 | Partially Implemented | Medium |
| REL03-BP03 | Partially Implemented | Medium |
| REL04-BP01 | Partially Implemented | High |
| REL04-BP02 | Partially Implemented | High |
| REL04-BP03 | Not Applicable | - |
| REL04-BP04 | Partially Implemented | Medium |
| REL05-BP01 | Partially Implemented | Medium |
| REL05-BP02 | Partially Implemented | High |
| REL05-BP03 | Partially Implemented | Medium |
| REL05-BP04 | Partially Implemented | Medium |
| REL05-BP05 | Partially Implemented | High |
| REL05-BP06 | Not Implemented | Critical |
| REL05-BP07 | Partially Implemented | Medium |
| REL06-BP01 | Partially Implemented | High |
| REL06-BP02 | Partially Implemented | Medium |
| REL06-BP03 | Not Implemented | High |
| REL06-BP04 | Not Implemented | Medium |
| REL06-BP05 | Partially Implemented | Medium |
| REL06-BP06 | Not Implemented | High |
| REL06-BP07 | Partially Implemented | Medium |
| REL07-BP01 | Partially Implemented | Medium |
| REL07-BP02 | Partially Implemented | High |
| REL07-BP03 | Partially Implemented | High |
| REL07-BP04 | Not Implemented | Medium |
| REL08-BP01 | Partially Implemented | Medium |
| REL08-BP02 | Partially Implemented | High |
| REL08-BP03 | Not Implemented | High |
| REL08-BP04 | Partially Implemented | Medium |
| REL08-BP05 | Partially Implemented | High |
| REL09-BP01 | Not Implemented | Critical |
| REL09-BP02 | Partially Implemented | Medium |
| REL09-BP03 | Partially Implemented | Critical |
| REL09-BP04 | Not Implemented | High |
| REL09-BP05 | Partially Implemented | High |
| REL10-BP01 | Partially Implemented | High |
| REL10-BP02 | Partially Implemented | Critical |
| REL10-BP03 | Not Implemented | High |
| REL11-BP01 | Partially Implemented | High |
| REL11-BP02 | Partially Implemented | High |
| REL11-BP03 | Partially Implemented | High |
| REL11-BP04 | Partially Implemented | Medium |
| REL11-BP05 | Partially Implemented | High |
| REL11-BP06 | Not Implemented | High |
| REL11-BP07 | Not Implemented | Medium |
| REL12-BP01 | Not Implemented | High |
| REL12-BP02 | Not Implemented | Medium |
| REL12-BP03 | Not Implemented | High |
| REL12-BP04 | Not Implemented | Medium |
| REL12-BP05 | Cannot Determine | - |
| REL13-BP01 | Not Implemented | High |
| REL13-BP02 | Not Implemented | Critical |
| REL13-BP03 | Not Implemented | High |
| REL13-BP04 | Not Implemented | High |
| REL13-BP05 | Partially Implemented | High |

### Performance efficiency (26)
| BP ID | Status | Risk |
| --- | --- | --- |
| PERF01-BP01 | Partially Implemented | Medium |
| PERF01-BP02 | Partially Implemented | Medium |
| PERF01-BP03 | Partially Implemented | High |
| PERF01-BP04 | Not Implemented | High |
| PERF02-BP01 | Partially Implemented | Medium |
| PERF02-BP02 | Partially Implemented | High |
| PERF02-BP03 | Cannot Determine | - |
| PERF02-BP04 | Partially Implemented | High |
| PERF02-BP05 | Not Applicable | - |
| PERF03-BP01 | Partially Implemented | Critical |
| PERF03-BP02 | Partially Implemented | Medium |
| PERF03-BP03 | Not Implemented | Medium |
| PERF03-BP04 | Not Applicable | - |
| PERF03-BP05 | Cannot Determine | - |
| PERF04-BP01 | Cannot Determine | - |
| PERF04-BP02 | Cannot Determine | - |
| PERF04-BP03 | Not Applicable | - |
| PERF04-BP04 | Partially Implemented | High |
| PERF04-BP05 | Cannot Determine | - |
| PERF04-BP06 | Partially Implemented | Low |
| PERF04-BP07 | Not Implemented | Low |
| PERF05-BP01 | Partially Implemented | High |
| PERF05-BP02 | Partially Implemented | Medium |
| PERF05-BP03 | Partially Implemented | Medium |
| PERF05-BP04 | Partially Implemented | Medium |
| PERF05-BP05 | Cannot Determine | - |

### Cost optimization (33)
| BP ID | Status | Risk |
| --- | --- | --- |
| COST01-BP01 | Partially Implemented | Medium |
| COST01-BP02 | Cannot Determine | - |
| COST01-BP03 | Partially Implemented | Low |
| COST01-BP04 | Cannot Determine | - |
| COST02-BP01 | Partially Implemented | High |
| COST02-BP02 | Cannot Determine | - |
| COST02-BP03 | Partially Implemented | Medium |
| COST03-BP01 | Partially Implemented | High |
| COST03-BP02 | Partially Implemented | Medium |
| COST03-BP03 | Partially Implemented | Medium |
| COST04-BP01 | Not Implemented | Low |
| COST04-BP02 | Not Implemented | Low |
| COST04-BP03 | Partially Implemented | Low |
| COST05-BP01 | Cannot Determine | - |
| COST05-BP02 | Cannot Determine | - |
| COST05-BP03 | Cannot Determine | - |
| COST05-BP04 | Implemented | - |
| COST05-BP05 | Partially Implemented | Medium |
| COST05-BP06 | Partially Implemented | Low |
| COST06-BP01 | Cannot Determine | - |
| COST06-BP02 | Cannot Determine | - |
| COST06-BP03 | Partially Implemented | Low |
| COST06-BP04 | Partially Implemented | Medium |
| COST07-BP01 | Cannot Determine | - |
| COST07-BP02 | Cannot Determine | - |
| COST07-BP03 | Cannot Determine | - |
| COST08-BP01 | Cannot Determine | - |
| COST08-BP02 | Partially Implemented | Medium |
| COST08-BP03 | Partially Implemented | Medium |
| COST09-BP01 | Cannot Determine | - |
| COST09-BP02 | Cannot Determine | - |
| COST10-BP01 | Partially Implemented | Medium |
| COST10-BP02 | Cannot Determine | - |

### Sustainability (14)
| BP ID | Status | Risk |
| --- | --- | --- |
| SUS01-BP01 | Cannot Determine | - |
| SUS01-BP02 | Cannot Determine | - |
| SUS01-BP03 | Cannot Determine | - |
| SUS02-BP01 | Partially Implemented | Medium |
| SUS02-BP02 | Partially Implemented | Low |
| SUS02-BP03 | Partially Implemented | Medium |
| SUS02-BP04 | Cannot Determine | - |
| SUS03-BP01 | Partially Implemented | Low |
| SUS03-BP02 | Partially Implemented | Low |
| SUS03-BP03 | Implemented | - |
| SUS03-BP04 | Partially Implemented | Low |
| SUS04-BP01 | Partially Implemented | Medium |
| SUS04-BP02 | Cannot Determine | - |
| SUS04-BP03 | Partially Implemented | Medium |

### Cloud Foundations (45)
| BP ID | Status | Risk |
| --- | --- | --- |
| FND01-BP01 | Not Implemented | High |
| FND01-BP02 | Partially Implemented | Medium |
| FND01-BP03 | Partially Implemented | High |
| FND01-BP04 | Partially Implemented | Medium |
| FND02-BP01 | Cannot Determine | - |
| FND02-BP02 | Not Implemented | Critical |
| FND02-BP03 | Cannot Determine | - |
| FND02-BP04 | Cannot Determine | - |
| FND02-BP05 | Partially Implemented | High |
| FND02-BP06 | Not Implemented | High |
| FND02-BP07 | Not Implemented | Medium |
| FND02-BP08 | Partially Implemented | Critical |
| FND02-BP09 | Not Implemented | High |
| FND02-BP10 | Implemented | - |
| FND03-BP01 | Not Implemented | High |
| FND03-BP02 | Cannot Determine | - |
| FND03-BP03 | Cannot Determine | - |
| FND04-BP01 | Partially Implemented | High |
| FND04-BP02 | Partially Implemented | Medium |
| FND04-BP03 | Not Implemented | Medium |
| FND04-BP04 | Partially Implemented | Medium |
| FND04-BP05 | Cannot Determine | - |
| FND04-BP06 | Not Implemented | High |
| FND04-BP07 | Not Implemented | Medium |
| FND04-BP08 | Cannot Determine | - |
| FND05-BP01 | Not Implemented | High |
| FND05-BP02 | Cannot Determine | - |
| FND05-BP03 | Partially Implemented | High |
| FND05-BP04 | Partially Implemented | Medium |
| FND05-BP05 | Not Implemented | High |
| FND05-BP06 | Not Implemented | Medium |
| FND05-BP07 | Not Implemented | High |
| FND05-BP08 | Partially Implemented | High |
| FND05-BP09 | Not Implemented | High |
| FND05-BP10 | Not Implemented | Medium |
| FND05-BP11 | Not Implemented | Critical |
| FND06-BP01 | Cannot Determine | - |
| FND06-BP02 | Partially Implemented | Medium |
| FND06-BP03 | Partially Implemented | Medium |
| FND06-BP04 | Cannot Determine | - |
| FND06-BP05 | Cannot Determine | - |
| FND06-BP06 | Cannot Determine | - |
| FND07-BP01 | Cannot Determine | - |
| FND07-BP02 | Not Implemented | High |
| FND07-BP03 | Cannot Determine | - |

Evidence ledger: `C:\Hackathons\Other sites\Let the Agent Review you\tally-reviewed\aws-well-architected-review-ledger\` (69 shard files S01.md to S69.md, `spot-check.md`, `index.md`; no `lens.md`, no lens applied)

## Critical and High Risk Findings

### F01 — Critical — Reliability — All records of truth live only in one container's memory
- **Description**: Provider, children (names, birthdays, allergies, subsidy days), meals, attendance, questions, claims and proofs are Python dicts in `MemoryStore`; DynamoDB is only described. A restart, deploy, health replacement or scale-out loses or splits them; there is no backup, RPO/RTO or DR plan. Live auto scaling (DefaultConfiguration, max 25) lets instances diverge.
- **BP text (REL05-BP06 anti-pattern)**: "Applications store session data on the local disk or in the memory of the node that handled the first request."
- **Evidence**: `src/tally/store.py:33-45`, `src/tally/store.py:3-4`, `deploy/apprunner.py:3-5`; [Verified live] App Runner MinSize 1 MaxSize 25; S3 ledger no replication
- **Impact**: Impact Severe, Likelihood High — Critical. Every deploy erases allergy and claim records a federal claim depends on.
- **Recommendation**: Move `MemoryStore` to a durable managed store (DynamoDB with PITR, as TECHNICAL_DESIGN.md:178 describes), keep S3 Object Lock for proofs; until then pin App Runner MaxSize to 1. Define RTO/RPO, back up with AWS Backup, test restores.
- **Effort**: High · **AWS services**: DynamoDB (PITR), AWS Backup, App Runner auto scaling
- **BPs**: REL05-BP06, PERF03-BP01, REL09-BP01, REL09-BP03, REL10-BP02, REL13-BP02, REL03-BP01, PERF02-BP04, REL11-BP02, REL11-BP05, REL10-BP01, REL09-BP04, REL09-BP05, REL13-BP01, REL13-BP03, REL07-BP03, REL12-BP03, PERF04-BP04, FND04-BP06

### F02 — Critical — Security — Hardcoded signing secret and shared default API key, used live and never rotated
- **Description**: The HMAC secret that signs API keys has a hardcoded default, and the live service runs on it (`TALLY_KEY_SECRET` unset, no RuntimeEnvironmentSecrets). A standing sandbox API key is hardcoded and printed in the README. Neither is in a secrets service, scanned for or rotated. Values are redacted here.
- **BP text (SEC02-BP03 anti-pattern)**: "Teams store long-term credentials in source code or configuration files."
- **Evidence**: `src/tally/keys.py:35` (HMAC secret), `src/tally/api.py:24` and `README.md:361` (API key); [Verified live] no secret env vars on the App Runner service
- **Impact**: Impact Severe, Likelihood High — Critical. Anyone with the repo can forge keys; the key cannot be revoked for one holder.
- **Recommendation**: Rotate both now, move them to AWS Secrets Manager through App Runner RuntimeEnvironmentSecrets, fail startup when unset, and add secret scanning (for example gitleaks) to CI.
- **Effort**: Low · **AWS services**: AWS Secrets Manager, App Runner, AWS KMS
- **BPs**: SEC02-BP02, SEC02-BP03, SEC02-BP05, SEC08-BP01, FND02-BP08, FND05-BP11

### F03 — Critical — Security — No user authentication or central authorization on endpoints that serve children's allergy data
- **Description**: `check_key` accepts a missing key, anyone can mint a key, and `/api/ask`, `/api/step`, `/api/answer`, `/api/substitute` and `/api/reset` take no key at all. The `prove_answer` Lambda Function URL is public with AuthType NONE and CORS `*`. No identity provider exists (Cognito is unbuilt design).
- **BP text (SEC03-BP02 anti-pattern)**: "Teams build custom authorization logic instead of using a managed service."
- **Evidence**: `src/tally/api.py:47-55`, `:66-81`, `:217-254`; `lambda/template.yaml:38-42`; `TECHNICAL_DESIGN.md:67-69`
- **Impact**: Impact Severe, Likelihood High — Critical. Anyone can read the roster and allergies, or reset the day.
- **Recommendation**: Add Amazon Cognito user-pool sign-in (with MFA) and validate JWTs on every `/api` route; enforce per-provider authorization; switch the Function URL to AWS_IAM and sign calls with SigV4.
- **Effort**: High · **AWS services**: Amazon Cognito, Amazon Verified Permissions, Lambda Function URL (AWS_IAM)
- **BPs**: SEC02-BP04, SEC03-BP02, SEC08-BP04, SEC09-BP03, FND02-BP02, SEC02-BP01, SEC03-BP03, SEC07-BP02

### F04 — High — Operational excellence — AWS dependency failures are invisible
- **Description**: The account has 34 CloudWatch alarms and none covers Tally or `tally-prove-answer`. OTEL span export is off because the endpoint is unset, there is no X-Ray, and trace events stay in process memory. `/api/health` returns ok from in-memory state and checks no dependency. Proof failures (SKIPPED), AgentCore fallbacks and unfiled ledger writes are recorded only as in-memory events.
- **BP text (REL11-BP01 anti-pattern)**: "Teams run workloads without alarms, so problems surface only when customers complain."
- **Evidence**: `src/tally/observability.py:49-55`, `src/tally/runtime.py:24-31`, `src/tally/api.py:83-88`, `src/tally/tools/prove.py:153-161`, `src/tally/agentcore/code.py:186-204`; [Verified live] no Tally alarms, App Runner no ObservabilityConfiguration, Lambda tracing PassThrough
- **Impact**: Impact Moderate, Likelihood High — High. A Bedrock or guardrail outage silently turns every rule answer unchecked, and nobody is told.
- **Recommendation**: Emit metrics for Bedrock/guardrail/AgentCore/S3 errors, SKIPPED proofs, local fallbacks and `filed False`; alarm on them and on App Runner 5xx/latency and Lambda errors through SNS; set the OTEL endpoint and enable X-Ray; make `/api/health` check dependencies.
- **Effort**: Low · **AWS services**: CloudWatch alarms and metrics, SNS, X-Ray / ADOT, CloudWatch Synthetics
- **BPs**: OPS01-BP01, OPS01-BP03, OPS01-BP04, PERF02-BP02, OPS06-BP01, REL11-BP01, REL11-BP06, REL06-BP01, REL06-BP03, OPS02-BP01, OPS02-BP05, SEC04-BP02, REL06-BP06, PERF01-BP03, PERF01-BP04, PERF05-BP01, REL07-BP02, REL13-BP05

### F05 — High — Reliability — Bedrock is a hard, untimed dependency; degraded paths are uneven
- **Description**: Bedrock clients use SDK-default timeouts and retries (no botocore Config) and there is no fallback model. `read_plate` is unwrapped, so a vision failure fails `/api/meals` with HTTP 500 and the allergy check that depends on it never runs. One global RLock serialises every request, Bedrock calls included. When the guardrail call raises, the proof becomes SKIPPED and the agent answers marked unchecked. `TALLY_PROVE=off` is a lever with no documented triggers.
- **BP text (REL05-BP05 anti-pattern)**: "Timeouts set too high cause long waits and hold resources while the client waits." REL05-BP01 anti-pattern: "A component returns no data on any error, even when one of several dependencies is available and partial results would still be useful."
- **Evidence**: `src/tally/agents/models.py:12-28`, `src/tally/prove.py:244-272`, `src/tally/tools/day.py:66`, `src/tally/service.py:46,103,143,152`, `src/tally/tools/prove.py:153-170`, `src/tally/agentcore/code.py:25` (CALL_TIMEOUT unused)
- **Impact**: Impact Severe, Likelihood Medium — High. One slow model call stalls all users; a Bedrock outage stops meal logging.
- **Recommendation**: Pass a botocore Config (connect/read timeouts, standard retries, one retry layer) to every Bedrock/AgentCore client; wire CALL_TIMEOUT; wrap `read_plate` so the provider can enter foods and still get the allergy check; add the promised fallback model; release the lock around model calls; document `TALLY_PROVE` triggers; fault-inject Bedrock failures in tests (AWS FIS).
- **Effort**: Medium · **AWS services**: Amazon Bedrock, AWS FIS
- **BPs**: REL05-BP05, REL04-BP01, REL04-BP02, REL11-BP03, REL10-BP03, REL05-BP01, REL05-BP03, REL05-BP04, REL05-BP07, OPS06-BP02, REL12-BP04

### F06 — High — Operational excellence — Production changes are hand-run scripts with no IaC, pipeline or rollback
- **Description**: App Runner, ECR, IAM and S3 are created by boto3 scripts run from a laptop; the Lambda is `sam deploy` by hand. CI tests but deploys nothing, gates no release, and has no staging, bake or automated rollback (the only rollback is re-running with an older digest).
- **BP text (SEC11-BP07 anti-pattern)**: "Teams deploy software to production manually."
- **Evidence**: `deploy/apprunner.py:12,22,83,106-136`, `deploy/prove_lambda.py:40-52`, `deploy/roles.py`, `deploy/ledger.py`, `.github/workflows/ci.yml:3-37`; [Verified live] Lambda stack drift NOT_CHECKED
- **Impact**: Impact Severe, Likelihood Medium — High.
- **Recommendation**: Define App Runner, ECR, IAM and S3 in CDK/SAM; add a pipeline (GitHub Actions with OIDC or CodePipeline) that builds by digest, runs tests and cfn-guard, deploys to staging, bakes on alarms, then promotes with automatic rollback.
- **Effort**: High · **AWS services**: AWS CDK / CloudFormation, CodePipeline or GitHub Actions OIDC, cfn-guard
- **BPs**: OPS03-BP01, OPS04-BP01, OPS04-BP02, SEC11-BP07, REL08-BP02, REL08-BP05, REL13-BP04, FND05-BP01, REL08-BP03

### F07 — High — Security — Unpinned dependencies and no vulnerability or secret scanning
- **Description**: Every runtime dependency except `mcp<2` is unpinned and installed from public PyPI at image build. CI has no SAST, SCA, secret or image scanning; ECR scan on push is off and tags are mutable.
- **BP text (SEC11-BP06 anti-pattern)**: "Developers pull dependencies straight from public repositories, tying their ability to build to the availability and integrity of those repositories."
- **Evidence**: `pyproject.toml:8-25`, `Dockerfile:14`, `.github/workflows/ci.yml:17-29`; [Verified live] ECR scanOnPush false, MUTABLE
- **Impact**: Impact Moderate, Likelihood High — High.
- **Recommendation**: Hash-lock dependencies, update them through PRs that run CI, add pip-audit, SAST and gitleaks gates, enable Amazon Inspector for ECR and Lambda, set ECR tags IMMUTABLE.
- **Effort**: Medium · **AWS services**: Amazon Inspector, Amazon ECR, AWS CodeArtifact
- **BPs**: OPS04-BP03, OPS03-BP03, SEC06-BP01, SEC06-BP05, SEC11-BP03, SEC11-BP06, SEC01-BP03, FND05-BP08

### F08 — High — Security — Shared standalone account with no audit trail or threat detection
- **Description**: The account is not in an AWS Organization and hosts unrelated workloads (turnout, vigil, counted and others). It has no CloudTrail trail, and AWS Config, GuardDuty, Security Hub and IAM Access Analyzer are off. Ledger controls were applied once by script and are not monitored for drift.
- **BP text (SEC01-BP01 anti-pattern)**: "Teams host multiple unrelated workloads in a single account."
- **Evidence**: [Verified live] Organizations not in use, CloudTrail trails 0, GuardDuty detectors 0, Config recorders 0, Security Hub not subscribed; `deploy/ledger.py:34-41`
- **Impact**: Impact Severe, Likelihood Medium — High. Credential misuse or configuration changes go unrecorded and undetected.
- **Recommendation**: Enable a multi-Region CloudTrail trail with log validation, AWS Config, GuardDuty and Security Hub now; then move Tally into its own production account under AWS Organizations with SCPs.
- **Effort**: Medium · **AWS services**: AWS CloudTrail, AWS Config, Amazon GuardDuty, AWS Security Hub, AWS Organizations / Control Tower
- **BPs**: SEC01-BP01, FND01-BP01, FND01-BP03, FND02-BP06, SEC04-BP01, FND05-BP03, FND05-BP05, FND05-BP07, FND05-BP09, SEC08-BP03, FND03-BP01

### F09 — High — Security — Instance role shared with another app; AgentCore actions on Resource *
- **Description**: `AgentsForHumansBedrockRole` serves both Tally and Turnout. Its AgentCore Memory and Code Interpreter actions are granted on `*`, and the inline policies are created imperatively. The Lambda role, by contrast, is tightly scoped.
- **BP text (SEC03-BP01 anti-pattern)**: "Teams share a single service account or role across multiple components, which breaks separation of concerns."
- **Evidence**: `deploy/roles.py:63-64`, `:88-104`; scoped `:66-80`, `:132-139`, `lambda/template.yaml:43-58`
- **Impact**: Impact Severe, Likelihood Medium — High.
- **Recommendation**: Give Tally its own instance role defined in IaC, scope AgentCore actions to the tally memory and interpreter ARNs, and enable IAM Access Analyzer unused-access findings.
- **Effort**: Low · **AWS services**: IAM, IAM Access Analyzer
- **BPs**: SEC03-BP01, FND02-BP05, FND02-BP09

### F10 — High — Security — Public endpoints with no WAF, rate limiting or inspection
- **Description**: App Runner ingress is public with no WAF web ACL in the Region and no CloudFront or API Gateway in front. The Function URL is unauthenticated, uploads have no size or type limit, and the only throttle is the Lambda's reserved concurrency of 5.
- **BP text (REL05-BP02 anti-pattern)**: "Rate limiting on a per-IP-address basis is missing."
- **Evidence**: `deploy/apprunner.py:132`, `lambda/template.yaml:30-42`, `src/tally/api.py:123-140`; [Verified live] WAFv2 regional web ACLs 0, App Runner egress DEFAULT
- **Impact**: Impact Moderate, Likelihood High — High. A script can exhaust Bedrock spend or the 5-slot Lambda.
- **Recommendation**: Associate an AWS WAF web ACL (managed rules, rate-based rule, body size limit) with App Runner; put the Function URL behind authenticated access or CloudFront with WAF; add per-key rate limits.
- **Effort**: Low · **AWS services**: AWS WAF, Amazon CloudFront
- **BPs**: REL05-BP02, SEC05-BP01, SEC05-BP02, SEC05-BP03, FND07-BP02

### F11 — High — Security — No data classification or threat model for children's allergy data
- **Description**: No document classifies the data or states its handling rules: children's allergies, birthdays and subsidy status sit alongside synthetic demo data. There is no threat model, and retention differs by store (logs never expire, ledger 3 years, AgentCore 90 days, MemoryStore none).
- **BP text (SEC07-BP01 anti-pattern)**: "Architecture and operations documentation omits the sensitivity of the data the workload processes."
- **Evidence**: repository-wide search found no classification terms; `TECHNICAL_DESIGN.md`; `src/tally/store.py:33-45`; `src/tally/agentcore/memory.py:29`; `deploy/ledger.py:34-41`
- **Impact**: Impact Severe, Likelihood Medium — High.
- **Recommendation**: Write a classification scheme (child health and allergy = High) with per-level controls and retention, tag resources with it, and build a STRIDE threat model in Threat Composer.
- **Effort**: Low · **AWS services**: AWS Threat Composer, Amazon Macie (optional)
- **BPs**: SEC07-BP01, SEC07-BP04, SEC01-BP06

### F12 — High — Operational excellence — No incident plan, playbooks, readiness review or post-incident process
- **Description**: The only operational document is the README Deploy section. There are no playbooks for Bedrock, guardrail, AgentCore or S3 failure, no incident or breach-notification plan, no ORR and no post-incident template.
- **BP text (OPS05-BP02 anti-pattern)**: "Teams investigate incidents differently every time, with no agreed starting point."
- **Evidence**: `README.md:427-443`; [Verified live] no alarms to link a playbook from
- **Impact**: Impact Severe, Likelihood Medium — High.
- **Recommendation**: Write playbooks for each dependency failure and for restart data loss; write an incident plan with USDA/state and data-breach notification duties; run an ORR before treating Tally as production.
- **Effort**: Medium · **AWS services**: AWS Systems Manager Incident Manager / Automation
- **BPs**: OPS05-BP02, OPS05-BP04, OPS07-BP01, SEC10-BP02, REL12-BP01

### F13 — High — Cost optimization — Resources untagged for cost, ownership and lifecycle in a shared account
- **Description**: Only App Runner carries one tag (`project`). The SAM stack, S3, ECR and AgentCore memory carry none, so Tally's spend and lifecycle cannot be separated from the other workloads.
- **BP text (COST02-BP01 anti-pattern)**: "No enforcement or governance exists, so tag coverage degrades as the environment grows."
- **Evidence**: `deploy/apprunner.py:133`, `lambda/template.yaml` (no Tags); [Verified live] shared account, no Config
- **Impact**: Impact Moderate, Likelihood High — High.
- **Recommendation**: Apply application/environment/owner/data-classification tags in SAM and the deploy scripts, activate cost allocation tags, use a tagged Bedrock application inference profile, and enforce with an AWS Config required-tags rule.
- **Effort**: Low · **AWS services**: AWS Cost Explorer, AWS Config, Bedrock application inference profiles
- **BPs**: COST02-BP01, COST03-BP01, FND04-BP01

## Medium Risk Findings
- **F14 — Operational excellence — No on-call owner, escalation path, runbooks or learning loop.** Impact Moderate, Likelihood Medium. OPS06-BP03 anti-pattern: "Teams lack clear recovery procedures, so responders improvise during critical incidents." Evidence: no on-call or runbooks beyond `README.md:427-443`. Recommendation: name an owner and on-call role, route alarms to paging with escalation, write runbooks for deploy and restore. BPs: OPS06-BP03, OPS05-BP01, OPS07-BP02, OPS07-BP03, SEC10-BP03, REL12-BP02, REL08-BP01.
- **F15 — Operational excellence — No dashboards, metric or log analysis cadence, never-expiring logs.** Impact Moderate, Likelihood Medium. REL06-BP05 anti-pattern: "Teams retain all log data indefinitely and absorb rising storage costs with no lifecycle policy." Evidence: live log groups with no retention; no dashboards; `src/tally/runtime.py:24-31`. Recommendation: set log retention, build a dashboard as code, review metrics and logs on a cadence. BPs: OPS02-BP02, OPS02-BP03, OPS02-BP04, REL06-BP02, REL06-BP04, REL06-BP05, REL06-BP07, PERF03-BP03, PERF05-BP02, PERF05-BP03.
- **F16 — Security — Pipeline quality gates, image hardening, signing and patching incomplete.** Impact Moderate, Likelihood Medium. SEC06-BP02 anti-pattern: "Teams pull images and libraries from trusted registries but skip signature verification and vulnerability scans before use." Evidence: `Dockerfile:3,14`, `.github/workflows/ci.yml`, digest pin `deploy/apprunner.py:56-60`. Recommendation: build, scan and sign images in CI, rebuild on base-image patches, and verify before deploy. BPs: OPS03-BP02, OPS03-BP04, OPS03-BP05, SEC01-BP05, SEC06-BP02, SEC06-BP03, SEC06-BP04, SEC11-BP08, REL08-BP04, PERF05-BP04, FND04-BP03, FND04-BP04.
- **F17 — Security — Encryption is AWS-default only; key use is not monitored.** Impact Moderate, Likelihood Medium. SEC08-BP02 anti-pattern: "Teams do not monitor the use of encryption and decryption keys." Evidence: [Verified live] ledger SSE-S3 (AES256), log groups without KMS, no bucket policy enforcing TLS. Recommendation: SSE-KMS with a customer-managed key for the ledger and logs, a TLS-only bucket policy, and CloudTrail key events. BPs: SEC08-BP02, SEC09-BP02, REL09-BP02, SEC07-BP03.
- **F18 — Reliability — Scaling, quotas and capacity on untuned defaults, no load test or availability target.** Impact Moderate, Likelihood Medium. SUS02-BP01 anti-pattern: "Implementing auto-scaling without proper monitoring or tuning of scaling parameters." Evidence: [Verified live] DefaultConfiguration autoscaling; `Dockerfile:29` one worker; Bedrock quotas not tracked. Recommendation: custom auto scaling config, Bedrock quota monitoring, an availability target and a load test. BPs: PERF02-BP01, SUS02-BP01, SUS02-BP03, COST08-BP02, COST08-BP03, REL07-BP01, REL07-BP04, REL01-BP01, REL01-BP03, REL11-BP04, REL11-BP07, REL02-BP01.
- **F19 — Performance efficiency — Data store configuration, retention and idempotency not designed per dataset.** Impact Moderate, Likelihood Medium. COST03-BP03 anti-pattern: "Data is kept well beyond the period any requirement calls for." Evidence: `deploy/ledger.py:34-41` (no lifecycle after lock), `src/tally/agentcore/memory.py:29`, `src/tally/store.py:33-45`. Recommendation: choose per-dataset store settings and retention, add S3 lifecycle after lock expiry, make meal writes idempotent. BPs: PERF03-BP02, COST03-BP02, COST03-BP03, SUS04-BP01, SUS04-BP03, REL04-BP04.
- **F20 — Reliability — Domains share one process and lock; performance targets are qualitative.** Impact Moderate, Likelihood Medium. REL03-BP02 outcome: "Your domain services run as independent processes that do not share state and handle demand and faults on their own." Evidence: `src/tally/service.py:43-60,46`; `README.md:107` latency goal without a number. Recommendation: per-provider concurrency instead of a global lock, plus testable latency targets for the table-side path. BPs: REL03-BP02, REL03-BP03, PERF01-BP01, PERF01-BP02, COST05-BP05, COST06-BP04, COST10-BP01.
- **F21 — Security — Security governance, residual managed-service duties, data perimeter and forensics not defined.** Impact Moderate, Likelihood Medium. SEC01-BP04 anti-pattern: "Teams assume a managed service removes all responsibility, and skip the configuration and update duties that remain theirs." Evidence: [Verified live] ECR scanOnPush false, logs never expire, no KMS; App Runner ingress set imperatively (`deploy/apprunner.py:132`). Recommendation: list residual controls per service, define network protection in IaC with cfn-guard, plan data-perimeter and forensic capability. BPs: SEC01-BP02, SEC01-BP04, SEC05-BP04, FND02-BP07, FND05-BP04, FND05-BP06, FND05-BP10, FND01-BP02, FND01-BP04, FND04-BP02, FND04-BP07.
- **F22 — Cost optimization — No budget, forecast or anomaly detection scoped to Tally.** Impact Moderate, Likelihood Medium. FND06-BP03 outcome: "You have centralized cost monitoring, reporting, and optimization across the AWS Organization with clear visibility into cloud spending for all stakeholders." Evidence: [Verified live] 6 account-level budgets, none scoped to Tally. Recommendation: a tag-filtered AWS Budget with Bedrock forecast alerts and Cost Anomaly Detection. BPs: COST01-BP01, FND06-BP02, FND06-BP03, COST02-BP03.

## Low Risk Findings
| ID | Pillar | Title | Recommendation |
| --- | --- | --- | --- |
| F23 | Sustainability | Capacity on default settings with no utilization view (SUS02-BP02, SUS03-BP01, SUS03-BP02, SUS03-BP04) | Custom auto scaling config and a utilization dashboard; right-size 1 vCPU / 2 GB from observed use |
| F24 | Cost optimization | No data transfer or network cost model (COST04-BP01, COST04-BP02, COST04-BP03, PERF04-BP06, PERF04-BP07) | Model photo upload, Bedrock and S3 ledger flows in the AWS Pricing Calculator at 1x/10x/100x providers |
| F25 | Cost optimization | No lifecycle tracking or continuous cost analysis (COST01-BP03, COST05-BP06, COST06-BP03) | Tally-scoped Cost Anomaly Detection, a monthly cost review, and scaling driven by metrics |

## Cross-Pillar Trade-offs
1. **Durable state against cost (Reliability vs Cost).** Fixing F01 (REL05-BP06: "Your components hold no session or user data locally between requests, so any node can serve any request.") adds DynamoDB, PITR, AWS Backup and, per REL11-BP05, App Runner MinSize 2. That raises the bill while COST01-BP01 and FND06-BP03 show no Tally budget. Resolution: on-demand DynamoDB and one-region backups first, a Tally-scoped budget alongside (F22), and MinSize 2 only once an availability target exists (REL11-BP07).
2. **Strict timeouts against proof coverage (Reliability vs answer correctness).** REL05-BP05 ("Your service dependency calls have explicit connection and request timeouts based on measured, normal completion times.") pushes toward short Bedrock timeouts. Offline proof latency already runs at median 5.8 s and p90 7.6 s (PERF01-BP03 evidence), and the guardrail path turns every failure into SKIPPED (REL05-BP01 evidence, `tools/prove.py:153-170`). Timeouts set below the p90 would trade stalls for more unchecked answers. Resolution: size timeouts from measured p99, alarm on the SKIPPED rate (F04), and define what the agent may say when a proof times out (REL05-BP07 lever criteria).
3. **Edge protection against latency and simplicity (Security vs Performance and Cost).** Adding WAF, CloudFront, Cognito JWT checks and SSE-KMS (SEC05-BP03, SEC02-BP04, SEC08-BP02) adds request hops, per-request cost and KMS calls to a path where the provider is waiting at the table (PERF01-BP01). Resolution: WAF directly on App Runner (no extra hop), JWT validation in-process with cached keys, an S3 bucket key for SSE-KMS, and latency measured before and after.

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
| **Do First** (High Importance, Low Effort) | Implement immediately | F02, F04, F05, F09, F10, F11 |
| **Plan** (High Importance, High Effort) | Schedule in roadmap, break into phases | F01, F03, F06, F07, F08, F12, F16 |
| **Delegate** (Low Importance, Low Effort) | Batch together, assign to available team member | F13, F14, F15, F17, F18, F19, F22, F23, F24, F25 |
| **Defer** (Low Importance, High Effort) | Revisit in next iteration | F20, F21 |

### Solution Characteristics
- **F02** — SMART: by end of week 1, both secrets rotated, held in Secrets Manager, code defaults removed, startup fails if unset, gitleaks gate in CI. Owner: app developer. Simple: env-injected secrets, no new service tier. Two-way door: rotation can change frequency later.
- **F04** — SMART: within 1 week, 6 alarms (App Runner 5xx, latency p95, Lambda errors, Lambda throttles, proof SKIPPED count, ledger filed False) route to SNS with an owner, and the OTEL endpoint is set. Owner: developer on call. Pattern: CloudWatch alarms as code.
- **F05** — SMART: within 1 week, every Bedrock/AgentCore client has an explicit botocore Config, `read_plate` failures save a pending meal and still run the allergy check, and a test proves a Bedrock exception no longer returns HTTP 500. Owner: app developer.
- **F09** — SMART: within 1 week, Tally runs on its own instance role with AgentCore actions scoped to Tally ARNs; Turnout untouched. Owner: platform owner.
- **F10** — SMART: within 1 week, a WAF web ACL with managed rules and a per-IP rate rule is attached to the App Runner service. Owner: platform owner.
- **F11** — SMART: within 1 week, a one-page classification and retention scheme is in the repo and the High-class resources are tagged. Owner: product owner with developer.
- **F01** — SMART: today, App Runner MaxSize set to 1 (interim); within 4 weeks, `MemoryStore` replaced by DynamoDB with PITR, RTO/RPO written down, and a restore test passes. Owner: lead developer. Two-way door: keep the store interface (`store.py`) so the backend can change.
- **F03** — SMART: within 4 weeks, Cognito sign-in protects every `/api` route that touches provider data, `/api/reset` is admin-only, and the Function URL uses AWS_IAM. Owner: lead developer.
- **F06 / F16** — SMART: within 4 weeks, App Runner, ECR, IAM and S3 exist in CDK/SAM and deploy only from a pipeline with staging, cfn-guard, image scan and signing, and alarm-based rollback. Owner: platform owner. Pattern: reuse AWS reference pipelines.
- **F07** — SMART: within 2 weeks, dependencies are hash-locked and pip-audit, SAST and Inspector findings block critical issues. Owner: developer.
- **F08** — SMART: within 1 week, CloudTrail, Config, GuardDuty and Security Hub are on; within 3 months, Tally runs in its own account under an Organization. Owner: account owner.
- **F12** — SMART: within 2 weeks, four playbooks (Bedrock/guardrail failure, AgentCore fallback, ledger unfiled, restart data loss) plus an incident plan are linked from the new alarms. Owner: on-call owner.

## Prioritized Remediation Plan

### Quick Wins (< 1 week) — "Do First" quadrant
| Finding | Action | SMART Goal | Owner Suggestion | Effort |
| --------- | -------- | ----------- | ----------------- | -------- |
| F02 | Rotate and move the HMAC secret and API key to Secrets Manager; remove code defaults; add secret scanning | Done and verified live by day 5 | App developer | Low |
| F04 | Alarms on App Runner, Lambda, SKIPPED proofs and unfiled receipts via SNS; set the OTEL endpoint; deep health check | 6 alarms live by day 5 | Developer on call | Low |
| F05 | botocore Config with explicit timeouts and retries; wrap `read_plate`; release the global lock around model calls | Test shows no 500 on Bedrock error by day 5 | App developer | Medium |
| F09 | Dedicated Tally instance role; scope AgentCore actions | Role switched by day 3 | Platform owner | Low |
| F10 | WAF web ACL with managed rules and a rate rule on App Runner | Attached by day 3 | Platform owner | Low |
| F11 | Classification and retention scheme in the repo; tag High-class resources | Merged by day 5 | Product owner | Low |
| F01 (interim) | Set App Runner MaxSize 1 so instances cannot diverge | Today | Platform owner | Low |

### Foundation (1-4 weeks) — "Plan" quadrant
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F01 | Durable store with backup and defined RTO/RPO | 1. RTO/RPO 2. DynamoDB behind `store.py` 3. PITR + AWS Backup 4. restore test | High | F06 for IaC |
| F03 | User authentication and authorization | 1. Cognito user pool 2. JWT on routes 3. per-provider authz 4. Function URL AWS_IAM | High | F02 |
| F06 / F16 | IaC and deployment pipeline | 1. CDK/SAM for App Runner, ECR, IAM, S3 2. pipeline with staging 3. scans and signing 4. alarm-based rollback | High | F04 alarms |
| F07 | Supply chain controls | 1. lock file 2. pip-audit/SAST 3. Inspector 4. ECR immutable | Medium | F06 |
| F12 | Incident readiness | 1. playbooks 2. incident plan 3. ORR | Medium | F04 |

### Strategic (1-3 months) — "Plan" quadrant (complex)
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F08 | Account foundations | 1. CloudTrail, Config, GuardDuty, Security Hub now 2. Organization 3. dedicated Tally prod and dev accounts with SCPs | High | none |
| F01 (DR) | DR strategy for the data tier | 1. cross-Region backup copies 2. documented failover and failback 3. drills with AWS FIS | High | F01 foundation |

### Delegate (batch & assign) — "Delegate" quadrant
| Finding | Action | Owner Suggestion | Effort |
| --------- | -------- | ----------------- | -------- |
| F13, F22, F25 | Tags in SAM and scripts, cost allocation tags, a Tally budget and anomaly monitor | Any developer | Low |
| F14 | On-call owner, escalation path, deploy and restore runbooks | Team lead | Low |
| F15 | Log retention, dashboard as code, a monthly metric review | Any developer | Low |
| F17 | SSE-KMS for ledger and logs, TLS-only bucket policy | Any developer | Low |
| F18, F23 | Custom auto scaling config, Bedrock quota checks, load test | Any developer | Medium |
| F19 | Per-dataset retention, S3 lifecycle after lock, idempotent writes | Any developer | Low |
| F24 | Data transfer cost model | Any developer | Low |

### Deferred — Revisit Next Iteration
- **F20** (domain separation, performance targets): the global lock part is covered by F05; splitting domains waits until the durable store (F01) lands.
- **F21** (governance, data perimeter, forensics): depends on the Organization and dedicated account from F08.

## Next Steps
1. Rotate the hardcoded HMAC secret and API key, move both to AWS Secrets Manager and remove the code defaults (F02).
2. Set App Runner MaxSize to 1 today so in-memory records cannot split across instances, and start the DynamoDB migration behind `store.py` (F01).
3. Create the six CloudWatch alarms (App Runner 5xx and latency, Lambda errors and throttles, SKIPPED proofs, unfiled receipts) routed to SNS, and set the OTEL endpoint (F04).
4. Give every Bedrock and AgentCore client explicit timeouts and retries, and wrap `read_plate` so a Bedrock failure keeps the allergy check and saves the meal for review (F05).
5. Attach a WAF web ACL to App Runner, give Tally its own scoped IAM role, and turn on CloudTrail, Config, GuardDuty and Security Hub (F10, F09, F08).

