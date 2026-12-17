"""Deps wired to real AWS (used inside Lambda). Clients are created once per container."""

import functools
import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import boto3
from botocore.config import Config

from seasonrush import config
from seasonrush.pipeline import Deps
from seasonrush.store import DynamoStore
from seasonrush.transcribe import transcribe


def today() -> date:
    if config.TODAY:
        return date.fromisoformat(config.TODAY)
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


@functools.cache
def _s3():
    # Regional virtual-host URLs so the browser's PUT works with the bucket CORS rule.
    return boto3.client(
        "s3",
        region_name=config.AWS_REGION,
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


@functools.cache
def _claude():
    from seasonrush.extract import make_client

    return make_client()


@functools.cache
def build() -> Deps:
    ddb = boto3.resource("dynamodb", region_name=config.AWS_REGION)
    bucket = config.INBOX_BUCKET
    sfn = boto3.client("stepfunctions", region_name=config.AWS_REGION)

    def presign_put(key: str, content_type: str) -> str:
        return _s3().generate_presigned_url(
            "put_object",
            Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=900,
        )

    def read_blob(key: str) -> bytes:
        return _s3().get_object(Bucket=bucket, Key=key)["Body"].read()

    def run_transcribe(key: str) -> dict:
        return transcribe(
            bucket,
            key,
            transcribe_client=boto3.client("transcribe", region_name=config.AWS_REGION),
            s3_client=_s3(),
        )

    def start_ingest(state: dict) -> None:
        sfn.start_execution(
            stateMachineArn=config.STATE_MACHINE_ARN, name=state["orderId"], input=json.dumps(state)
        )

    return Deps(
        store=DynamoStore(ddb.Table(config.SHOPS_TABLE), ddb.Table(config.ORDERS_TABLE)),
        today=today,
        claude=_claude,
        read_blob=read_blob,
        transcribe=run_transcribe,
        presign_put=presign_put,
        start_ingest=start_ingest,
    )
