# Season Rush 🪡

**An order manager for tailors in wedding season.** Forward a WhatsApp voice note, photo or message and it becomes an order with items, measurements, delivery date and advance paid. Before you say yes, it tells you whether you can really deliver:

> ⚠️ **Not by 22 Dec.** You have 65.5 h of work due by 21 Dec and only 64 h available. **Offer 25 Dec.** Or: 22 Dec works if Priya's order moves to 25 Dec.

Every morning it says what to stitch today, and customers get updates in their own language (Telugu, Hindi, English).

Built for WeMakeDevs **Winter Hacks** (Dec 17–20, 2026) on AWS with Claude on Amazon Bedrock. Design and plan: [`PLAN.md`](PLAN.md) · Build guide: [`BUILD_WITH_CLAUDE.md`](BUILD_WITH_CLAUDE.md)

## Status

| Feature | Day 1 |
|---|---|
| ⭐ "Can I take this order?" engine (EDF plan, earliest safe date, who-to-move suggestion) | ✅ done, tested |
| ⭐ Season Pulse: hours you can still promise per delivery date (proven consistent with the check) | ✅ logic |
| ⭐ Extraction with a proof quote per field + automatic flags for anything not in the message | ✅ code, needs Bedrock run |
| Voice notes (Transcribe, Telugu/Hindi/English auto-detect) and photos (Claude vision) | ✅ code, needs AWS run |
| Today's list, money to collect, WhatsApp links | ✅ logic |
| Inbox bucket (30-day expiry) + DynamoDB tables (CDK) | ✅ synthesizes, needs deploy |
| Accuracy eval script + 4 starter samples | ✅ needs Bedrock run |
| API, Step Functions pipeline, web app, morning audio | Day 2–3 |

## Setup

Needs Python 3.12+, Node 18+, and the AWS CLI logged in (`aws sts get-caller-identity` works).

**Windows (PowerShell), into `C:\Users\Kalle\Desktop\SeasonRush`:**
```powershell
cd C:\Users\Kalle\Desktop
git clone https://github.com/likithareddykallem/SeasonRush SeasonRush
cd SeasonRush
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```
**macOS/Linux:** same, with `python3 -m venv .venv && source .venv/bin/activate`.

Try the engine with no AWS at all:
```bash
python scripts/what_if.py --pulse
python scripts/what_if.py --item lehenga --date 2026-12-28
```

## Day 1: what you need to do

1. **Talk to 1–2 tailors (most important).** Use the 6 questions in `PLAN.md` §0. Get real hours per item and put them in `backend/seasonrush/catalog.py`. Ask for 2–3 voice notes or measurement-slip photos you can test with, with permission. Save them in `eval/private/` (not committed).
2. **Bedrock model access:** AWS console → Amazon Bedrock → Model access → request **Claude Opus 5.5** and **Claude Sonnet 5.5**.
3. **Smoke test:**
   ```bash
   python scripts/smoke_bedrock.py
   ```
   You want `WORKS anthropic.claude-opus-5-5`. If only Sonnet works: set `EXTRACT_MODEL=anthropic.claude-sonnet-5-5`. Try `BEDROCK_REGION=ap-south-1` if you want Mumbai.
4. **Extraction on text (Milestone 1a):**
   ```bash
   python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt
   ```
   Expected: a draft order with a 🔍 quote per field, then *"Not by 22 Dec … Offer 25 Dec"*.
5. **Accuracy baseline:**
   ```bash
   python scripts/eval_extraction.py
   ```
6. **Deploy storage, then a real voice note (Milestone 1b):**
   ```bash
   cd infra && npx aws-cdk@2 bootstrap && npx aws-cdk@2 deploy SeasonRushStack && cd ..
   python scripts/ingest_local.py eval/private/<voice-note>.opus
   ```
   On Windows, set the region first: `$env:SEASONRUSH_REGION="ap-south-1"` (PowerShell).
7. **Send me the output** of steps 3–6 (especially anything marked ⚠️ or ✗) so Day 2 starts from real results.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `BEDROCK_REGION` | `us-east-1` | Region where Claude is enabled on Bedrock |
| `SEASONRUSH_REGION` | `AWS_REGION` or `ap-south-1` | Region for S3, DynamoDB, Transcribe |
| `EXTRACT_MODEL` | `anthropic.claude-opus-5-5` | Mantle model ID (no `us.`/`global.` prefix) |
| `EXTRACT_EFFORT` | `medium` | `low` = faster, cheaper |
| `TRANSCRIBE_LANGUAGES` | `te-IN,hi-IN,en-IN` | Languages Transcribe chooses between |
| `INBOX_BUCKET` | stack output | Override the upload bucket |

## How the capacity check works

Every open order becomes tasks (garment × quantity × hours per garment). Tasks are scheduled **earliest-deadline-first** into each day's working hours (owner + helpers, Sundays and holidays off), finishing one working day before delivery for the trial. A new order **fits** if it finishes on time and no existing order becomes late. If not, Season Rush searches for the earliest safe delivery date, and for one not-yet-started order that could move by up to 3 days instead. Season Pulse uses the classic feasibility condition for this kind of schedule (work due by every deadline ≤ hours available until then). That gives "hours you can still promise" for each date, and a test checks it agrees with the capacity check on 40 random shops.

No AI decides whether an order fits. The AI only reads messages and writes messages.

## Privacy
- Voice notes, photos and transcripts are deleted from S3 after 30 days. Storage is encrypted, and the bucket is private and HTTPS-only.
- Real customer data is never committed (`eval/private/` is gitignored).

Built with Claude Code.
