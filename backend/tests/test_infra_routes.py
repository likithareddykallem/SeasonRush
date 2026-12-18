from pathlib import Path

from seasonrush import api

STACK = Path(__file__).resolve().parents[2] / "infra" / "stacks" / "seasonrush_stack.py"


def test_every_api_route_is_deployed():
    src = STACK.read_text(encoding="utf-8")
    for route in api.ROUTES:
        method, path = route.split(" ", 1)
        assert f'("{method}", "{path}")' in src, f"{route} missing from the HTTP API in the CDK stack"
