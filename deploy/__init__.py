"""Deploy scripts. reasoning/deployed.json stores ARNs with <account> in place of the account id."""

import json
from pathlib import Path

DEPLOYED = Path(__file__).resolve().parent.parent / "reasoning" / "deployed.json"


def load_state() -> dict:
    """deployed.json with the caller's account id put back into every ARN."""
    if not DEPLOYED.exists():
        return {}
    text = DEPLOYED.read_text()
    if "<account>" in text:
        import boto3

        text = text.replace("<account>", boto3.client("sts").get_caller_identity()["Account"])
    return json.loads(text)


def save_state(state: dict) -> None:
    """Write deployed.json with the account id replaced, so the public file never carries it."""
    import boto3

    account = boto3.client("sts").get_caller_identity()["Account"]
    DEPLOYED.write_text(json.dumps(state, indent=2).replace(account, "<account>") + "\n")
