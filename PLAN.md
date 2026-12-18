# Season Rush: Architecture and Build Plan

> **Season Rush:** an order manager for tailors in wedding season.
> A neighbourhood tailor gets orders as calls, WhatsApp voice notes and photos, then has to remember every delivery date. Share the message to Season Rush and it becomes a structured order. Before accepting, it checks whether the tailor can really finish in time: *"You can't finish this by the 22nd. Offer the 25th."* Every morning it says what to stitch today, and customers get updates in their own language.

Winter Hacks, Dec 17–20 · team of 2 · built on AWS with Claude on Amazon Bedrock.

---

## 0. Go / no-go test: today, before writing any code

Visit or call **at least 2 tailors** (one neighbourhood tailor, one boutique if possible). Ask:

1. "How do you keep track of orders and delivery dates right now?" (notebook, memory, WhatsApp chats, receipt book?)
2. "In this wedding season, how many orders do you have at once? How many people stitch with you?"
3. "Have you ever missed a delivery date, or rushed one at night? What happened?"
4. "How long does a blouse take you? A salwar suit? A lehenga? A sherwani? An alteration?" **These numbers drive the capacity check, so write them down.**
5. "Do customers send measurements by voice note or photo? Can I record one (with their permission) to test with?"
6. "Would you use an app if you could just forward the WhatsApp message to it?"

**Go** only if at least one tailor says missed or rushed dates are a real problem and gives you item times. Ask that tailor if you can film them for 20 seconds on Dec 20.
**No-go:** go back to Handover Exam, which already has a working Day 1 in the repo.

---

## Why this wins (what every feature is for)

Judges score **idea and impact, AWS integration, design and usability, execution, and the demo video**. Each feature below earns points on at least one of them. The ⭐ features are what make Season Rush different from "yet another order app".

| # | Feature | What the tailor sees | Criteria it wins | Day |
|---|---|---|---|---|
| ⭐1 | **Can I take this order?** | "Not by the 22nd: 65.5 h of work due, 64 h available. Offer the 25th. Or move Priya's blouse to the 25th." | Idea, impact, demo | **1 ✅** |
| ⭐2 | **Season Pulse** | A 30-day calendar coloured by **hours you can still promise** for each delivery date (🟢 free → 🔴 full). Mathematically consistent with check #1 | Design, impact | **1 ✅** (logic) / 3 (UI) |
| ⭐3 | **Voice-first, any language** | Share a WhatsApp voice note in Telugu, Hindi or English → order. No typing | Idea, AWS (Transcribe, language ID) | 1 ✅ (pipeline) / 2 |
| ⭐4 | **Every field shows its proof** | Tap 🔍 on any value to see the exact words it came from. Values whose quote isn't in the message are flagged ⚠️ automatically: **no invented measurements** | Execution, trust, demo | **1 ✅** |
| 5 | **Handwritten slip reader** | Photo of the measurement notebook → structured measurements | AWS (Bedrock vision), demo | 1 ✅ (code) / 2 |
| 6 | **Morning plan, spoken** | 7 AM: "Today: Swathi's two blouses, Ramesh's sherwani…" + ▶ audio | AWS (EventBridge, Polly), usability | 1 ✅ (list) / 3 |
| 7 | **Customer updates in their language** | One tap → Telugu/Hindi/English message opens in WhatsApp, prefilled | Impact, usability | 1 ✅ (link) / 3 |
| 8 | **Money to collect** | "₹33,150 balance to collect by the 24th from 14 orders" | Impact (tailors care about cash) | **1 ✅** |
| 9 | **Measured accuracy** | README table: "dates correct 14/15, measurements 93%" | Execution (rare in hackathons) | 1 ✅ (script) / 3 |
| 10 | **Christmas baker mode** | Switch the catalogue preset → same app plans cakes by oven hours | Impact (shows it generalises) | 1 ✅ (preset) / 4 |
| 11 | **Measurement memory** (stretch) | Repeat customer: "Use Priya's Diwali measurements?" + highlights changes | Usability | 3 if time |

**The pitch in one line:** *"Season Rush tells a tailor, before they say yes, whether they can actually deliver, and it understands a Telugu voice note."*

---

## 1. What we build (and what we don't)

### In scope (the demo must show all five)
1. **Share to Season Rush.** In WhatsApp, long-press a voice note, photo or text → Share → Season Rush.
2. **Extraction.** It becomes a draft order: customer, items, measurements, delivery date, trial date, price and advance paid. Each field shows **where it came from** (the quote from the transcript or the region of the photo), and fields it's unsure about are highlighted for the tailor to confirm.
3. **"Can I take this order?" check.** This is what makes the project different. Based on the tailor's real workload, it says "✅ Fits", or "⚠️ Not by the 22nd. Earliest safe date: the 25th", or "⚠️ The 22nd is possible only if you move Priya's blouse to the 23rd".
4. **Morning plan.** At 7 AM it lists what to stitch today, in order, with a spoken summary.
5. **Customer updates.** One tap writes a message in the customer's language ("Your blouse is ready for trial on Saturday") and opens WhatsApp with the text filled in.

### Not in scope (say so honestly in the README)
- **Reading WhatsApp messages automatically.** The WhatsApp Business API needs Meta's business approval, which isn't possible in 3 days. We use the phone's normal **Share** button instead: honest, and it works today.
- **Sending WhatsApp messages automatically.** For the same reason, we use WhatsApp's **click-to-chat links** (`wa.me/<number>?text=...`). The tailor taps Send.
- **Payments and invoices, or more than one shop per account.** Stretch goals at most.

---

## 2. System overview

```
 Tailor's Android phone
 ┌───────────────────────────────┐
 │ WhatsApp ──Share──▶ Season     │   PWA installed on the home screen; it registers a
 │                     Rush PWA   │   Web Share Target for audio/*, image/*, text/plain
 │ Today · Orders · New · Settings│
 └──────────────┬────────────────┘
                │ HTTPS (presigned upload + REST)
                ▼
  API Gateway (HTTP API) ──▶ api Lambda ──▶ DynamoDB (Shop, Orders, Tasks)
        │                        │
        │ PUT presigned URL      │ start ingest
        ▼                        ▼
  S3 inbox/ ──event──▶ Step Functions: IngestWorkflow
                         ├─ audio?  → Amazon Transcribe (batch, auto-identify hi-IN / te-IN / en-IN)
                         ├─ image?  → Claude vision on Bedrock (measurement slips, handwritten notes)
                         ├─ text?   → pass through
                         ├─ Extract → Claude on Bedrock, structured output (Order JSON + source quotes + confidence)
                         └─ Check   → capacity Lambda (plain Python scheduler, no AI) → verdict + suggested date
                         ▼
                       Draft order saved, shown to the tailor for confirmation

  EventBridge Scheduler (07:00 IST daily) ──▶ morning-plan Lambda
                         ├─ builds today's task list from the schedule (Python)
                         ├─ Claude writes a short friendly summary in the tailor's language
                         └─ Amazon Polly → MP3 in S3 (Hindi/English voice) → "▶ Play" on the Today screen

  "Notify customer" ──▶ message Lambda ──▶ Claude writes the update in the customer's language
                                          └─▶ wa.me link with prefilled text (the tailor taps Send)
```

### AWS services and what each does

| Service | Job |
|---|---|
| **Amazon Bedrock (Claude)** | Turns transcripts, photos and texts into structured orders; reads handwritten measurement slips; writes the morning summary and customer messages in Hindi, Telugu or English |
| **Amazon Transcribe** | Converts WhatsApp voice notes to text and **identifies the language automatically** (Hindi, Telugu, English). Telugu is **batch only** (no streaming), which is fine for voice notes |
| **Amazon Polly** | Speaks the morning plan aloud. **Polly has no Telugu voice as far as we could find** (checked Dec 2026), so Telugu users get the plan as text and Hindi/English users get audio. Confirm in the Polly voice list on Day 1 |
| **AWS Step Functions** | The ingest pipeline: transcribe → extract → check, with retries and visible run history |
| **Amazon S3** | Uploaded voice notes and photos, generated audio. Lifecycle rule: delete raw uploads after 30 days for privacy |
| **Amazon DynamoDB** | Shop profile, orders, schedule tasks |
| **Amazon EventBridge Scheduler** | The 7 AM morning plan |
| **AWS Lambda + API Gateway** | API and processing steps |
| **AWS Amplify Hosting** | The installable web app (PWA) |
| **Amazon Cognito** (stretch) | Phone-number login. For the demo, a single shop with a shared PIN is acceptable |
| **AWS CDK (Python)** | All infrastructure as code |

---

## 3. The capacity check: the part that makes this different

**This is deterministic Python, not AI.** The tailor and the judges must be able to trust it, and you must be able to explain it in an interview.

### Inputs (from the Day-0 interview, editable in Settings)
- **Workday:** e.g. 9 hours/day, Sundays off, plus helpers (1 helper = +7 h/day).
- **Item catalogue** (hours of work per item; replace these with your tailor's real numbers):

| Item | Hours | Item | Hours |
|---|---|---|---|
| Blouse (simple) | 2.5 | Lehenga | 12 |
| Designer blouse | 5 | Sherwani | 10 |
| Salwar suit | 4 | Kurta-pyjama | 3.5 |
| Alteration | 0.5 | Fall/pico (saree) | 0.75 |

- **Buffer:** finish 1 working day before delivery, for the trial and fixes.

### Algorithm
1. Each confirmed order becomes **tasks** (item × quantity × hours), each due by `delivery_date − buffer`.
2. Plan all open tasks **earliest-deadline-first** into the daily hours available, starting today. Note: **trial dates** are fixed appointments that use 0.25 h.
3. **New order check:** add the new order's tasks and re-plan.
   - Everything still meets its deadline → **✅ Fits** (show which days it will be worked on).
   - Something misses its deadline → try later delivery dates for the new order, one day at a time, up to 21 days → **"⚠️ Not by the 22nd. Earliest safe date: the 25th."**
   - Optionally, look for an existing order that has spare time and whose move would make the 22nd work → **"⚠️ The 22nd works only if you move Priya's blouse to the 23rd"** (the tailor decides; we never move an order automatically).
4. Show **why**: "You already have 31 hours of work booked before the 22nd and 27 hours available."

This is about 150 lines of Python and fully unit-testable. It is the heart of the demo.

---

## 4. Extraction (messy message → order)

### Input → text
| Input | How |
|---|---|
| Voice note (`.opus`/`.ogg` from WhatsApp) | S3 → Transcribe batch job with `IdentifyLanguage` and `LanguageOptions = [hi-IN, te-IN, en-IN]`. Test that Transcribe accepts WhatsApp's `.opus` files directly; if not, convert to `.ogg` or `.mp3` with an ffmpeg Lambda layer |
| Photo (handwritten slip, measurement chart, design picture) | Claude vision on Bedrock reads the measurements. A design picture is attached to the order as a reference |
| Text (pasted chat) | Used as-is |

### Text → Order (one Claude call with structured output)
- **Model:** `anthropic.claude-opus-5-5` through `AnthropicBedrockMantle` (fall back to `anthropic.claude-sonnet-5-5` if that's all you have access to). Use `output_config.format` with a JSON schema.
- **Input:** the transcript or text, the photo, **today's date** (so "next Saturday" becomes a real date), the shop's item catalogue, and existing customers (to match names).
- **Output:**
```json
{
  "customer": {"name": "Priya", "phone": "+91…", "language": "te"},
  "items": [{"type": "designer_blouse", "qty": 1, "notes": "boat neck, back hooks"}],
  "measurements": {"bust": {"value": 34, "unit": "in", "source": "చాతీ 34"}, "waist": {...}},
  "delivery_date": {"value": "2026-12-22", "source": "ఈ నెల 22 కి కావాలి"},
  "trial_date": null,
  "price": {"value": 1800, "source": "1800 అన్నారు"},
  "advance_paid": {"value": 500, "source": "500 advance GPay చేశాను"},
  "uncertain_fields": ["waist"],
  "questions_for_tailor": ["Waist sounded like 28 or 29 — which one?"]
}
```
- **Rules in the prompt:** never invent a measurement. Anything not said is `null`. Every value needs a `source` quote. Dates are resolved against today's date.
- **The UI:** the draft order shows each field with a "🔍" that reveals its source quote. Uncertain fields are yellow, and **nothing is saved until the tailor taps Confirm**.

### Evaluate it (Day 3): this is your strength
Build **10–15 test messages** (real ones from the tailor with permission, plus ones you record yourself in Hindi, Telugu and English, including mixed-language ones) with the correct orders written by hand. Report field accuracy in the README: "Delivery date correct 14/15, measurements 93% of fields." Judges rarely see measured numbers.

---

## 5. Data model (DynamoDB, single shop for the demo)

Tasks are **not stored**: the plan is recomputed from open orders on every request (milliseconds for a season's orders), so it can never be stale.


| Table | PK | SK | Fields |
|---|---|---|---|
| `Shop` | `shopId` | — | name, language, hours/day, workdays, helpers, buffer days, item catalogue |
| `Orders` | `shopId` | `orderId` | customer, items, measurements, dates, price, advance, status (`draft`, `confirmed`, `in_progress`, `trial`, `ready`, `delivered`), sources, input S3 key |
| `Customers` | `shopId` | `phone` | name, language, past measurements (reuse them for repeat customers) |

## 6. API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/uploads` | Get a presigned S3 URL for a voice note or photo |
| `POST` | `/ingest` | `{s3Key or text}` → starts the IngestWorkflow → returns `draftId` |
| `GET` | `/orders/{id}` | Draft or order, with sources and capacity verdict |
| `POST` | `/orders/{id}/confirm` | Save, with any edits; tasks are re-planned |
| `POST` | `/check` | Capacity check for a date the tailor types ("what if the 23rd?") |
| `GET` | `/today` | Today's plan + audio URL |
| `POST` | `/orders/{id}/notify` | `{event: trial | ready | delay}` → message in the customer's language + `wa.me` link |
| `PUT` | `/shop` | Settings: hours, helpers, item times |

## 7. App screens (mobile first: big buttons, few words, works on a cheap Android phone)

1. **Today:** "▶ Play morning plan", then today's stitching list in order with tick boxes, and "3 trials today" with times.
2. **New order:** after sharing, a progress line ("Listening… Reading… Checking your calendar…"), then the **draft card**: fields with 🔍 sources, yellow uncertain fields, and the **capacity verdict banner** with "Offer the 25th" (copies a reply to the customer) or "Accept".
3. **Orders:** a list by delivery date with colour by status. One-tap Notify buttons.
4. **Settings:** hours, helpers, item times, language (Telugu, Hindi, English for the interface text).

Write interface text in the tailor's language from day one; build a Telugu/Hindi/English text table early.

---

## 8. Four-day schedule

**A = backend and AWS** (CDK, pipeline, capacity engine, scheduler). **B = AI and app** (extraction, prompts, evaluation set, PWA). Both of you must be able to explain everything.

### Day 1 (Dec 17): ✅ code done, see README "Day 1: what you need to do"
| A | B |
|---|---|
| **Tailor interviews (both of you, go/no-go).** Get item times and 3–5 sample voice notes or photos, with permission | Same |
| Check Bedrock model access. CDK skeleton: S3, DynamoDB, HTTP API | Test Transcribe on a real WhatsApp `.opus` voice note in Telugu and Hindi |
| Capacity engine in pure Python with unit tests (no AWS needed) | Extraction prompt + JSON schema, tested locally on the samples |

**Milestone 1 (tonight):** a sample voice note → transcript → order JSON on the terminal, plus the capacity engine giving the right "Offer the 25th" answer in a unit test.

### Day 2 (Dec 18): ✅ code done, see README "Day 1 + Day 2: what you need to do"
| A | B |
|---|---|
| IngestWorkflow (Step Functions): Transcribe → extract → check. Presigned uploads | Photo extraction (handwritten slip). Source quotes + uncertain fields |
| `/orders`, `/confirm`, `/check` endpoints; tasks re-planned on confirm | PWA skeleton: Web Share Target, upload, draft card |

**Milestone 2:** share a voice note from WhatsApp on a real Android phone → the draft order appears with a capacity verdict.

### Day 3 (Dec 19): ✅ code done (morning plan + Polly, notify, Today/Orders/Calendar/Settings screens, 13-message eval set); see TEAMMATE_SETUP §9
| A | B |
|---|---|
| Morning plan: EventBridge Scheduler → plan → Claude summary → Polly audio | Today, Orders and Settings screens; Telugu/Hindi/English interface text |
| Notify endpoint: message in the customer's language + `wa.me` link | Evaluation set (10–15 messages) + accuracy script; fix the prompt where it fails |
| Seed a realistic busy-season dataset (25 orders) for the demo | Polish: loading states, big touch targets, works on a slow connection |

**Code freeze at 11 PM.**

### Day 4 (Dec 20): docs ready (README, SUBMISSION.md); filming + eval numbers + submit are on you
- **Morning:** film the tailor using it (20–30 s), then record the demo video.
- **Midday:** README (problem, the tailor's quote, architecture, AWS service table, capacity algorithm, accuracy numbers, privacy, honest limitations).
- **Afternoon:** Builder Center blog post, then submit early.

---

## 9. Demo video script (under 3:00). Final version with timings: `SUBMISSION.md` §2
1. **0:00–0:25.** The tailor on camera: *"Wedding season I get 40 orders. Last year I missed two deliveries, and one bride cried."* (Use only what they actually say.)
2. **0:25–1:05.** Share a real Telugu voice note from WhatsApp → "Listening… Reading…" → a draft order with measurements, date and advance. Tap 🔍 on the date to show the quote it came from.
3. **1:05–1:40.** The capacity banner: **"Not by the 22nd. 65.5 h due by the 21st, only 64 h available. Offer the 25th."** Tap → a ready reply for the customer.
4. **1:40–2:10.** Next morning: "▶ Play morning plan" (audio), then the stitching list. Tap Notify → a Telugu message opens in WhatsApp.
5. **2:10–2:45.** Architecture diagram + accuracy numbers ("dates correct 14/15").
6. **2:45–3:00.** *"Busy season, no missed deliveries."* Mention that it also fits home bakers at Christmas.

---

## 10. Risks and fallbacks

| Risk | Fallback |
|---|---|
| No tailor confirms the problem today | Don't build it; continue Handover Exam |
| Transcribe struggles with noisy or code-mixed voice notes | Show the transcript, let the tailor correct it, and report accuracy honestly. Mixed-language notes go through Transcribe with language identification; test on Day 1 |
| WhatsApp `.opus` not accepted by Transcribe | ffmpeg Lambda layer converts to `.ogg`/`.mp3` |
| Web Share Target fiddly on the demo phone | "Upload" button + record-in-app as a fallback; test on the real phone on Day 2 |
| No Telugu voice in Polly | Telugu text plan; Hindi/English audio. Say so in the README |
| Item-time estimates are wrong | They are editable per shop; use the tailor's own numbers in the demo |
| Judges say "order apps already exist" | Lead the pitch with the capacity check and voice-first input, not with "order management" |
| Privacy (customer phone numbers, measurements) | Delete raw uploads after 30 days, encrypt S3 and DynamoDB (default), never put real customer data in the repo |
