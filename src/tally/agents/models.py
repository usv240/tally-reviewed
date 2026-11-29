"""Model selection. Ids are configuration, never hard-coded in agent code."""

from __future__ import annotations

import os

from botocore.config import Config
from strands.models import BedrockModel

REGION = os.environ.get("AWS_REGION", "us-east-1")

# The Well-Architected review (review/before, F05) found every Bedrock client on SDK-default timeouts
# and retries. Each model client now has explicit ones: a connect timeout, a read timeout sized for a
# streamed model turn, and standard-mode retries with a small cap, so one slow call cannot hold a
# provider for minutes. The proof client has its own, tighter settings in tally/prove.py.
MODEL_CONNECT_TIMEOUT_S = 3
MODEL_READ_TIMEOUT_S = 60
MODEL_MAX_ATTEMPTS = 3


def client_config() -> Config:
    return Config(connect_timeout=MODEL_CONNECT_TIMEOUT_S, read_timeout=MODEL_READ_TIMEOUT_S,
                  retries={"mode": "standard", "total_max_attempts": MODEL_MAX_ATTEMPTS})

# Verified against this account in us-east-1 on 4 September 2026.
VISION_MODEL = os.environ.get("TALLY_VISION_MODEL", "us.anthropic.claude-sonnet-4-6")
REASONING_MODEL = os.environ.get("TALLY_REASONING_MODEL", "us.anthropic.claude-sonnet-4-6")
FAST_MODEL = os.environ.get("TALLY_FAST_MODEL", "us.anthropic.claude-haiku-4-5-20251001-v1:0")


def vision_model() -> BedrockModel:
    """Reads a plate. Temperature 0, because the same photograph should give the same record."""
    return BedrockModel(model_id=VISION_MODEL, region_name=REGION, boto_client_config=client_config(),
                         temperature=0, max_tokens=1500)


def reasoning_model() -> BedrockModel:
    return BedrockModel(model_id=REASONING_MODEL, region_name=REGION, boto_client_config=client_config(),
                         temperature=0.2, max_tokens=2000)


def fast_model() -> BedrockModel:
    """Attendance parsing and short confirmations, where latency is what the provider feels."""
    return BedrockModel(model_id=FAST_MODEL, region_name=REGION, boto_client_config=client_config(),
                         temperature=0, max_tokens=800)
