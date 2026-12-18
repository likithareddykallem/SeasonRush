# Submission kit (Dec 20)

Everything needed to submit Season Rush: what to check, what to film, and the text to paste.
**Never write numbers or quotes that didn't happen.** Fill every `[…]` with something real, or delete the sentence.

## 1. Checklist (in this order)

**Morning: make sure it works on the deployed app**
- [ ] `git pull`, then redeploy: `cd web && npm run build && cd ../infra && npx aws-cdk@2 deploy SeasonRushStack -c pin=<PIN> -c demoToday=2026-12-17`
- [ ] `python scripts/seed_demo.py --reset` then **`python scripts/check_aws.py --pin <PIN>`**. It checks Bedrock, Polly, Transcribe (with a real Hindi voice note it makes with Polly), Step Functions, the 7 AM schedule, S3 privacy, the CloudFront app, the PIN, the demo story, the morning plan with audio and customer messages. You want **0 failed**. Then run `seed_demo.py --reset` again, because the check leaves a fresh morning plan.
- [ ] On the Android phone: Share a real Telugu voice note from WhatsApp → draft appears.
- [ ] Today tab → **Make today's plan**, switch Settings to हिंदी, make it again → ▶ plays Hindi audio.
- [ ] Orders → any order → **Ready msg** → **Open in WhatsApp** opens with the text.
- [ ] `python scripts/eval_extraction.py --write`, then copy the summary line from `eval/RESULTS.md` into the README's *Accuracy* section. Commit `eval/RESULTS.md`.
- [ ] Replace the tailor's quote placeholder in the README with what they really said (or delete it).

**Midday: video** (script in section 2). Upload to YouTube as *Unlisted*, check it plays logged out, and keep it **under 3:00**.

**Afternoon: write-up, blog, submit**
- [ ] Builder Center blog post (section 4). Publish, then copy its link.
- [ ] Submit the form (section 3) with: repo link, video link, blog link, team names.
- [ ] Repo is **public**, the README shows the screenshots, and there are no secrets in git (`git log -p | grep -i "aws_secret\|AKIA"` prints nothing).
- [ ] After submitting, leave the stack running until judging ends (cost is cents/day: Lambdas, DynamoDB on-demand). Delete it after: `npx aws-cdk@2 destroy SeasonRushStack`.

## 2. Demo video (target 2:45)

Record the phone screen with Android's built-in screen recorder, and the voice-over separately on a quiet laptop mic. Edit in CapCut or Clipchamp. Before recording, run `seed_demo.py --reset` so the numbers match this script. Switch the phone to Do Not Disturb, set the language to English for the first half, and set brightness to max.

| Time | Screen | Voice-over (say it in your own words) |
|---|---|---|
| 0:00–0:20 | The tailor at the machine, or photos of a busy shop + WhatsApp full of voice notes | "In wedding season a neighbourhood tailor gets 40 orders in a few weeks, mostly as WhatsApp voice notes in Telugu and Hindi. They say yes to everyone and find out on the 21st that three blouses can't be done." *(If the tailor said something on camera, use their words here instead.)* |
| 0:20–0:30 | Title card: **Season Rush**: *can I take this order?* | "Season Rush answers that before they say yes." |
| 0:30–1:00 | WhatsApp → long-press a Telugu voice note → Share → Season Rush → *Listening… Reading… Checking your calendar…* → draft | "The tailor just forwards the voice note. Amazon Transcribe detects it's Telugu, and Claude on Amazon Bedrock pulls out the customer, the blouse, measurements, the date and the advance." |
| 1:00–1:15 | Tap 🔍 on the date, then on a measurement; show a ⚠️ yellow field | "Every value shows the exact words it came from. Anything Claude can't point to in the message is flagged, so it never invents a measurement." |
| 1:15–1:45 | The red banner: **Not by 22 Dec · 65.5 h due, only 64 h · Offer 25 Dec · or move Priya's order** → tap **Offer 25 Dec** → green → **Reply on WhatsApp** | "Now the important part. Season Rush plans every open order hour by hour. The 22nd doesn't fit: 65 and a half hours of work are due, and they only have 64. It offers the 25th, or tells them whose order could move. This is plain code, not AI, so it's the same answer every time. One tap and the reply goes to the customer." |
| 1:45–2:00 | Calendar tab: tap 22 (red) then 25 (green, "≈ n × Blouse") | "Season Pulse shows, for every date, how much more they can still promise." |
| 2:00–2:20 | Today tab: ▶ morning plan audio playing (Hindi), the stitching list, tick one job | "At 7 every morning EventBridge Scheduler builds today's plan. Claude writes a short summary and Amazon Polly reads it aloud." |
| 2:20–2:35 | Orders → Zoya → **Trial msg** (Hindi text) → Open in WhatsApp | "Customer updates are written in the customer's language and open in WhatsApp, ready to send." |
| 2:35–2:50 | Architecture diagram from the README + the accuracy line from `eval/RESULTS.md` | "It's all on AWS, built with CDK: Step Functions, Transcribe, Bedrock, Polly, Lambda, DynamoDB. On our test set of 13 messages it got [X]% of fields right." |
| 2:50–3:00 | Settings → Item list → 🎂 Home baker (Christmas) | "And because it's just hours and deadlines, a home baker can plan Christmas cakes with it too. Season Rush: busy season, no missed deliveries." |

Backup if Share fails during recording: use 🎙️ record in the app, or ⌨️ paste the text from `eval/samples/te_sneha_blouse.txt`.

## 3. Write-up for the submission form

**Project name:** Season Rush

**One line:** Turns WhatsApp voice notes into tailoring orders and tells the tailor, before they say yes, whether they can really deliver by that date.

**Description** (adjust the length to the form):

> Neighbourhood tailors in India take most of their year's orders in a few wedding-season weeks. The orders come as WhatsApp voice notes in Telugu and Hindi, photos of measurement notebooks and half-sentences, and the schedule lives in the tailor's head. So they say yes to everyone, then miss deliveries.
>
> Season Rush lets the tailor forward a voice note, photo or message from WhatsApp with the phone's Share button. Amazon Transcribe identifies the language (Telugu, Hindi or English) and transcribes it. Claude on Amazon Bedrock turns it into an order with structured output, attaching the exact quote behind every value, and anything it can't ground is flagged for the tailor. Then a deterministic capacity engine plans all open work earliest-deadline-first into the shop's real working hours. It answers: "Not by the 22nd: 65.5 hours due, only 64 available. Offer the 25th, or move Priya's order." We deliberately don't let the AI decide this, because a wrong "yes" means a bride without her blouse.
>
> Every morning EventBridge Scheduler triggers a plan. Claude writes a two-sentence summary in the shop's language, and Amazon Polly reads it aloud. Customer updates (trial, ready, delay) are written in the customer's language and open in WhatsApp with one tap. Season Pulse shows a 5-week calendar of how much work the tailor can still promise for each date.
>
> AWS: Bedrock (Claude), Transcribe, Polly, Step Functions, EventBridge Scheduler, Lambda, API Gateway, DynamoDB, S3, CloudFront, all deployed as one CDK stack. Tested with pytest + moto (150+ tests, including property tests that the calendar and the order check always agree) and a Playwright pass over every screen. Extraction accuracy on our multilingual test set: [X]% of fields ([see eval/RESULTS.md]).

**AWS services used:** Amazon Bedrock, Amazon Transcribe, Amazon Polly, AWS Step Functions, Amazon EventBridge Scheduler, AWS Lambda, Amazon API Gateway, Amazon DynamoDB, Amazon S3, Amazon CloudFront, AWS CDK, Amazon CloudWatch Logs

**Theme fit:** winter is wedding season in India (and Christmas for bakers): the busiest, most stressful weeks of a small shop's year.

## 4. AWS Builder Center blog post (draft)

**Title:** Can I take this order? Building a wedding-season planner for tailors with Amazon Bedrock and Step Functions

**Tags:** Amazon Bedrock, AWS Step Functions, Amazon Transcribe, Generative AI, India

---

Every December, the tailor near our house stops sleeping. Winter is wedding season in India, and a neighbourhood tailor can get [N] orders in a few weeks, almost all of them as WhatsApp voice notes like *"అక్కా, Sneha ki blouse, 22nd ki kavali, advance 500 ichanu"* ("Sister, Sneha's blouse, needed by the 22nd, I paid 500 advance"). The schedule lives in their head. They say yes to everyone.

For WeMakeDevs Winter Hacks we built **Season Rush**: forward the voice note, and before you reply it tells you whether you can really deliver.

### The one question

[Optional: one or two sentences from your tailor interview: what they told you about missed deliveries.]

We noticed order-management apps for tailors already exist. None of them answers the question asked while the customer waits on WhatsApp: *can I promise the 22nd?* So we built everything around that.

### Architecture

[Insert the architecture diagram from the README as an image]

1. **In:** the phone's Share button (a PWA registered as a Web Share Target) uploads the voice note straight to S3 with a presigned URL. We can't read WhatsApp automatically without the Business API, and Share works today.
2. **Step Functions IngestWorkflow:**
   - **Transcribe** with language identification over `te-IN`, `hi-IN` and `en-IN`.
   - **Extract** with Claude on Amazon Bedrock, using JSON-schema structured output. Every field comes with a `source` quote.
   - **Check** with the capacity engine.

   Retries handle Bedrock throttling, and a catch-all writes the error onto the draft, so the app never spins forever.
3. **Out:** the tailor edits and confirms. Customer messages open as `wa.me` links.
4. **Every morning,** EventBridge Scheduler runs a Lambda at 07:00 Asia/Kolkata. Claude writes the summary, and Polly turns it into an MP3 in S3.

### Lesson 1: don't let the model do arithmetic that matters

Our first instinct was to ask the model "does this order fit?". We didn't. The capacity check is a few hundred lines of plain Python:
- Expand orders into tasks (hours per garment, minus work done).
- Schedule them earliest-deadline-first into each day's hours (owner + helpers, Sundays off, a buffer day for trials).
- If the new order doesn't fit, search for the earliest safe date, and for one order that could move instead.

The calendar view uses the classic feasibility condition: for every deadline, work due ≤ hours available. A property test checks on 40 random shops that the calendar and the check always agree.

That test suite earned its place: it caught a bug where we refused an order while showing "63.5 h due, only 64 h available". The deadline that really broke belonged to a *later* order. Now the message names the right deadline, and another property test makes sure a refusal always shows more hours due than available.

### Lesson 2: make the model show its work

The schema requires a `source` quote for every value. After the call, plain Python checks that each quote really appears in the transcript, that measurements are plausible (centimetres converted to inches), and that dates aren't in the past. Anything that fails is shown in yellow. In the app you tap 🔍 next to a field and see the words it came from. That is what makes a tailor trust it.

### Lesson 3: Indian languages on AWS, honestly

- Transcribe handles Telugu and Hindi in batch mode with automatic language identification, which suits voice notes.
- Polly has no Telugu voice yet, so Telugu shops get the morning plan as text, and Hindi and English shops get audio (neural Kajal voice).
- Claude writes customer messages in Telugu, Hindi or English from the order's facts only. If Bedrock is slow, a template takes over, so the tailor never waits.

### Results

On 13 hand-written test messages (Telugu, romanised Telugu, Hindi, Hinglish, English; including centimetres, "kal", missing dates and two garments in one note), [X]% of fields were right. [Add one honest sentence about what it got wrong.]

### Built with Claude Code

We're a team of two students, and we had four days. Claude Code wrote most of the code with us. Just as important, after every change it ran the tests, the CDK synth and a Playwright pass over every screen, which is how the bugs above were found before the demo rather than during it.

**Try it / code:** https://github.com/likithareddykallem/SeasonRush · **Demo video:** [link]
