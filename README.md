# Season Rush 🪡

**Before a tailor says "yes" to a wedding-season order, Season Rush tells them whether they can really deliver it.**

The tailor forwards a WhatsApp voice note, photo or message from a customer. Season Rush turns it into an order (items, measurements, dates, price, advance) and checks it against every order already booked:

> ⛔ **Not by Tue, 22 Dec.** 65.5 h of work due by Mon, 21 Dec, only 64 h available.
> 👉 **Offer Fri, 25 Dec.** Or 22 Dec works if Priya's order moves to 25 Dec.

Every morning it says what to stitch today (out loud in Hindi and English). One tap writes the customer an update in their own language and opens WhatsApp.

Built in 4 days for WeMakeDevs **Winter Hacks** (Bharat Builds Tour × AWS Builder Center, Dec 17–20, 2026) with Claude on Amazon Bedrock.

| Can I take it? | Offer a date that works | Season Pulse | Morning plan | Customer update |
|---|---|---|---|---|
| ![](docs/screens/1-not-by-22.png) | ![](docs/screens/2-offer-25.png) | ![](docs/screens/3-pulse.png) | ![](docs/screens/4-today.png) | ![](docs/screens/5-notify-hindi.png) |

## The problem

A neighbourhood tailor in India takes most of the year's orders in a few weeks: the wedding season (November to February), Diwali and Sankranti. Orders arrive as WhatsApp voice notes in Telugu or Hindi, photos of a measurement notebook, and half-sentences ("same as last time, by the 22nd"). The tailor keeps the schedule in their head, says yes to everyone, and finds out on the 21st that three blouses can't be done.

<!-- Replace with what the tailor you interviewed actually said (with permission). Never invent this. -->
> *"…"* — (tailor's name and city, from our interview)

Order apps already exist. None of them answers the question the tailor actually has when a customer is waiting on WhatsApp: **"Can I promise this date?"**

## What it does

| | Feature | How |
|---|---|---|
| ⭐ | **"Can I take this order?"** | Plans all open work earliest-deadline-first into each day's working hours (owner + helpers, closed days, a buffer day for trials). If the date doesn't fit, it finds the earliest date that does, and one not-yet-started order that could move instead. **Plain Python, no AI.** |
| ⭐ | **Season Pulse** | A 5-week calendar coloured by hours you can still promise for each delivery date. Tap a date: "You can still promise 11 h ≈ 3 × Blouse". Proven to agree with the check on 40 random shops in the tests. |
| ⭐ | **Voice first, any language** | Share a WhatsApp voice note → Amazon Transcribe identifies Telugu, Hindi or English → Claude extracts the order. Photos of measurement slips go to Claude's vision. |
| ⭐ | **Every value shows its proof** | Each field carries the exact words it came from (tap 🔍). Anything not found in the message, and implausible values (a 90-inch waist, a date in the past), are flagged ⚠️. No order is saved until the tailor taps Confirm. |
| | **Morning plan** | 7 AM IST (EventBridge Scheduler): today's stitching list, trials, deliveries and money to collect. Claude writes a 2-sentence summary in the shop's language; Amazon Polly speaks it (Hindi, English). |
| | **Customer updates** | Trial / ready / delay message in the customer's language, written by Claude from the order's facts only (falls back to a template), opened in WhatsApp with one tap. A delay also moves the delivery date and re-plans. |
| | **Works in Telugu, Hindi and English** | The whole interface, the morning plan and customer messages. |
| | **Christmas baker mode** | Switch the preset in Settings: the same engine plans cakes by oven hours. |

## How it works

```mermaid
flowchart LR
  subgraph Phone["Tailor's Android phone"]
    WA[WhatsApp] -- Share --> PWA[Season Rush PWA]
  end
  PWA -- HTTPS --> CF[CloudFront + S3<br/>app hosting]
  PWA -- REST + PIN --> API[API Gateway HTTP API<br/>→ api Lambda]
  PWA -- presigned PUT --> S3[(S3 inbox<br/>30-day expiry)]
  API --> SFN
  subgraph SFN["Step Functions: IngestWorkflow"]
    direction TB
    K{voice?} -- yes --> TR[Amazon Transcribe<br/>te-IN / hi-IN / en-IN auto]
    K -- no --> EX
    TR --> EX[Extract: Claude on Bedrock<br/>structured output + quotes]
    EX --> CH[Check: capacity engine<br/>plain Python]
  end
  CH --> DB[(DynamoDB<br/>Shops, Orders)]
  API <--> DB
  API -- notify --> CL[Claude on Bedrock]
  EB[EventBridge Scheduler<br/>07:00 Asia/Kolkata] --> MO[morning Lambda]
  MO --> CL
  MO --> PO[Amazon Polly] --> S3
```

| AWS service | What it does here |
|---|---|
| **Amazon Bedrock** (Claude Opus 5.5) | Reads transcripts, photos and texts into an order with a source quote per field (JSON-schema structured output); writes the morning summary and customer messages |
| **Amazon Transcribe** | Batch transcription of WhatsApp voice notes with automatic language identification between Telugu, Hindi and English |
| **Amazon Polly** | Speaks the morning plan (neural Kajal voice, Hindi and Indian English) |
| **AWS Step Functions** | The ingest pipeline: transcribe → extract → check, with retries on Bedrock throttling and a catch-all that records the error on the draft |
| **Amazon EventBridge Scheduler** | The 7 AM IST morning plan |
| **AWS Lambda + API Gateway** | 14-route HTTP API, pipeline steps, morning job (Python 3.12) |
| **Amazon DynamoDB** | Shop settings and orders (on-demand) |
| **Amazon S3 + CloudFront** | Private upload inbox (presigned URLs, 30-day expiry), morning audio, and the installable web app |
| **AWS CDK (Python)** | All of the above as one stack: `infra/stacks/seasonrush_stack.py` |

**Why the AI doesn't decide whether an order fits.** A wrong "yes" means a bride without a blouse. The capacity check is deterministic code with tests, so the same orders always give the same answer and the reason is shown in hours. Claude does what it is good at: reading messy multilingual messages and writing friendly ones.

### The capacity check

Every open order becomes tasks (garment × quantity × the shop's hours for that garment, minus work already done). Tasks are scheduled **earliest-deadline-first** into each working day, finishing one working day before delivery for the trial. A new order **fits** if it finishes on time and no existing order becomes late.

If it doesn't fit, the answer names the deadline that breaks and its numbers ("65.5 h due by 21 Dec, only 64 h"), searches up to 3 weeks for the earliest safe date, and tries moving each not-yet-started order by up to 3 days.

Season Pulse uses the classic feasibility condition for this kind of schedule: for every deadline, work due by then ≤ hours available until then. The smallest slack from a date onwards is the work you can still promise for that date. Property tests check that Pulse and the check agree, and that a refusal always shows more hours due than available.

### Extraction you can check

One Claude call returns a JSON-schema-validated draft. The prompt gives Claude today's date, so it can turn "kal", "day after tomorrow" and "22nd" into real dates. Every value has a `source` quote. `post_check()` then checks the draft in plain Python, and flags:
- any value whose quote isn't actually in the transcript;
- implausible measurements (centimetres are converted to inches before the range check);
- dates in the past;
- an advance bigger than the price;
- phone numbers that aren't valid Indian mobiles.

The tailor sees flagged fields in yellow, edits anything, and confirms.

## Accuracy

13 hand-written test messages in Telugu, romanised Telugu, Hindi, Hinglish and English, with the hard cases tailors really send: two garments in one note, centimetres, "kal", no date at all, "same as last time", a father-and-son order, and a trial date separate from delivery. See [`eval/`](eval/README.md).

<!-- Filled in by: python scripts/eval_extraction.py --write  (see eval/RESULTS.md). Do not type numbers by hand. -->
**Results: run `python scripts/eval_extraction.py --write` against Bedrock and paste the summary from [`eval/RESULTS.md`](eval/RESULTS.md) here.**

## Try it

**No AWS needed** (fake Claude, in-memory data, the demo shop with 27 orders on 17 Dec):
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: py -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python scripts/dev_server.py --fake                    # terminal 1
cd web && npm install && npm run dev                   # terminal 2 → http://localhost:5173
```
Type any message in **New order** to see "Not by 22 Dec … Offer 25 Dec".

**Deploy to your AWS account** (Bedrock access to Claude, Python 3.12, Node 20+):
```bash
cd web && npm run build && cd ../infra
npx aws-cdk@2 deploy SeasonRushStack -c pin=1234 -c demoToday=2026-12-17
cd .. && python scripts/seed_demo.py --reset && python scripts/smoke_api.py --pin 1234
```
Open the printed `AppUrl` in Chrome on Android, enter the PIN in Settings, then **Add to home screen**. After that, Season Rush appears in WhatsApp's Share menu. Full walkthrough: [`TEAMMATE_SETUP.md`](TEAMMATE_SETUP.md).

**Tests:**
```bash
pytest -q                                  # engine, extraction checks, API, pipeline, AWS (moto), CDK routes
cd web && npm run build                    # typecheck + build
node e2e/app.e2e.mjs                       # 11 Playwright checks (needs dev_server.py --fake + vite preview)
```

## Privacy
- Voice notes, photos and transcripts are deleted from S3 after 30 days. Buckets are private, encrypted and HTTPS-only. Uploads use 15-minute presigned URLs.
- The API requires the shop PIN. Nothing is saved as an order until the tailor confirms.
- Claude's customer messages are built only from the order's own facts. A balance is mentioned only if one is actually due.
- No real customer data in this repository (`eval/private/` is gitignored).

## Honest limitations
- **No Telugu voice in Amazon Polly** (as of Dec 2026), so Telugu shops get the morning plan as text. Hindi and English get audio.
- **WhatsApp:** no WhatsApp Business API (it needs Meta business approval). Messages come in through the phone's Share button and go out through `wa.me` click-to-chat links; the tailor taps Send.
- **Share from WhatsApp works on Android** (Chrome's Web Share Target). On iPhone, use 🎙️ record, 📎 upload or ⌨️ paste in the app.
- One shop per deployment, protected by a PIN (no user accounts yet).
- Item hours are the shop's own estimates; the plan is only as good as those numbers (they are editable in Settings).

## Built with Claude Code

Claude Code wrote most of this codebase with us: it ran the tests, the CDK synth and a Playwright pass over every screen after each change. Those checks caught real bugs before the demo. One example: a refusal that showed "63.5 h due, only 64 h available" because the deadline that actually broke was a later order's. Claude on Amazon Bedrock runs inside the product. The project conventions are in [`CLAUDE.md`](CLAUDE.md), the design and plan in [`PLAN.md`](PLAN.md), and how we worked in [`BUILD_WITH_CLAUDE.md`](BUILD_WITH_CLAUDE.md).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `BEDROCK_REGION` | `us-east-1` | Region where Claude is enabled on Bedrock |
| `SEASONRUSH_REGION` | `AWS_REGION` or `ap-south-1` | Region for S3, DynamoDB, Transcribe, Polly |
| `EXTRACT_MODEL` | `anthropic.claude-opus-5-5` | Bedrock model ID for extraction |
| `MESSAGE_MODEL` | = `EXTRACT_MODEL` | Model for the morning summary and customer messages |
| `EXTRACT_EFFORT` | `medium` | `low` = faster, cheaper |
| `TRANSCRIBE_LANGUAGES` | `te-IN,hi-IN,en-IN` | Languages Transcribe chooses between |

Deploy options (`-c key=value`): `pin`, `demoToday` (freeze the clock for the demo), `bedrockRegion`, `extractModel`.
