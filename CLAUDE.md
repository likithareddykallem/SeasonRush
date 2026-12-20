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
  gemini.py           Free Plan B: GeminiClient (same messages.create call as Claude) + voice notes. See docs/PLAN_B.md
  stt.py, stt_sarvam.py  speech-to-text outside AWS (STT_PROVIDER=gemini|sarvam); keys.py reads API keys
  seed.py             demo shop + 27 busy-season orders (demo day 2026-12-17)
  store.py            Shop/Order <-> DynamoDB items; MemoryStore for tests and the dev server
  pipeline.py         IngestWorkflow steps (transcribe, extract, check, fail) + Deps
  api.py              HTTP API routes (routeKey -> function), PIN check; ROUTES must match the CDK stack (tested)
  messages.py         morning summary + customer messages: Claude with template fallback, facts only
  aws_deps.py         Deps wired to real AWS (Lambda only): S3, Step Functions, Polly, Lambda invoke
backend/handlers/     api.py, ingest.py, morning.py: thin Lambda entry points
backend/tests/        pytest (fake Claude, fake/moto AWS)
infra/                CDK app: SeasonRushStack (storage, Lambdas, state machine, HTTP API, CloudFront app)
  lambda_build.py     pip-built Lambda layer (no Docker)
scripts/              smoke_bedrock, ingest_local, what_if, eval_extraction, dev_server, seed_demo, smoke_api
eval/                 samples/ + expected/ for extraction accuracy (private data in eval/private/)
web/                  React + Vite + Tailwind PWA (Today, Orders, New, Calendar, Settings); public/sw.js = Web Share Target
  e2e/                Playwright: app.e2e.mjs (11 checks), docs_shots.mjs (README screenshots -> docs/screens)
SUBMISSION.md         checklist, demo video script, form write-up, blog draft
```

## Conventions
- Python 3.12, type hints, `ruff`. Lambda handlers in `backend/handlers/<name>.py`, function `handler`.
- **Capacity logic stays deterministic Python.** Never ask the model whether an order fits.
- Claude on Bedrock: `AnthropicBedrockMantle`, model `anthropic.claude-opus-5-5` (Mantle IDs have no `us.`/`global.` prefix). Structured output via `output_config={"format": {"type": "json_schema", ...}}`. No `temperature`. Select response blocks by `.type`, never by index. Handle `refusal` and `max_tokens`.
- Every extracted value carries a `source` quote; `post_check()` flags anything not grounded. Never save an order without the tailor's Confirm.
- WhatsApp: Share target in, `wa.me` click-to-chat links out. No WhatsApp Business API.
- Privacy: no real customer names/phones in the repo (use `eval/private/`). S3 raw uploads expire after 30 days.
- A refusal must always show hours due > hours available (property test). Never let the UI contradict the engine.
- Keep the demo story test (`test_demo_story`) passing: designer blouse for the 22nd -> "Offer the 25th".

## Commands
- Tests: `pytest -q`
- What-if (no AWS): `python scripts/what_if.py --pulse`
- Smoke test Bedrock: `python scripts/smoke_bedrock.py`
- End-to-end: `python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt`
- Accuracy: `python scripts/eval_extraction.py`
- Local app, no AWS: `python scripts/dev_server.py --fake` + `cd web && npm run dev`
- Web build/typecheck: `cd web && npm run build`
- E2E: `python scripts/dev_server.py --fake` + `cd web && npx vite preview --port 4173` + `NODE_PATH=$(npm root -g) node e2e/app.e2e.mjs`
- Accuracy table for README: `python scripts/eval_extraction.py --write`
- Deploy: `cd web && npm run build && cd ../infra && npx aws-cdk@2 deploy SeasonRushStack -c pin=1234 -c demoToday=2026-12-17`
- After deploy: `python scripts/seed_demo.py --reset && python scripts/check_aws.py --pin 1234` (every AWS piece, ✅/⚠️/❌)
