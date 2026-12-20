# Plan B: when the AWS account can't use Bedrock or Transcribe

New AWS accounts can be blocked from Amazon Bedrock and Amazon Transcribe until AWS verifies them. The
app can then use Google Gemini's free tier for the AI. Everything else stays on AWS: Step Functions,
Lambda, API Gateway, DynamoDB, S3, EventBridge Scheduler, Parameter Store and Polly.

| Job | Default | Free Plan B | Other option |
|---|---|---|---|
| Voice note → text | Amazon Transcribe | Gemini, `stt=gemini` | Sarvam AI, `stt=sarvam` |
| Text/photo → order, messages | Claude on Amazon Bedrock | Gemini, `llm=gemini` | Claude through Anthropic's API (paid), `llm=anthropic` |
| App website | CloudFront + S3 | Lambda behind the same API Gateway address, `hosting=lambda` | |

The switches are independent. If Bedrock works and Transcribe doesn't, use only `stt=gemini`.

## Set up
1. Copy `.env.example` to `.env` and paste one free key from https://aistudio.google.com/apikey after
   `GEMINI_API_KEY=`. `.env` is never committed.
2. Check it with real calls: `python scripts/smoke_ai.py`, then with your own voice note:
   `python scripts/smoke_ai.py --voice note.opus`
3. Try the whole app on the laptop: `python scripts/dev_server.py`, and `npm run dev` in `web/`.
4. Put the key in AWS (encrypted in SSM Parameter Store): `python scripts/put_keys.py`
5. Deploy from `infra/`:
   `npx aws-cdk@2 deploy SeasonRushStack -c pin=<PIN> -c demoToday=2026-12-17 -c stt=gemini -c llm=gemini -c hosting=lambda`
6. `python scripts/seed_demo.py --reset`, then `python scripts/check_aws.py --pin <PIN>`

To go back to the AWS services, deploy again without `stt`, `llm` and `hosting`.

## Limits
- **Demo data only.** On Gemini's free tier Google may use what is sent to improve its products. Don't send
  real customers' messages. A real shop should use Bedrock and Transcribe, or a paid tier.
- The free tier has request limits per model (https://aistudio.google.com/rate-limit). The app tries
  `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` (about 3 s a call), then `gemini-3.6-flash` (about 16 s); change the list with `GEMINI_MODELS`.
- The audio and the messages leave AWS for these providers. Say so in the README if you submit this version.
- With Sarvam, voice notes should be under 30 seconds.
