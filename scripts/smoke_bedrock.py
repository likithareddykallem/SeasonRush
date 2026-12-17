"""Hour-1 check: can we call Claude on Bedrock (Mantle) with structured output, like extraction does?

python scripts/smoke_bedrock.py
BEDROCK_REGION=ap-south-1 python scripts/smoke_bedrock.py
python scripts/smoke_bedrock.py anthropic.claude-sonnet-5-5
"""

import json
import sys

import _bootstrap  # noqa: F401
import anthropic
from seasonrush import config
from seasonrush.extract import make_client

MODELS = sys.argv[1:] or ["anthropic.claude-opus-5-5", "anthropic.claude-sonnet-5-5"]
SCHEMA = {
    "type": "object",
    "properties": {"item": {"type": "string"}, "qty": {"type": "integer"}, "date": {"type": "string"}},
    "required": ["item", "qty", "date"],
    "additionalProperties": False,
}


def check(client, model: str) -> bool:
    print(f"\n=== {model} (region {config.BEDROCK_REGION}) ===")
    try:
        r = client.messages.create(
            model=model,
            max_tokens=2000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": "Extract: 'రెండు బ్లౌజులు 22 డిసెంబర్ 2026 కి కావాలి'"}],
        )
    except anthropic.APIStatusError as e:
        print(f"FAIL: HTTP {e.status_code}: {e.message}")
        if e.status_code in (401, 403):
            print("  -> Check AWS credentials and Bedrock > Model access for this model.")
        elif e.status_code in (400, 404):
            print("  -> Model ID not available in this region, or a parameter isn't supported here.")
        return False
    except anthropic.APIConnectionError as e:
        print(f"FAIL: cannot reach bedrock-mantle in {config.BEDROCK_REGION}: {e}")
        return False
    texts = [b.text for b in r.content if b.type == "text"]
    print(f"OK   stop_reason={r.stop_reason} blocks={[b.type for b in r.content]}")
    if texts:
        print(f"     JSON: {json.loads(texts[-1])}")
    return bool(texts)


def main() -> int:
    client = make_client()
    res = {m: check(client, m) for m in MODELS}
    print("\nSummary:")
    for m, ok in res.items():
        print(f"  {'WORKS ' if ok else 'BROKEN'}  {m}")
    if config.EXTRACT_MODEL in res and not res[config.EXTRACT_MODEL]:
        print(f"\n{config.EXTRACT_MODEL} didn't work. Set EXTRACT_MODEL to one that does.")
    return 0 if any(res.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
