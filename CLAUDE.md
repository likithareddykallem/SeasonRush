# Season Rush

Order manager for neighbourhood tailors in wedding season. WhatsApp voice notes, photos and texts become structured orders; a deterministic capacity engine says whether the tailor can really deliver by the requested date. Built for WeMakeDevs Winter Hacks (Dec 17–20) on AWS. Full design: `PLAN.md`; read the relevant section before a task.

## Layout
```
backend/seasonrush/   Python package (Lambdas import from here on Day 2)
  models.py           Shop, Order, Item dataclasses
  catalog.py          item hours presets (tailor, baker) + Telugu/Hindi/English labels
  capacity.py         plan(), check_new_order(), explain()  <- deterministic, no AI
  views.py            season_pulse(), today_list(), money_to_collect(), whatsapp_link()
  extract.py          Claude structured extraction + post_check() grounding/plausibility
  extract_prompt.md   system prompt for extraction
  transcribe.py       Amazon Transcribe batch with language identification
  seed.py             demo shop + 27 busy-season orders (demo day 2026-12-17)
backend/tests/        pytest (fake Claude, fake/moto AWS)
infra/                CDK app: SeasonRushStack
scripts/              smoke_bedrock.py, ingest_local.py, what_if.py, eval_extraction.py
eval/                 samples/ + expected/ for extraction accuracy (private data in eval/private/)
web/                  (Day 2) React + Vite PWA with Web Share Target
```

## Conventions
- Python 3.12, type hints, `ruff`. Lambda handlers in `backend/handlers/<name>.py`, function `handler`.
- **Capacity logic stays deterministic Python.** Never ask the model whether an order fits.
- Claude on Bedrock: `AnthropicBedrockMantle`, model `anthropic.claude-opus-5-5` (Mantle IDs have no `us.`/`global.` prefix). Structured output via `output_config={"format": {"type": "json_schema", ...}}`. No `temperature`. Select response blocks by `.type`, never by index. Handle `refusal` and `max_tokens`.
- Every extracted value carries a `source` quote; `post_check()` flags anything not grounded. Never save an order without the tailor's Confirm.
- WhatsApp: Share target in, `wa.me` click-to-chat links out. No WhatsApp Business API.
- Privacy: no real customer names/phones in the repo (use `eval/private/`). S3 raw uploads expire after 30 days.
- Keep the demo story test (`test_demo_story`) passing: designer blouse for the 22nd -> "Offer the 25th".

## Commands
- Tests: `pytest -q`
- What-if (no AWS): `python scripts/what_if.py --pulse`
- Smoke test Bedrock: `python scripts/smoke_bedrock.py`
- End-to-end: `python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt`
- Accuracy: `python scripts/eval_extraction.py`
- Deploy: `cd infra && npx aws-cdk@2 deploy SeasonRushStack`
