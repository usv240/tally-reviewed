# Well-Architected guardrails: Tally, finding F04

Account <account>, Region us-east-1 | Source: review run 20261129T172244Z-t7q2, finding F04 ("AWS dependency failures are invisible") | 6 controls (0 preventive, 6 detective) plus their SNS notification path

Status: **deployed 2026-11-29** as the CloudFormation stack `wa-f04-tally-alarms` (us-east-1), after the account owner confirmed the plan and named the on-call address.

Verified on 2026-11-29:
- All six alarms exist and the topic is encrypted with its own KMS key.
- The proof-held path end to end: one `ProofHeld` datapoint with `source=live` (the test in G7 below) moved `wa-f04-proof-held` to ALARM four minutes later, at 21:24 UTC.
- Simulator holds arrive as `source=demo` and leave the alarm untouched.
- App Runner does not extract Embedded Metric Format the way Lambda does, so `deploy/metric_filters.py` creates the `Tally/Proof` metrics from the application log group. Without it, alarms 5 and 6 could not fire.
- The email subscription needs the recipient to click the confirmation link AWS sends; until then the topic delivers to no one.

Every BP ID comes from F04's BP list in `review/before/aws-well-architected-review-report.md`. All resources are named `wa-f04-*` and tagged `wa-best-practice`, `managed-by=aws-well-architected-review` and `owner`.

| Control | BP IDs | Kind | Enforcement | Resource (in `f04-alarms.yaml`) |
|---|---|---|---|---|
| App Runner 5xx | REL11-BP01 REL06-BP01 REL11-BP06 OPS06-BP01 | Detective | CloudWatch alarm | `wa-f04-apprunner-5xx` |
| App Runner latency p95 | PERF01-BP04 PERF01-BP03 OPS02-BP01 PERF05-BP01 REL06-BP03 | Detective | CloudWatch alarm | `wa-f04-apprunner-latency-p95` |
| Lambda errors | REL11-BP01 REL06-BP01 PERF02-BP02 OPS06-BP01 | Detective | CloudWatch alarm | `wa-f04-lambda-errors` |
| Lambda throttles | PERF02-BP02 REL11-BP06 REL06-BP03 OPS06-BP01 | Detective | CloudWatch alarm | `wa-f04-lambda-throttles` |
| Proofs held (was SKIPPED) | OPS01-BP03 OPS01-BP01 REL11-BP01 REL11-BP06 OPS06-BP01 | Detective | CloudWatch alarm (metric math) | `wa-f04-proof-held` |
| Receipts unfiled | OPS01-BP03 OPS01-BP01 REL06-BP01 OPS06-BP01 | Detective | CloudWatch alarm | `wa-f04-receipt-unfiled` |
| Notification path | REL06-BP03 REL11-BP06 OPS06-BP01 | Supports all six | SNS topic `wa-f04-tally-alarms`, SSE-KMS key `alias/wa-f04-tally-alarms`, one email subscriber | |

## Controls

All six alarms use 5-minute periods, `TreatMissingData: notBreaching` (no traffic is not a failure), and notify the topic on ALARM and on OK.

1. **wa-f04-apprunner-5xx**: `AWS/AppRunner 5xxStatusResponses` Sum >= 3 in one 5-minute period (ServiceName tally, ServiceID <service-id>). Baseline: zero 5xx in the 14 days to 2026-11-29. `/api/prove` answers 503 for a HELD proof on purpose (`src/tally/api.py:227`), so a proof outage raises this alarm and `wa-f04-proof-held` together.
2. **wa-f04-apprunner-latency-p95**: `RequestLatency` p95 > 20000 ms in 2 of 3 periods. The proof budget is 18 s (`src/tally/prove.py:294`); measured p95 over 14 days had a median of 4 ms and a worst 15-minute value of 12.5 s, so 20 s means a stall past the designed limit.
3. **wa-f04-lambda-errors**: `AWS/Lambda Errors` Sum >= 1 for `tally-prove-answer`. The handler returns 503 for a proof that cannot run (`lambda/handler.py:46-54`), so any Error is a crash or bug. Baseline: zero.
4. **wa-f04-lambda-throttles**: `Throttles` Sum >= 5 in 2 of 3 periods. Reserved concurrency is 5 on purpose, so a short burst is the cap working; sustained throttling is callers being turned away. The 2026-11-24 burst (24, 18, 46 throttles at 22:02, 22:12, 22:22 UTC) would have raised it.
5. **wa-f04-proof-held**: `Tally/Proof ProofHeld`, `FILL(source=live, 0) + FILL(source=lambda, 0)` >= 1. Emitted at `src/tally/tools/prove.py:38` (live) and `lambda/handler.py:50-53` (lambda). `source=demo`, the public outage simulator (`src/tally/demo.py:86`), is not queried and cannot page.
6. **wa-f04-receipt-unfiled**: `Tally/Proof ReceiptUnfiled` (source=live) Sum >= 1. Already emitted in the `except` branch of `ledger.file()` (`src/tally/ledger.py:79`) with dimension sets [source] and [source, reason]; source is always `live` there because the demo never files receipts. No change to `ledger.py` is needed.

The topic is encrypted with a customer managed key (CloudWatch cannot publish to a topic encrypted with `alias/aws/sns`). Its policy lets only `cloudwatch.amazonaws.com` publish, with `aws:SourceAccount` set to this account and `aws:SourceArn` limited to `wa-f04-*` alarms, and denies publishing without TLS. Its only subscriber is the `OnCallEmail` parameter, which has no default.

## Before deploying

- **Redeploy the app and the Lambda first.** The running App Runner image was last updated 2026-09-04 and the `Tally/Proof` namespace has no metrics yet. Until code that emits EMF is running, alarms 5 and 6 stay OK whatever happens.
- **Confirm that App Runner extracts EMF.** CloudWatch Logs extracts EMF lines automatically, and the App Runner docs do not say anything specific about it. After the redeploy, make one real proof call and run `aws cloudwatch list-metrics --namespace Tally/Proof --region us-east-1`. `ProofChecked` with `source=live` should appear. If it does not, alarms 5 and 6 cannot fire.
- The account owner names the on-call address and confirms the plan below.

## Deploy (after confirmation)

```
aws cloudformation validate-template --template-body file://deploy/guardrails/f04-alarms.yaml --region us-east-1

aws cloudformation deploy --template-file deploy/guardrails/f04-alarms.yaml --stack-name wa-f04-tally-alarms --region us-east-1 --parameter-overrides OnCallEmail=<address the owner named> --tags managed-by=aws-well-architected-review wa-finding=F04 --no-execute-changeset

aws cloudformation describe-change-set --stack-name wa-f04-tally-alarms --change-set-name <name printed by deploy> --region us-east-1

aws cloudformation execute-change-set --stack-name wa-f04-tally-alarms --change-set-name <name printed by deploy> --region us-east-1
aws cloudformation wait stack-create-complete --stack-name wa-f04-tally-alarms --region us-east-1
```

The subscriber must click the confirmation email. Check with `aws sns list-subscriptions-by-topic --topic-arn <AlarmTopicArn output> --region us-east-1`: the subscription ARN must not be `PendingConfirmation`.

## Test

- **Demo never pages (negative check):** `aws cloudwatch put-metric-data --region us-east-1 --namespace Tally/Proof --metric-name ProofHeld --dimensions source=demo --value 1 --unit Count`. Wait 10 minutes, then confirm `wa-f04-proof-held` is still OK.
- **Proof held:** `aws cloudwatch put-metric-data --region us-east-1 --namespace Tally/Proof --metric-name ProofHeld --dimensions source=live --value 1 --unit Count`. Then poll `aws cloudwatch describe-alarms --region us-east-1 --alarm-names wa-f04-proof-held --query "MetricAlarms[0].StateValue"` until it shows `ALARM`, and confirm the email arrives. Repeat with `source=lambda`.
- **Receipt unfiled:** the same with `--metric-name ReceiptUnfiled --dimensions source=live`, polling `wa-f04-receipt-unfiled`.
- **AWS metrics (alarms 1 to 4):** there is no safe way to make production fail on purpose, so these use `aws cloudwatch set-alarm-state --region us-east-1 --alarm-name <name> --state-value ALARM --state-reason "wa guardrail action test"`. This tests only the SNS delivery, not the alarm condition, and the condition is reported as not verified. A real throttle burst against the Function URL would verify alarm 4, but it spends Bedrock calls and refuses real callers, so do it only if the owner agrees.

The test datapoints stay in the `Tally/Proof` metric history and cannot be deleted.

## Rollback

```
aws cloudformation delete-stack --stack-name wa-f04-tally-alarms --region us-east-1
aws cloudformation wait stack-delete-complete --stack-name wa-f04-tally-alarms --region us-east-1
```

This removes the alarms, the topic, the subscription and the alias. The KMS key enters a 30-day pending deletion, which `aws kms cancel-key-deletion` can undo.

## Not covered

- Other F04 recommendations that an alarm cannot implement: the OTEL endpoint and X-Ray (OPS01-BP04, OPS02-BP05), a `/api/health` that checks dependencies, and alarm-driven rollback or recovery (REL13-BP05, REL07-BP02). Recovery needs the F06 pipeline.
- REL06-BP06 (review monitoring scope) is a process: revisit these thresholds monthly against real traffic.
- If the app stops emitting EMF, the custom-metric alarms stay OK. At this traffic level an absence alarm on `ProofChecked` would be noise.
- A ledger that is switched off (`TALLY_LEDGER_BUCKET` unset) emits nothing, because `ledger.file()` is never called (`src/tally/tools/prove.py:66`).
- `PlateUnread` (Bedrock vision failures) and AgentCore fallbacks are not among F04's six alarms.
