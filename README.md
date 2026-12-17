# Season Rush 🪡

**An order manager for tailors in wedding season.** Forward a WhatsApp voice note, photo or message and it becomes an order with items, measurements, delivery date and advance paid. Before you say yes, it tells you whether you can really deliver:

> ⚠️ **Not by 22 Dec.** You have 65.5 h of work due by 21 Dec and only 64 h available. **Offer 25 Dec.** Or: 22 Dec works if Priya's order moves to 25 Dec.

Every morning it says what to stitch today, and customers get updates in their own language (Telugu, Hindi, English).

Built for WeMakeDevs **Winter Hacks** (Dec 17–20, 2026) on AWS with Claude on Amazon Bedrock. Design and plan: [`PLAN.md`](PLAN.md) · Build guide: [`BUILD_WITH_CLAUDE.md`](BUILD_WITH_CLAUDE.md)

## Status

| Feature | Status |
|---|---|
| ⭐ "Can I take this order?" engine (EDF plan, earliest safe date, who-to-move suggestion) | ✅ done, tested |
| ⭐ Season Pulse: hours you can still promise per delivery date (proven consistent with the check) | ✅ logic (screen on Day 3) |
| ⭐ Extraction with a proof quote per field + automatic flags for anything not in the message | ✅ code, needs a Bedrock run |
| Voice notes (Transcribe, Telugu/Hindi/English auto-detect) and photos (Claude vision) | ✅ code, needs an AWS run |
| **Day 2:** HTTP API + IngestWorkflow (Step Functions: Transcribe → Claude → capacity check) | ✅ tested locally + synth, needs deploy |
| **Day 2:** phone app (PWA): Share from WhatsApp, record, upload, draft card with 🔍 quotes, verdict banner, "Offer 25 Dec", WhatsApp reply, confirm | ✅ tested in a browser, needs a real Android phone |
| Today's list, money to collect, WhatsApp links | ✅ logic (screens on Day 3) |
| Morning audio plan, notify customer, Season Pulse screen | Day 3 |

```
Phone (PWA on CloudFront) ──Share/record──▶ POST /uploads ─▶ presigned PUT to S3 inbox/
        │                                   POST /ingest ──▶ Step Functions IngestWorkflow
        │ polls GET /orders/{id}                               ├─ voice? Transcribe (te/hi/en auto)
        ▼                                                      ├─ Extract: Claude on Bedrock (quotes per field)
  draft card + verdict  ◀── DynamoDB (Orders, Shops) ◀────────└─ Check: capacity engine (plain Python)
  POST /check (other date) · POST /orders/{id}/confirm
```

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

## Day 1 + Day 2: what you need to do

> **Step-by-step for the teammate with the Android phone, from installing tools to testing Share from WhatsApp: [`TEAMMATE_SETUP.md`](TEAMMATE_SETUP.md).**

Run these on your laptop in `C:\Users\Kalle\Desktop\SeasonRush` with the venv active (`.venv\Scripts\Activate.ps1`). If you cloned on Day 1, run `git pull` first.

**A. Talk to 1–2 tailors (most important, do it first).** Use the 6 questions in `PLAN.md` §0. Put their real hours per item in `backend/seasonrush/catalog.py`. Ask for 2–3 voice notes or measurement-slip photos you may test with; save them in `eval/private/` (never committed). Ask if you may film them for 20 seconds on Dec 20.

**B. Try the whole app with no AWS (5 minutes).** Two terminals:
```powershell
python scripts/dev_server.py --fake
```
```powershell
cd web; npm install; npm run dev
```
Open the address Vite prints (http://localhost:5173), tap ⌨️, paste any message, and you should get *"Not by 22 Dec … Offer 25 Dec"*. Tap Offer, then Confirm. (`--fake` returns a canned order; drop `--fake` to use real Claude once step C works.)

**C. Bedrock.** AWS console → Amazon Bedrock → Model access → request **Claude Opus 5.5** and **Claude Sonnet 5.5**. Then:
```powershell
python scripts/smoke_bedrock.py
python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt
python scripts/eval_extraction.py
```
You want `WORKS anthropic.claude-opus-5-5`, a draft with 🔍 quotes, and an accuracy table. If only Sonnet works, deploy with `-c extractModel=anthropic.claude-sonnet-5-5` below.

**D. Deploy everything (API, pipeline, app).** Pick a 4-digit shop PIN.
```powershell
$env:SEASONRUSH_REGION="ap-south-1"
cd web; npm run build; cd ..
cd infra; npx aws-cdk@2 bootstrap; npx aws-cdk@2 deploy SeasonRushStack -c pin=1234 -c demoToday=2026-12-17; cd ..
python scripts/seed_demo.py --reset
python scripts/smoke_api.py --pin 1234
```
- The first deploy builds a Lambda layer with pip (about a minute, no Docker needed).
- `demoToday=2026-12-17` freezes the app's clock on the demo day so the 27 seeded orders tell the "Offer 25 Dec" story. Deploy without it to use the real date with your own orders.
- `smoke_api.py` should end with `📅 Not by 22 Dec … Offer 25 Dec` and `POST /check 2026-12-25 -> fits=True`. If it says `failed`, open Step Functions → IngestWorkflow in the AWS console: the failed step shows the error.
- Try a real voice note through the cloud: `python scripts/smoke_api.py --pin 1234 --file eval/private/<note>.opus`

**E. On the Android phone (Milestone 2).**
1. Open the `AppUrl` that the deploy printed (https://….cloudfront.net) in **Chrome**.
2. ⚙️ Settings → enter the PIN → Save. Pick తెలుగు / हिंदी / English.
3. Chrome menu ⋮ → **Add to home screen / Install app**. (Share only works from the installed app.)
4. In WhatsApp, long-press a voice note → Share → **Season Rush**. You should see *Listening… Reading… Checking your calendar…* and then the draft.
5. Also try 🎙️ record, 📎 a slip photo, and ⌨️ a pasted message.

**F. Send me:** the output of C and D, what happened on the phone in E (a screenshot of anything wrong), and the tailor's answers. Day 3 starts from those.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `BEDROCK_REGION` | `us-east-1` | Region where Claude is enabled on Bedrock |
| `SEASONRUSH_REGION` | `AWS_REGION` or `ap-south-1` | Region for S3, DynamoDB, Transcribe |
| `EXTRACT_MODEL` | `anthropic.claude-opus-5-5` | Mantle model ID (no `us.`/`global.` prefix) |
| `EXTRACT_EFFORT` | `medium` | `low` = faster, cheaper |
| `TRANSCRIBE_LANGUAGES` | `te-IN,hi-IN,en-IN` | Languages Transcribe chooses between |
| `INBOX_BUCKET` | stack output | Override the upload bucket |

Deploy options (`-c key=value`): `pin` (shop PIN the app must send), `demoToday` (freeze the clock for the demo), `bedrockRegion`, `extractModel`.

## How the capacity check works

Every open order becomes tasks (garment × quantity × hours per garment). Tasks are scheduled **earliest-deadline-first** into each day's working hours (owner + helpers, Sundays and holidays off), finishing one working day before delivery for the trial. A new order **fits** if it finishes on time and no existing order becomes late. If not, Season Rush searches for the earliest safe delivery date, and for one not-yet-started order that could move by up to 3 days instead. Season Pulse uses the classic feasibility condition for this kind of schedule (work due by every deadline ≤ hours available until then). That gives "hours you can still promise" for each date, and a test checks it agrees with the capacity check on 40 random shops.

No AI decides whether an order fits. The AI only reads messages and writes messages.

## Privacy
- Voice notes, photos and transcripts are deleted from S3 after 30 days. Storage is encrypted, and the bucket is private and HTTPS-only.
- Real customer data is never committed (`eval/private/` is gitignored).
- The API needs the shop PIN (`x-pin` header) when deployed with `-c pin=…`. Uploads go straight to S3 through 15-minute presigned URLs. No order is saved until the tailor taps Confirm.

Built with Claude Code.
