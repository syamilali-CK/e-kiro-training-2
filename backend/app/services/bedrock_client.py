"""Factory for the Bedrock runtime client.

The only place that creates an AWS client, and the only service used is
bedrock-runtime. No credentials are passed: boto3 finds AWS_BEARER_TOKEN_BEDROCK
in the process environment by itself, so the key never enters code or settings values.
"""

import boto3
from botocore.config import Config

from app.config import Settings


def make_bedrock_client(settings: Settings):
    timeout = settings.BEDROCK_TIMEOUT_SECONDS
    config = Config(
        connect_timeout=timeout,
        read_timeout=timeout,
        retries={"max_attempts": 1, "mode": "standard"},
    )
    return boto3.client("bedrock-runtime", region_name=settings.AWS_REGION, config=config)
