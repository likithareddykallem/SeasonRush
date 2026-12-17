import boto3
from seasonrush import config


def stack_output(key: str) -> str:
    cf = boto3.client("cloudformation", region_name=config.AWS_REGION)
    for out in cf.describe_stacks(StackName=config.STACK_NAME)["Stacks"][0].get("Outputs", []):
        if out["OutputKey"] == key:
            return out["OutputValue"]
    raise SystemExit(
        f"Output {key} not found on {config.STACK_NAME}. Is the stack deployed in {config.AWS_REGION}?"
    )


def inbox_bucket() -> str:
    return config.INBOX_BUCKET or stack_output("InboxBucketName")
