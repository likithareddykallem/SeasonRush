# Plan B: when the AWS account can't use Bedrock or Transcribe

New AWS accounts can be blocked from Amazon Bedrock and Amazon Transcribe until AWS verifies them. The
app can then use two other providers. Everything else stays on AWS: Step Functions, Lambda, API Gateway,
DynamoDB, S3, EventBridge Scheduler and Polly.

| Job | Default | Plan B | Switch |
|---|---|---|---|
| Voice note → text | Amazon Transcribe | Sarvam AI `saaras:v4` (Telugu, Hindi, English, auto-detected) | `stt=sarvam` |
| Text/photo → order, messages | Claude on Amazon Bedrock | Claude through Anthropic's API | `llm=anthropic` |
| App website | CloudFront + S3 | Lambda behind the same API Gateway address | `hosting=lambda` |

The switches are independent. If Bedrock works and Transcribe doesn't, use only `stt=sarvam`.

## Set up
1. Copy `.env.example` to `.env` and paste the two keys. `.env` is never committed.
   - Sarvam: https://dashboard.sarvam.ai
   - Anthropic: https://console.anthropic.com
2. Check both with real calls: `python scripts/smoke_ai.py`, then with your own voice note:
   `python scripts/smoke_ai.py --voice note.opus`
3. Try the whole app on the laptop: `python scripts/dev_server.py`, and `npm run dev` in `web/`.
4. Put the keys in AWS (encrypted in SSM Parameter Store): `python scripts/put_keys.py`
5. Deploy from `infra/`:
   `npx aws-cdk@2 deploy SeasonRushStack -c pin=<PIN> -c demoToday=2026-12-17 -c stt=sarvam -c llm=anthropic -c hosting=lambda`
6. `python scripts/seed_demo.py --reset`, then `python scripts/check_aws.py --pin <PIN>`

To go back to the AWS services, deploy again without `stt`, `llm` and `hosting`.

## Limits
- Voice notes should be under 30 seconds (Sarvam's quick endpoint).
- The audio and the messages leave AWS for these providers. Say so in the README if you submit this version.
