"""Lambda for the morning plan: EventBridge Scheduler at 07:00 Asia/Kolkata, or POST /morning."""

from seasonrush import aws_deps
from seasonrush.pipeline import run_morning


def handler(event, context):
    m = run_morning(aws_deps.build())
    return {"date": m["date"], "by": m["by"], "audio": bool(m.get("audio_key"))}
