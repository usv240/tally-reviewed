# How the review was run: tool calls from the Claude Code transcripts

Extracted from the Claude Code session logs of the two review runs (local paths replaced with `<repo>`). Each run was a Claude Code agent that loaded the published `aws-well-architected-review` skill from the AWS MCP Server (Agent Toolkit for AWS) and followed it; the skill itself fanned out to reviewer shards, which read the framework live with `read_documentation`.

| | Run 1 (`review/before/`) | Run 2 (`review/after/`) |
|---|---|---|
| Started (UTC) | 2026-11-29T17:20:30 | 2026-11-29T21:23:09 |
| `retrieve_skill` calls | 12 | 13 |
| `read_documentation` calls | 73 | 28 |
| `search_documentation` calls | 1 | 1 |
| `run_script` calls (read-only live facts) | 1 | 8 |
| Distinct framework pages read | 262 | 92 |

## A note on run 1's brief

I already suspected the proof path, and the brief says so: it names the place in `src/tally/tools/prove.py` where an exception became SKIPPED, and asks the skill to report it only if its own evaluation found it. It did, independently, in 7 of its 69 reviewer shards (S01, S03, S06, S07, S09, S18, S21 cite `tools/prove.py:153-170`), and it went further than I had:

- It ranked the issue in its Do First quadrant as F04 and F05.
- Its trade-off 2 gave the design brief.
- It found four things I had not: the HTTP 500 on an unreadable plate, the untimed Bedrock clients, one lock across every request, and no alarms at all.
- It also found F02, the hardcoded signing secret.

## Run 1: the brief

```
Run the AWS Agent Toolkit "aws-well-architected-review" skill, exactly as published, against the project at:

<parent>\tally-reviewed

This is for a hackathon whose rules require that the review be performed with the Agent Toolkit Well-Architected Review skill itself, not a general review from your own knowledge. So the skill's procedure is the authority here; follow it step by step.

How to get the skill: it is not installed locally. Load the AWS MCP tools with ToolSearch (query "+aws retrieve_skill" or select:mcp__aws-mcp__aws___retrieve_skill,mcp__aws-mcp__aws___read_documentation,mcp__aws-mcp__aws___search_documentation,mcp__aws-mcp__aws___run_script), then call retrieve_skill for "aws-well-architected-review" and fetch each referenced file (references/*.md, assets/report-template.md, assets/output-schema.json) through retrieve_skill's file parameter as the skill instructs. If retrieve_skill is unavailable, fetch the files from https://raw.githubusercontent.com/aws/agent-toolkit-for-aws/main/skills/core-skills/aws-well-architected-review/ (SKILL.md, then the references and assets it names). Record which retrieval method you used.

Scope answers to give the skill (it asks for these; do not pause to ask me):
- Workload: "Tally", a hands-free agent for home child care providers in the USDA Child and Adult Care Food Program (CACFP). It reads a plate photo, takes attendance from one sentence, checks meal-pattern rules and allergies, writes the meal record, and computes the monthly claim. Its prove_answer tool checks the agent's answers to rule questions against 7 CFR 226.20 using Amazon Bedrock Guardrails Automated Reasoning checks before the provider hears them.
- Runs on AWS App Runner (one container, us-east-1), Amazon Bedrock (Claude via Strands Agents SDK), Bedrock AgentCore Memory and Code Interpreter, an S3 ledger, plus a standalone AWS Lambda with a Function URL (lambda/template.yaml, AWS SAM) that exposes prove_answer to other agents.
- Directories: the whole repo; the key ones are src/tally, lambda, deploy, web, evals, tests, rules, reasoning.
- Business criticality: high (it handles children's allergy data and money a small business is reimbursed by a federal program).
- Mode: Full review, every pillar, every best practice in the live framework. Do not downgrade to quick.
- Pain point (optional, state it as the user's concern, not a conclusion): "We want to know where the build is weakest, especially what happens when an AWS dependency fails."
- AWS account access: the AWS MCP server is configured with the default profile (account <account>, where Tally is deployed, us-east-1). If the skill's live-inventory step uses the account, it must be READ-ONLY. Make no changes to any AWS resource. Do not run the guardrails path and do not deploy anything.

Where the outputs go: the skill writes its report and evidence ledger in the working directory. Use <parent>\tally-reviewed as the working directory for those files (aws-well-architected-review-report.md and the aws-well-architected-review-ledger/ folder). Also ask for the machine-readable JSON output (aws-well-architected-review.json), since we need to compare a second run against this one later. Do not modify any project source file. Do not commit anything to git.

When the review is complete, your final message to me must contain:
1. The retrieval method, run id, start time and the Review Integrity line from the Coverage Audit, and pages read out of in-scope.
2. The pillar scorecard.
3. Every Critical and High finding, each with its best-practice ID exactly as the report gives it, the evidence file and line, and the recommendation, in the report's own words where short.
4. The Medium findings as one line each with IDs.
5. Whether the report names anything about what happens when the Bedrock Automated Reasoning or guardrail call fails (for example in src/tally/tools/prove.py around line 156 to 170, where an exception becomes verdict SKIPPED and the agent is told to answer anyway), and under which best-practice ID. Report this only if the skill's own evaluation produced it; do not add it yourself.
6. The Eisenhower "Do First" list.
7. The full paths of every file the run wrote.

If the run must stop early, deliver the PARTIAL report as the skill specifies and tell me exactly what coverage was reached.
```

## Run 1: the skill, loaded from the AWS MCP Server

| Time (UTC) | Call |
|---|---|
| 17:20:30 | `retrieve_skill {"skill_name": "aws-well-architected-review"}` |
| 17:20:44 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/security-considerations.md"}` |
| 17:20:44 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/review-modes.md"}` |
| 17:20:44 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/discovery-procedure.md"}` |
| 17:20:44 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/phase-live-inventory.md"}` |
| 17:20:44 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/evaluation-procedure.md"}` |
| 17:20:44 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/bounded-execution.md"}` |
| 17:21:42 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/risk-assessment.md"}` |
| 17:21:42 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/lens-guidance.md"}` |
| 17:21:42 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/structured-output.md"}` |
| 17:21:42 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "assets/report-template.md"}` |
| 17:21:42 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "assets/output-schema.json"}` |

## Run 2: the brief

```
Run the AWS Agent Toolkit "aws-well-architected-review" skill, exactly as published, a second time against the project at <parent>\tally-reviewed (branch main, HEAD is the fixed build). This is for a hackathon whose rules require the review to be performed with the Agent Toolkit skill itself, not a general review; the skill's procedure is the authority.

Load the skill with ToolSearch (select:mcp__aws-mcp__aws___retrieve_skill,mcp__aws-mcp__aws___read_documentation,mcp__aws-mcp__aws___search_documentation,mcp__aws-mcp__aws___run_script), call retrieve_skill for "aws-well-architected-review", and fetch every referenced file through retrieve_skill's file parameter. Record the retrieval method.

Scope to give the skill (do not pause to ask me):
- Workload: "Tally", a hands-free agent for home child care providers in the USDA food program; its prove_answer tool checks the agent's rule answers against 7 CFR 226.20 with Amazon Bedrock Guardrails Automated Reasoning checks. Runs on AWS App Runner (service "tally", us-east-1), Amazon Bedrock via the Strands Agents SDK, AgentCore Memory and Code Interpreter, an S3 Object Lock ledger, and a Lambda Function URL (tally-prove-answer, AWS SAM).
- Mode: pillar-scoped, Reliability and Operational Excellence, every best practice in those two pillars from the live framework. Not quick mode.
- Business criticality: high.
- Directories: the whole repo. IMPORTANT: exclude the folder review/ from the workload evidence: it holds the output of the first review run, and reading it would contaminate this run. The second run must judge the code and the live account only.
- Context to state as the user's description (the skill marks unverified description as such): "Since the last review we changed how the build handles AWS dependency failures, added alarms and moved secrets to Secrets Manager. Judge what the code and the account show now."
- AWS account access: the default profile reaches the account where Tally runs. READ-ONLY only: Describe, List, Get. Make no changes. Do not run the guardrails path. Do not deploy anything.

Outputs: put the report, the evidence ledger and the JSON output (ask for the machine-readable JSON, same schema as before) in <parent>\tally-reviewed\review\after\ (use that as the working directory for the skill's files: aws-well-architected-review-report.md, aws-well-architected-review-ledger/, aws-well-architected-review.json). Replace the AWS account id with <account> in those files when the run is complete; that is the only edit allowed to them. Do not modify source files. Do not commit to git. If parallel reader workers are allowed by the skill, run them in waves small enough that a dropped connection loses little, and make sure progress is on disk between waves.

Final message: the retrieval method, run id, start time, the Review Integrity line and pages read of in-scope; the scorecard for the two pillars; every finding with its severity; and, for these best practices specifically, the status and risk this run gave each, with its evidence line: REL05-BP01, REL05-BP03, REL05-BP04, REL05-BP05, REL05-BP06, REL05-BP07, REL04-BP01, REL06-BP01, REL06-BP03, REL11-BP01, REL11-BP06, OPS01-BP03, OPS02-BP01, OPS06-BP01. Then the paths of every file written.
```

## Run 2: the skill, loaded from the AWS MCP Server

| Time (UTC) | Call |
|---|---|
| 21:23:09 | `retrieve_skill {"skill_name": "aws-well-architected-review"}` |
| 21:23:25 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/security-considerations.md"}` |
| 21:23:25 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/review-modes.md"}` |
| 21:23:25 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/discovery-procedure.md"}` |
| 21:23:25 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/phase-live-inventory.md"}` |
| 21:23:25 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/evaluation-procedure.md"}` |
| 21:23:25 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/bounded-execution.md"}` |
| 21:23:56 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/risk-assessment.md"}` |
| 21:23:57 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/lens-guidance.md"}` |
| 21:23:57 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "assets/report-template.md"}` |
| 21:23:58 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/structured-output.md"}` |
| 21:23:59 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "assets/output-schema.json"}` |
| 21:23:59 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/guardrails.md"}` |

## The guardrails path (F04 alarms)

A separate Claude Code session on 29 November followed the skill's guardrails path for F04 and generated `deploy/guardrails/f04-alarms.yaml`. Its AWS MCP Server calls:

| Time (UTC) | Call |
|---|---|
| 19:13:59 | `search_documentation {"search_phrase": "aws-well-architected-review guardrails", "topics": "['agent_skills']"}` |
| 19:14:10 | `retrieve_skill {"skill_name": "aws-well-architected-review"}` |
| 19:14:22 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/guardrails.md"}` |
| 19:14:22 | `retrieve_skill {"skill_name": "aws-well-architected-review", "file": "references/security-considerations.md"}` |
| 19:17:20 | `run_script {"code": "(read-only CloudWatch, SNS and App Runner queries; omitted)"}` |
| 19:20:07 | `search_documentation {"search_phrase": "App Runner CloudWatch metrics 5xxStatusResponses RequestLatency ServiceName ServiceID dimensions", "topics": "['reference_documentation']", "` |
| 19:20:07 | `search_documentation {"search_phrase": "embedded metric format PutLogEvents x-amzn-logs-format json/emf header automatically extract metrics", "topics": "['general']", "limit": "3"}` |
| 19:20:18 | `search_documentation {"search_phrase": "App Runner embedded metric format application logs custom metrics", "limit": "4"}` |
| 19:21:14 | `run_script {"code": "(read-only CloudWatch, SNS and App Runner queries; omitted)"}` |
| 19:23:12 | `read_documentation {"requests": "[{'url': 'https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Gen"}` |
| 19:23:19 | `read_documentation {"requests": "[{'url': 'https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Man"}` |
| 19:24:22 | `search_documentation {"search_phrase": "App Runner application logs stdout CloudWatch Logs log group embedded metric format support", "topics": "['troubleshooting', 'general']", "li` |
| 19:25:24 | `search_documentation {"search_phrase": "embedded metric format logs generated by Lambda automatically; PutLogEvents header x-amzn-logs-format json/emf", "topics": "['reference_docum` |
| 19:25:56 | `read_documentation {"requests": "[{'url': 'https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Gen"}` |
| 19:27:31 | `run_script {"code": "(read-only CloudWatch, SNS and App Runner queries; omitted)"}` |
| 19:27:48 | `run_script {"code": "(read-only CloudWatch, SNS and App Runner queries; omitted)"}` |
| 19:30:38 | `search_documentation {"search_phrase": "AWS::CloudWatch::Alarm Tags property EvaluateLowSampleCountPercentile Metrics MetricDataQuery", "topics": "['cloudformation']", "limit": "3"}` |
| 19:30:38 | `search_documentation {"search_phrase": "CloudWatch alarm encrypted SNS topic customer managed KMS key policy cloudwatch.amazonaws.com kms:Decrypt kms:", "limit": "3"}` |
| 19:32:53 | `run_script {"code": "(read-only CloudWatch, SNS and App Runner queries; omitted)"}` |
| 19:35:48 | `read_documentation {"requests": "[{'url': 'https://docs.aws.amazon.com/apprunner/latest/dg/monitor-cw.html', 'max_length': 4000, 'start_index':"}` |
| 19:36:01 | `search_documentation {"search_phrase": "App Runner custom metrics embedded metric format stdout extracted", "topics": "['general', 'troubleshooting']", "limit": "4"}` |
| 19:36:09 | `run_script {"code": "(read-only CloudWatch, SNS and App Runner queries; omitted)"}` |
