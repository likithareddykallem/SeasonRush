"""API keys for the non-AWS providers: an environment variable locally, SSM Parameter Store in Lambda.

Keys are never put in the CDK template or in Lambda environment variables; only the parameter name is.
"""

import functools
import os

from seasonrush import config


class MissingKey(RuntimeError):
    pass


@functools.cache
def api_key(env_name: str) -> str:
    """api_key("SARVAM_API_KEY") -> env var, else SecureString /seasonrush/SARVAM_API_KEY."""
    value = os.environ.get(env_name, "").strip()
    if value:
        return value
    if config.KEYS_PREFIX:
        import boto3

        ssm = boto3.client("ssm", region_name=config.AWS_REGION)
        r = ssm.get_parameter(Name=f"{config.KEYS_PREFIX}{env_name}", WithDecryption=True)
        return r["Parameter"]["Value"].strip()
    raise MissingKey(f"{env_name} is not set: add it to .env in the project folder")
