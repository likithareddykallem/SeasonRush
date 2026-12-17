"""Lambda for the HTTP API. Routing and logic live in seasonrush.api."""

from seasonrush import api, aws_deps


def handler(event, context):
    return api.handle(aws_deps.build(), event)
