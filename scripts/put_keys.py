"""Copy the Plan B API keys from .env to SSM Parameter Store (encrypted), where the Lambdas read them.

python scripts/put_keys.py
"""

import os

import _bootstrap  # noqa: F401
import boto3
from seasonrush import config


def main() -> int:
    ssm = boto3.client("ssm", region_name=config.AWS_REGION)
    for name in ("GEMINI_API_KEY", "SARVAM_API_KEY", "ANTHROPIC_API_KEY"):
        value = os.environ.get(name, "").strip()
        if not value:
            print(f"-  {name}: not in .env, skipped")
            continue
        ssm.put_parameter(Name=f"/seasonrush/{name}", Value=value, Type="SecureString", Overwrite=True)
        print(f"✅ {name} -> /seasonrush/{name} ({config.AWS_REGION})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
