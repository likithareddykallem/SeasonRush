"""Settings. Every value can be overridden with an environment variable."""

import os

BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-1")
AWS_REGION = os.environ.get("SEASONRUSH_REGION", os.environ.get("AWS_REGION", "ap-south-1"))

# Mantle model IDs: plain `anthropic.` prefix (no us./global.).
EXTRACT_MODEL = os.environ.get("EXTRACT_MODEL", "anthropic.claude-opus-5-5")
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
MESSAGE_MODEL = os.environ.get("MESSAGE_MODEL", EXTRACT_MODEL)
MESSAGE_TIMEOUT_S = float(os.environ.get("MESSAGE_TIMEOUT_S", "20"))
# Polly voices per interface language. Polly has no Telugu voice (checked Dec 2026): Telugu = text only.
POLLY_VOICES = {"hi": ("Kajal", "neural", "hi-IN"), "en": ("Kajal", "neural", "en-IN")}
MORNING_FUNCTION = os.environ.get("MORNING_FUNCTION", "")
