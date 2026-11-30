"""Create or update the tally App Runner service, idempotently.

One long running container, so the demo's in-memory state is shared by everyone who opens the link.
That is the reason this is App Runner and not Lambda: with Lambda, two judges pressing the same step
would land on different instances holding different days.

The service is pinned to the image digest that is in ECR right now, not to the :latest tag. Pushing
a new image to the same tag does not change the service's image identifier, so App Runner treats the
update as a no-op and silently keeps serving the old build. Pinning the digest makes the deploy
real, and start_deployment forces the rollout either way.

    python -m deploy.apprunner        (from the repository root, with AWS credentials)
"""


import sys
import time

import boto3

REGION = "us-east-1"
ACCOUNT = boto3.client("sts").get_caller_identity()["Account"]
ACCESS_ROLE = f"arn:aws:iam::{ACCOUNT}:role/AppRunnerECRAccessRole"
INSTANCE_ROLE = f"arn:aws:iam::{ACCOUNT}:role/AgentsForHumansBedrockRole"
REGISTRY = f"{ACCOUNT}.dkr.ecr.{REGION}.amazonaws.com"

ar = boto3.client("apprunner", region_name=REGION)

def _prove_env() -> dict:
    """The guardrail the prove_answer tool calls, from the build's record. Absent, proving is off."""
    import json
    from pathlib import Path

    f = Path(__file__).resolve().parent.parent / "reasoning" / "deployed.json"
    if not f.exists():
        return {"TALLY_PROVE": "off"}
    d = json.loads(f.read_text())
    env = {"TALLY_PROVE": "on", "TALLY_GUARDRAIL_ID": d["guardrail_id"],
           "TALLY_GUARDRAIL_VERSION": str(d["guardrail_version"])}
    if d.get("ledger_bucket"):
        env["TALLY_LEDGER_BUCKET"] = d["ledger_bucket"]
    return env


SERVICES = {
    "tally": {
        "env": {"AWS_REGION": REGION, "TALLY_USE_AGENTCORE": "1", "TALLY_ENV": "production",
                "TALLY_VISION_MODEL": "us.anthropic.claude-sonnet-4-6",
                "TALLY_FAST_MODEL": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
                **_prove_env()},
        "cpu": "1 vCPU", "memory": "2 GB",
    },
}


# F02 (review/before, Critical): both secrets live in AWS Secrets Manager and reach the container as
# RuntimeEnvironmentSecrets. The app refuses to start in production without them (keys.py). Create
# them once with deploy/secrets.py; the instance role needs secretsmanager:GetSecretValue on both.
SECRETS = {"TALLY_KEY_SECRET": "tally/key-signing-secret", "TALLY_SANDBOX_KEY": "tally/sandbox-key"}

# F01's interim step (review/before, Critical): "until then pin App Runner MaxSize to 1". Records,
# held questions and pending meals live in one container's memory, so a second instance would hold
# a different day. Durable state is the next step.
SCALING_NAME = "tally-single"


def secret_arns() -> dict:
    sm = boto3.client("secretsmanager", region_name=REGION)
    return {env: sm.describe_secret(SecretId=name)["ARN"] for env, name in SECRETS.items()}


def single_instance_scaling() -> str:
    for page in [ar.list_auto_scaling_configurations(AutoScalingConfigurationName=SCALING_NAME,
                                                       LatestOnly=True)]:
        for c in page.get("AutoScalingConfigurationSummaryList", []):
            return c["AutoScalingConfigurationArn"]
    r = ar.create_auto_scaling_configuration(AutoScalingConfigurationName=SCALING_NAME,
                                             MinSize=1, MaxSize=1, MaxConcurrency=100)
    return r["AutoScalingConfiguration"]["AutoScalingConfigurationArn"]


def image_digest(repo: str, tag: str = "latest") -> str:
    """Pin to the digest that is actually in ECR right now."""
    ecr = boto3.client("ecr", region_name=REGION)
    r = ecr.describe_images(repositoryName=repo, imageIds=[{"imageTag": tag}])
    return r["imageDetails"][0]["imageDigest"]


def existing(name: str):
    token = None
    while True:
        kw = {"NextToken": token} if token else {}
        page = ar.list_services(**kw)
        for s in page["ServiceSummaryList"]:
            if s["ServiceName"] == name:
                return s
        token = page.get("NextToken")
        if not token:
            return None


def source_config(image: str, spec: dict) -> dict:
    return {
        "ImageRepository": {
            "ImageIdentifier": image,
            "ImageRepositoryType": "ECR",
            "ImageConfiguration": {"Port": "8080", "RuntimeEnvironmentVariables": spec["env"],
                                   "RuntimeEnvironmentSecrets": secret_arns()},
        },
        "AutoDeploymentsEnabled": False,
        "AuthenticationConfiguration": {"AccessRoleArn": ACCESS_ROLE},
    }


def wait_ready(arn: str, name: str, minutes: int = 20) -> str:
    deadline = time.time() + minutes * 60
    last = ""
    while time.time() < deadline:
        s = ar.describe_service(ServiceArn=arn)["Service"]
        status = s["Status"]
        if status != last:
            print(f"  {name}: {status}")
            last = status
        if status == "RUNNING":
            return s["ServiceUrl"]
        if status in ("CREATE_FAILED", "DELETE_FAILED"):
            return ""
        time.sleep(20)
    print(f"  {name}: still {last} after {minutes} minutes")
    return ""


def deploy(name: str, spec: dict) -> tuple[str, str]:
    digest = image_digest(name)
    image = f"{REGISTRY}/{name}@{digest}"
    print(f"  {name}: {digest[:19]}")

    found = existing(name)
    if found and found["Status"] not in ("DELETED", "DELETE_FAILED"):
        arn = found["ServiceArn"]
        wait_ready(arn, name)  # cannot update a service mid-operation
        ar.update_service(ServiceArn=arn, SourceConfiguration=source_config(image, spec),
                          AutoScalingConfigurationArn=single_instance_scaling())
        print(f"  {name}: updating")
        wait_ready(arn, name)
        try:
            ar.start_deployment(ServiceArn=arn)
            print(f"  {name}: deployment started")
        except Exception as exc:
            print(f"  {name}: start_deployment said {type(exc).__name__}")
        return arn, name

    r = ar.create_service(
        ServiceName=name,
        SourceConfiguration=source_config(image, spec),
        InstanceConfiguration={"Cpu": spec["cpu"], "Memory": spec["memory"],
                               "InstanceRoleArn": INSTANCE_ROLE},
        HealthCheckConfiguration={"Protocol": "HTTP", "Path": "/api/health", "Interval": 20,
                                  "Timeout": 15, "HealthyThreshold": 1, "UnhealthyThreshold": 5},
        NetworkConfiguration={"IngressConfiguration": {"IsPubliclyAccessible": True}},
        AutoScalingConfigurationArn=single_instance_scaling(),
        Tags=[{"Key": "project", "Value": "agents-for-humans-hackathon"}],
    )
    print(f"  {name}: creating")
    return r["Service"]["ServiceArn"], name


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 else None
    arns = {}
    for name, spec in SERVICES.items():
        if only and name != only:
            continue
        arn, _ = deploy(name, spec)
        arns[name] = arn

    print("\nwaiting for the rollout")
    for name, arn in arns.items():
        url = wait_ready(arn, name)
        if url:
            print(f"  {name}: https://{url}")
