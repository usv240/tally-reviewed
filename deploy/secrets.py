"""Create or rotate Tally's two secrets in AWS Secrets Manager (review/before, F02, Critical).

The Well-Architected review found the key-signing secret and the shared sandbox key written in the
code, used live, and never rotated. Both defaults are in public git history, so both are rotated:
new random values are generated here and stored in Secrets Manager, never printed, never written to
disk. deploy/apprunner.py hands them to the container through RuntimeEnvironmentSecrets, and the
app refuses to start in production without them.

    python -m deploy.secrets          create both, or rotate both if they exist
    python -m deploy.secrets --grant  also let the App Runner instance role read them
"""

from __future__ import annotations

import json
import secrets
import sys

import boto3

from deploy.apprunner import INSTANCE_ROLE, REGION, SECRETS

sm = boto3.client("secretsmanager", region_name=REGION)


def put(name: str) -> str:
    value = secrets.token_urlsafe(32)
    try:
        arn = sm.describe_secret(SecretId=name)["ARN"]
        sm.put_secret_value(SecretId=name, SecretString=value)
        print(f"  {name}: rotated")
    except sm.exceptions.ResourceNotFoundException:
        arn = sm.create_secret(Name=name, SecretString=value,
                               Description="Tally, rotated after the Well-Architected review (F02)",
                               Tags=[{"Key": "project", "Value": "tally"}])["ARN"]
        print(f"  {name}: created")
    return arn


def grant(arns: list[str]) -> None:
    role = INSTANCE_ROLE.rsplit("/", 1)[-1]
    boto3.client("iam").put_role_policy(
        RoleName=role, PolicyName="TallyReadItsSecrets",
        PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [{
            "Sid": "ReadTallySecrets", "Effect": "Allow", "Action": "secretsmanager:GetSecretValue",
            "Resource": arns}]}))
    print(f"  {role}: may read {len(arns)} secrets")


if __name__ == "__main__":
    arns = [put(name) for name in SECRETS.values()]
    if "--grant" in sys.argv:
        grant(arns)
