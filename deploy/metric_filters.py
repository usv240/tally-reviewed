"""Turn Tally's metric lines into CloudWatch metrics on App Runner (review/before, F04).

The app prints CloudWatch Embedded Metric Format lines (src/tally/observability.py). Lambda extracts
those into metrics on its own. App Runner sends them to CloudWatch Logs and stops there: after the
first deploy the lines were in the application log group and the Tally/Proof namespace was empty,
so the proof-held and receipt-unfiled alarms could never fire. These metric filters do the
extraction on App Runner's application log group, with the same names and the `source` dimension
the alarms in deploy/guardrails/f04-alarms.yaml read.

    python -m deploy.metric_filters
"""

from __future__ import annotations

import boto3

REGION = "us-east-1"
NAMESPACE = "Tally/Proof"
METRICS = ("ProofHeld", "ProofChecked", "ReceiptUnfiled", "PlateUnread")

logs = boto3.client("logs", region_name=REGION)


def application_log_group(service: str = "tally") -> str:
    groups = logs.describe_log_groups(logGroupNamePrefix=f"/aws/apprunner/{service}/")["logGroups"]
    apps = [g["logGroupName"] for g in groups if g["logGroupName"].endswith("/application")]
    if not apps:
        raise SystemExit("no App Runner application log group yet; deploy the service first")
    return sorted(apps)[-1]


def main() -> int:
    group = application_log_group()
    for name in METRICS:
        logs.put_metric_filter(
            logGroupName=group, filterName=f"tally-{name}",
            filterPattern=f'{{ $.{name} = * && $.source = * }}',
            metricTransformations=[{"metricName": name, "metricNamespace": NAMESPACE,
                                    "metricValue": f"$.{name}", "unit": "Count",
                                    "dimensions": {"source": "$.source"}}])
        print(f"  {name}: filter on {group.rsplit('/', 2)[0]}/.../application")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
