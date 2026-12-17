"""Lambda for IngestWorkflow steps. The state machine passes {"step": ..., "state": {...}}."""

from seasonrush import aws_deps
from seasonrush.pipeline import STEPS


def handler(event, context):
    return STEPS[event["step"]](aws_deps.build(), event["state"])
