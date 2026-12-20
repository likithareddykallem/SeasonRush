"""Settings. Every value can be overridden with an environment variable."""

import os

BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-1")
AWS_REGION = os.environ.get("SEASONRUSH_REGION", os.environ.get("AWS_REGION", "ap-south-1"))

# Providers. The defaults are the AWS ones; Plan B (docs/PLAN_B.md) is for accounts where they're blocked.
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "bedrock")  # bedrock | gemini | anthropic
STT_PROVIDER = os.environ.get("STT_PROVIDER", "transcribe")  # transcribe | gemini | sarvam
SARVAM_MODEL = os.environ.get("SARVAM_MODEL", "saaras:v4")
# Free tier (checked Dec 2026). Tried in order, the fast one first (3 s, not 16 s): each model has its own free limit.
GEMINI_MODELS = os.environ.get(
    "GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash"
).split(",")
KEYS_PREFIX = os.environ.get("KEYS_PREFIX", "")  # SSM path for API keys, set in Lambda


def model_id(name: str, provider: str = LLM_PROVIDER) -> str:
    """Bedrock Mantle IDs have a plain `anthropic.` prefix (no us./global.); Anthropic's API has none."""
    if provider == "gemini":
        return name if name.startswith("gemini-") else GEMINI_MODELS[0]
    bare = name.removeprefix("anthropic.")
    return bare if provider == "anthropic" else f"anthropic.{bare}"


EXTRACT_MODEL = model_id(os.environ.get("EXTRACT_MODEL", "claude-opus-5-5"))
EXTRACT_EFFORT = os.environ.get("EXTRACT_EFFORT", "medium")
CLAUDE_TIMEOUT_S = float(os.environ.get("CLAUDE_TIMEOUT_S", "120"))

# Transcribe: languages to auto-identify between (Telugu is batch-only, which is what we use).
TRANSCRIBE_LANGUAGES = os.environ.get("TRANSCRIBE_LANGUAGES", "te-IN,hi-IN,en-IN").split(",")
TRANSCRIBE_TIMEOUT_S = float(os.environ.get("TRANSCRIBE_TIMEOUT_S", "180"))

STACK_NAME = os.environ.get("SEASONRUSH_STACK", "SeasonRushStack")
INBOX_BUCKET = os.environ.get("INBOX_BUCKET", "")  # else read from the stack output

# Day 2: Lambda settings (set by the CDK stack).
SHOPS_TABLE = os.environ.get("SHOPS_TABLE", "seasonrush-shops")
ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "seasonrush-orders")
STATE_MACHINE_ARN = os.environ.get("STATE_MACHINE_ARN", "")
# Demo clock: TODAY=2026-12-17 replays the demo story on any day. Empty = real date in India.
TODAY = os.environ.get("TODAY", "")

# Day 3: morning plan + customer messages (short texts: low effort, short timeout, template fallback).
MESSAGE_MODEL = model_id(os.environ.get("MESSAGE_MODEL", EXTRACT_MODEL))
# The morning plan is read aloud and nobody waits for it: use the better writer on Gemini.
MORNING_MODEL = os.environ.get(
    "MORNING_MODEL", "gemini-3.6-flash" if LLM_PROVIDER == "gemini" else MESSAGE_MODEL
)
MORNING_TIMEOUT_S = float(os.environ.get("MORNING_TIMEOUT_S", "40"))
MESSAGE_TIMEOUT_S = float(os.environ.get("MESSAGE_TIMEOUT_S", "20"))
# Polly voices per interface language. Polly has no Telugu voice (checked Dec 2026): Telugu = text only.
POLLY_VOICES = {"hi": ("Kajal", "neural", "hi-IN"), "en": ("Kajal", "neural", "en-IN")}
MORNING_FUNCTION = os.environ.get("MORNING_FUNCTION", "")
