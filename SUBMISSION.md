# Submission kit (Sunday, Dec 20)

**Deadline: midnight IST, strict. Aim to submit by 7 PM.**
Never write numbers or quotes that didn't happen. Fill every `[…]` with something real, or delete the sentence.

## 1. Checklist (in this order)

**Make sure it works**
- [x] Free Gemini key in `.env`, then `python scripts/smoke_ai.py`
- [x] `python scripts/put_keys.py` copies the key to AWS
- [ ] `python scripts/seed_demo.py --reset`, then `python scripts/check_aws.py --pin <PIN>`: you want **0 failed**
- [x] `python scripts/eval_extraction.py --write`, then put the result in the README, the write-up and the blog
- [ ] The teammate finishes Part A of [`TEAMMATE_SETUP.md`](TEAMMATE_SETUP.md) on the Android phone
- [ ] `python scripts/seed_demo.py --reset` again, right before filming

**Video**
- [ ] Film it (section 2), **under 3:00**
- [ ] Upload to YouTube as Public or Unlisted, and check that it plays in a private window

**Submit**
- [ ] The final code is on `main`, and the repo opens in a private window
- [ ] Both team members are registered and have verified their student status
- [ ] Optional: publish the blog post (section 4)
- [ ] Submit the form (section 3) with the repo and video links. One submission per team.
- [ ] Keep the AWS app running until judging ends. Afterwards: `cd infra`, then `npx aws-cdk@2 destroy SeasonRushStack`

## 2. Demo video (2:50)

Record the phone with Android's screen recorder and the voice separately. Set the app to English, turn on Do Not Disturb, and use only made-up orders. Never film `--fake` mode.

| Time | Screen | Say (in your own words) |
|---|---|---|
| 0:00–0:20 | A tailor's shop or sewing machine, then WhatsApp voice notes | "In wedding season, a neighbourhood tailor gets orders as WhatsApp voice notes, in Telugu and Hindi. It's easy to say yes to everyone, and find out on the 21st that three blouses can't be done." |
| 0:20–0:28 | Title: **Season Rush: can I take this order?** | "Season Rush answers that before they say yes." |
| 0:28–0:58 | Long-press a Telugu voice note → Share → Season Rush → the order appears | "The tailor just shares the voice note. The app writes down the Telugu and finds the customer, the blouse, the measurements, the date and the advance." |
| 0:58–1:10 | Tap 🔍 on a field, then show a yellow field | "Every value shows the exact words it came from. Anything it can't find in the message is flagged." |
| 1:10–1:38 | Red banner "Not by 22 Dec" → **Offer 25 Dec** → green → **Reply on WhatsApp** | "This is the important part. The 22nd doesn't fit: there's more work due than hours left. It offers the 25th. This is plain code, not AI, so the answer is the same every time." Read out the hours on the screen. |
| 1:38–1:50 | Calendar: tap 22, then 28 | "The calendar shows how much more they can still promise for each date." |
| 1:50–2:08 | Today: ▶ the Hindi morning plan, then tick a job | "At 7 every morning, EventBridge Scheduler builds today's plan, and Amazon Polly reads it aloud." |
| 2:08–2:18 | Orders → **Ready msg** → Open in WhatsApp | "One tap writes the customer an update in their own language." |
| **2:18–2:40** | **AWS console: Step Functions → IngestWorkflow → the run from this voice note, all green. Then the architecture diagram.** | "It runs on AWS: API Gateway, Lambda, Step Functions, DynamoDB, S3, EventBridge Scheduler and Polly, deployed with CDK. Our new account couldn't use Bedrock yet, so Lambda calls Gemini to read the messages. Switching to Bedrock is a setting." |
| 2:40–2:50 | Settings → 🎂 Home baker | "It's just hours and deadlines, so a home baker can plan Christmas cakes with it too. Season Rush: busy season, no missed deliveries." |

**Don't skip 2:18–2:40.** The rules say the video has to show AWS. Hide your account number and email in the console.

**Before 1:50:** in ⚙️ Settings tap **हिंदी**, go to Today and make the plan, so the ▶ button is ready (about 20 seconds). Cut the waiting out of the video.

If Share fails while filming, use 🎙️ Record in the app.

## 3. Write-up for the submission form

**Project name:** Season Rush

**One line:** Turns WhatsApp voice notes into tailoring orders and tells the tailor, before they say yes, whether they can really deliver by that date.

**Description:**

> **The problem.** Winter is wedding season in India, the busiest weeks of the year for a neighbourhood tailor. Orders come as WhatsApp voice notes in Telugu and Hindi, photos of measurement notebooks and half-sentences, and the schedule lives in the tailor's head. It's easy to say yes to everyone and then miss deliveries.
>
> **What we built.** The tailor shares a voice note, photo or message from WhatsApp to Season Rush. It becomes an order, with the exact quote behind every value, and anything the app can't find in the message is flagged. Then our scheduling engine plans all the open work into the shop's real hours and answers: "Not by the 22nd: 65.5 hours due, only 64 available. Offer the 25th, or move Priya's order." We don't let AI decide this, because a wrong "yes" means a bride without her blouse. A calendar shows how much work the shop can still promise for each date, a morning plan is read aloud, and customer updates open in WhatsApp in the customer's language.
>
> **Where AWS fits.** The whole app runs on AWS. API Gateway and Lambda serve the app and its API. Voice notes go to S3 through presigned URLs, and Step Functions runs each one through transcribe, extract and check, with retries. DynamoDB stores the orders. At 7 AM, EventBridge Scheduler builds the day's plan and Amazon Polly speaks it in Hindi or English. The AI key is encrypted in Parameter Store. It's all one CDK stack.
>
> **About the AI.** We built it on Claude on Amazon Bedrock and Amazon Transcribe, and the code still supports both. Our new AWS account was blocked from those services during the hackathon, so this version calls Google's Gemini API from Lambda. Switching back is a redeploy with different options.
>
> **Testing.** 182 automated tests, including tests that the calendar and the order check always agree, and browser checks of every screen. On our 13 multilingual test messages, 98% of fields were right (115 of 117).

**AWS services used:** AWS Lambda, AWS Step Functions, Amazon API Gateway, Amazon DynamoDB, Amazon S3, Amazon EventBridge Scheduler, Amazon Polly, AWS Systems Manager Parameter Store, AWS CDK, Amazon CloudWatch Logs, AWS X-Ray

**Other services:** Google Gemini API (speech-to-text, reading orders, writing messages)

**AI coding tools used:** Claude Code

**Theme fit:** winter is wedding season in India (and Christmas for bakers): the busiest, most stressful weeks of a small shop's year.

## 4. AWS Builder Center blog post (draft)

**Title:** Can I take this order? Building a wedding-season planner for tailors with AWS Step Functions

**Tags:** AWS Step Functions, AWS Lambda, Amazon Polly, Generative AI, India

---

Winter is wedding season in India, the busiest weeks of the year for a neighbourhood tailor. Many orders arrive as WhatsApp voice notes like *"అక్కా, Sneha ki blouse, 22nd ki kavali, advance 500 ichanu"* ("Sister, Sneha's blouse, needed by the 22nd, I paid 500 advance"). The schedule lives in the tailor's head, so it's easy to say yes to everyone.

For WeMakeDevs Winter Hacks we built **Season Rush**: forward the voice note, and before you reply it tells you whether you can really deliver.

### The one question

[Optional: one or two sentences from your tailor interview: what they told you about missed deliveries.]

We noticed order-management apps for tailors already exist. None of them answers the question asked while the customer waits on WhatsApp: *can I promise the 22nd?* So we built everything around that.

### Architecture

[Insert the architecture diagram from the README as an image]

1. **In:** the phone's Share button (a PWA registered as a Web Share Target) uploads the voice note straight to S3 with a presigned URL. We can't read WhatsApp automatically without the Business API, and Share works today.
2. **Step Functions IngestWorkflow:**
   - **Transcribe** the Telugu, Hindi or English.
   - **Extract** the order, using JSON-schema structured output. Every field comes with a `source` quote.
   - **Check** with the capacity engine.

   Retries handle a busy AI service, and a catch-all writes the error onto the draft, so the app never spins forever.
3. **Out:** the tailor edits and confirms. Customer messages open as `wa.me` links.
4. **Every morning,** EventBridge Scheduler runs a Lambda at 07:00 Asia/Kolkata. The AI writes the summary, and Polly turns it into an MP3 in S3.

We built this on Claude on Amazon Bedrock and Amazon Transcribe. Our new AWS account was blocked from both during the hackathon, so the Lambdas call Google's Gemini API for now. The provider is a deploy option, so nothing else in the pipeline had to change.

### Lesson 1: don't let the model do arithmetic that matters

It's tempting to ask the model "does this order fit?". We didn't. The capacity check is a few hundred lines of plain Python:
- Expand orders into tasks (hours per garment, minus work done).
- Schedule them earliest-deadline-first into each day's hours (owner + helpers, Sundays off, a buffer day for trials).
- If the new order doesn't fit, search for the earliest safe date, and for one order that could move instead.

The calendar view uses the classic feasibility condition: for every deadline, work due ≤ hours available. A property test checks on 40 random shops that the calendar and the check always agree.

That test suite earned its place: it caught a bug where we refused an order while showing "63.5 h due, only 64 h available". The deadline that really broke belonged to a *later* order. Now the message names the right deadline, and another property test makes sure a refusal always shows more hours due than available.

### Lesson 2: make the model show its work

The schema requires a `source` quote for every value. After the call, plain Python checks that each quote really appears in the transcript, that measurements are plausible (centimetres converted to inches), and that dates aren't in the past. Anything that fails is shown in yellow. In the app you tap 🔍 next to a field and see the words it came from. That is what makes a tailor trust it.

### Lesson 3: Indian languages, honestly

- Polly has no Telugu voice yet, so Telugu shops get the morning plan as text, and Hindi and English shops get audio (neural Kajal voice).
- The AI writes customer messages in Telugu, Hindi or English from the order's facts only. If it is slow, a template takes over, so the tailor never waits.

### Results

On 13 hand-written test messages (Telugu, romanised Telugu, Hindi, Hinglish, English; including centimetres, "kal", missing dates and two garments in one note), 98% of fields were right (115 of 117), at about 3 seconds per message. It recorded an advance the customer had only promised as ₹0, and picked the wrong language for one mixed message.

### Built with Claude Code

We're a team of two students, and we had four days. Claude Code wrote most of the code with us. Just as important, after every change it ran the tests, the CDK synth and a Playwright pass over every screen, which is how the bugs above were found before the demo rather than during it.

**Try it / code:** https://github.com/likithareddykallem/SeasonRush · **Demo video:** [link]
