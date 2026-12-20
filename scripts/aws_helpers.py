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


def transcribe_file(path) -> dict:
    """Voice note on disk -> transcript, with whichever speech-to-text provider is configured."""
    from seasonrush.transcribe import transcribe, upload_key

    if config.STT_PROVIDER != "transcribe":
        from seasonrush.stt import transcribe_hosted

        return transcribe_hosted(path.read_bytes(), path.name)
    bucket, key = inbox_bucket(), upload_key(path.name)
    s3 = boto3.client("s3", region_name=config.AWS_REGION)
    s3.upload_file(str(path), bucket, key)
    tc = boto3.client("transcribe", region_name=config.AWS_REGION)
    return transcribe(bucket, key, transcribe_client=tc, s3_client=s3)
