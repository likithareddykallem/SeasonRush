# Season Rush: setup and test guide (Day 1 → Day 4)

For the teammate with the **Android phone**. Follow the steps in order: each one says what you should see. Total time is about 2–3 hours, most of it waiting for installs and the first deploy.

When something doesn't match "you should see", **stop, take a screenshot of the whole terminal, and send it** in the team chat. Don't try random fixes.

**What you need:**
- A laptop (Windows or Mac)
- An **Android phone** with Chrome and WhatsApp
- Access to our AWS account (step 2)
- About 2 GB free disk space

---

## 1. Install the tools (once, ~20 min)

Install these four. Accept the defaults in each installer.

| Tool | Where | Windows note |
|---|---|---|
| Git | https://git-scm.com/downloads | defaults are fine |
| Python **3.12 or 3.13** | https://www.python.org/downloads/ | ✅ tick **"Add python.exe to PATH"** on the first screen |
| Node.js **22 LTS** | https://nodejs.org/ | Vite needs Node 20.19+ or 22.12+ |
| AWS CLI v2 | https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html | the `.msi` installer |

**Close every terminal and open a new PowerShell** (Mac: Terminal), then check:
```powershell
git --version
python --version
node --version
aws --version
```
**You should see** 4 version numbers, with Python 3.12.x or 3.13.x and Node v22.x.
- `python` opens the Microsoft Store? Use `py` instead of `python` everywhere below. Or reinstall Python with "Add to PATH" ticked.
- Mac: use `python3` instead of `python`.

---

## 2. Get AWS access (~10 min)

We use **one AWS account** for the team (the one with the hackathon credits). The account owner does part A.

**A. Account owner, in the AWS console:**
1. Go to IAM → Users → **Create user**, and name it after your teammate.
2. Choose **Attach policies directly** → `AdministratorAccess`. This is only for the hackathon; delete the user afterwards.
3. Open the user → Security credentials → **Create access key** → "Command Line Interface (CLI)".
4. Send the Access key ID and Secret access key **in a private message**. Never put them in the team group, the repo or a screenshot.

**B. Teammate, in the terminal:**
```powershell
aws configure
```
Answer the four questions like this:
```
AWS Access Key ID:     <paste>
AWS Secret Access Key: <paste>
Default region name:   ap-south-1
Default output format: json
```
Check it:
```powershell
aws sts get-caller-identity
```
**You should see** JSON with `"Account": "…"` and your user's ARN.

---

## 3. Get the code and run the tests (~10 min)

**Windows (PowerShell):**
```powershell
cd $HOME\Desktop
git clone https://github.com/likithareddykallem/SeasonRush SeasonRush
cd SeasonRush
python -m venv .venv
.venv\Scripts\Activate.ps1
```
- If you see *"running scripts is disabled on this system"*, run this once, then repeat the last line:
  ```powershell
  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
  ```

**Mac:**
```bash
cd ~/Desktop && git clone https://github.com/likithareddykallem/SeasonRush SeasonRush && cd SeasonRush
python3 -m venv .venv && source .venv/bin/activate
```

Your prompt now starts with `(.venv)`. **Every later step assumes you're in the `SeasonRush` folder with `(.venv)` showing.** In a new terminal, run `cd` to the folder and the activate line again.

```powershell
pip install -r requirements-dev.txt
pytest -q
```
**You should see** `93 passed`.

---

## 4. Try the app with no AWS (~10 min)

This proves the app works before any cloud setup. You need **two terminals**, both in the SeasonRush folder.

**Terminal 1 (with `(.venv)` active):**
```powershell
python scripts/dev_server.py --fake
```
You should see `Season Rush dev API on http://localhost:8787 [FAKE (no AWS)] … 27 demo orders`. Leave it running.

**Terminal 2:**
```powershell
cd web
npm install
npm run dev
```
You should see `Local: http://localhost:5173/`.

Open **http://localhost:5173** in Chrome on the laptop. Then:
1. Tap **⌨️** (the third big button), paste any text, and tap the button below it.
2. **You should see** "చదువుతోంది…" ("Reading…"), then a **red banner**: "22 డిసెం… కి కుదరదు" ("can't do it by the 22nd") with a white button "25 డిసెం… చెప్పండి" ("offer the 25th").
3. Tap that button. **You should see** the banner turn **green**.
4. Tap **✔ ఆర్డర్ ఖాయం చేయండి** ("confirm order"). Then open the 📋 tab: **Sneha** is in the list.
5. ⚙️ Settings → **English** switches the language.

`--fake` always returns the same canned order (Sneha's blouse) whatever you type. That's expected; real reading starts in step 5.

Stop both terminals with **Ctrl+C**.

---

## 5. Turn on Claude in Amazon Bedrock (~10–30 min)

1. In the AWS console, switch the region (top right) to **US East (N. Virginia) us-east-1**. Claude is called there.
2. Go to **Amazon Bedrock** → **Model access** (or Model catalog). Request **Anthropic Claude Opus 5.5** and **Claude Sonnet 5.5**.
3. If it asks for an **Anthropic use-case form**, fill it in: "Hackathon project: reading tailoring orders from customer messages." Approval usually takes minutes.

Then, in the terminal (with `(.venv)` active):
```powershell
python scripts/smoke_bedrock.py
```
**You should see** `WORKS anthropic.claude-opus-5-5` (and Sonnet).
- If you see `401` / `403` / `AccessDenied`, access isn't approved yet or step 2 credentials are wrong. Wait 10 minutes and retry. If it still fails, send a screenshot.
- If only Sonnet says WORKS, note it: in step 6, add `-c extractModel=anthropic.claude-sonnet-5-5` to the deploy command.

```powershell
python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt
```
**You should see**:
- a "DRAFT ORDER" with customer Sneha, a designer blouse, and measurements with “quotes” from the message;
- then `⚠️ Not by 22 Dec … Offer 25 Dec`.

```powershell
python scripts/eval_extraction.py
```
**You should see** a table of fields with ✓/✗ and an accuracy %. Save the whole output to send back.

---

## 6. Deploy everything to AWS (~15–25 min, mostly waiting)

**Choose a 4-digit shop PIN** (not 1234). Share it with the team privately. Below, replace `4821` with your PIN.

**Windows (PowerShell), one line at a time:**
```powershell
$env:SEASONRUSH_REGION="ap-south-1"
cd web; npm run build; cd ..
cd infra
npx aws-cdk@2 bootstrap
npx aws-cdk@2 deploy SeasonRushStack -c pin=4821 -c demoToday=2026-12-17
cd ..
```
**Mac:** use `export SEASONRUSH_REGION=ap-south-1`, and `&&` in place of `;`.

What happens:
- `bootstrap` is needed once per account. Answer **y** if asked.
- `deploy` first builds a "Lambda layer" (about a minute; a pip notice is normal). It then shows a list of IAM changes and asks **"Do you wish to deploy these changes (y/n)?"**: type **y**.
- The CloudFront step takes the longest (5–15 minutes). That's normal.
- `demoToday=2026-12-17` freezes the app's date on the demo day, so the demo story always works. That's intended.

**You should see** at the end `✅ SeasonRushStack` and **Outputs**, including:
```
SeasonRushStack.ApiUrl = https://xxxx.execute-api.ap-south-1.amazonaws.com
SeasonRushStack.AppUrl = https://dxxxxxxxx.cloudfront.net
```
**Copy the `AppUrl`**: the phone needs it.

If the deploy fails, screenshot the **first red error line** and send it. Most likely:
- `python: not found`: `(.venv)` isn't active.
- `AmazonBedrockMantleInferenceAccess does not exist`: tell Likitha. It's a one-line fix.

Now load the demo orders and test the cloud API:
```powershell
python scripts/seed_demo.py --reset
python scripts/smoke_api.py --pin 4821
```
**You should see**:
```
seeded shop 'Lakshmi Tailors' and 27 orders …
✅ GET /shop -> Lakshmi Tailors, today=2026-12-17
✅ POST /ingest -> o-…
      0.0s  queued / reading / checking / ready
✅ draft: Sneha, [(1, 'designer_blouse')], delivery 2026-12-22 …
📅 Not by 22 Dec. … Offer 25 Dec. …
✅ POST /check 2026-12-25 -> fits=True
```
If it ends with `failed`:
1. Open the AWS console (region **Mumbai ap-south-1**) → Step Functions → **IngestWorkflow**.
2. Click the newest (red) execution, then the red step.
3. Screenshot the error.

---

## 7. Test on the Android phone (~30 min). This is Milestone 2.

**Before you start:** the demo order's phone number (9876543210) is made up. Before tapping any **WhatsApp reply** button, **change the Phone field to your own number**, so nothing goes to a stranger.

### 7a. Install the app
1. On the phone, open the **AppUrl** (https://…cloudfront.net) in **Chrome**. Not Samsung Internet, not the WhatsApp in-app browser.
2. Tap ⚙️ (bottom right) → type the **PIN** in "షాప్ PIN" ("Shop PIN") → **సేవ్** ("Save").
3. Chrome menu **⋮** → **Add to Home screen** → **Install**. If it only says "Create shortcut", that's fine too. Wait until the app icon appears on the home screen.
4. **Close Chrome** and open **Season Rush from the home-screen icon**. It should open full screen, with no address bar.

### 7b. Typed message
1. Tap ⌨️ and paste:
   ```
   నమస్తే అన్నా, నా పేరు స్నేహ. పెళ్లికి ఒక డిజైనర్ బ్లౌజ్ కావాలి, ఈ నెల 22 కి కావాలి. చాతీ 34, నడుము 28. 1800 అన్నారు కదా, 500 అడ్వాన్స్ GPay చేశాను.
   ```
2. Tap the read button. **You should see** progress, then the red banner "22 … కి కుదరదు" ("can't do it by the 22nd") and "25 … చెప్పండి" ("offer the 25th").
3. Tap a **🔍** next to a field. **You should see** "వాళ్ళు అన్నది: “…”" ("They said: “…”"): the exact words from the message.
4. Tap **"25 … చెప్పండి"** ("offer the 25th"). The banner turns **green**.
5. Change Phone to **your own number**, then tap **💬 WhatsApp లో జవాబు** ("Reply on WhatsApp"). WhatsApp should open with a Telugu message for the 25th. Don't send it, just check it.
6. Go back and tap **✔ ఆర్డర్ ఖాయం చేయండి** ("Confirm order"). Then the 📋 tab: Sneha appears.

### 7c. ⭐ Share a voice note from WhatsApp (the key test)
1. Ask a friend or Likitha to send you a **WhatsApp voice note** saying this (in Telugu, naturally, not word for word):
   > "నమస్తే అన్నా, నా పేరు స్నేహ. ఒక డిజైనర్ బ్లౌజ్ కావాలి, ఈ నెల 22 కి కావాలి. చాతీ 34, నడుము 28. 1800 అన్నారు, 500 అడ్వాన్స్ GPay చేశాను."
   ("Hello brother, my name is Sneha. I need a designer blouse by the 22nd of this month. Bust 34, waist 28. You said 1800; I've paid 500 advance on GPay.")

   And a Hindi one:
   > "नमस्ते भैया, मैं फ़राह बोल रही हूँ. मुझे दो सलवार सूट चाहिए, 24 तारीख तक. एडवांस 1000 भेज दिया है."
   ("Hello brother, this is Farah. I need two salwar suits by the 24th. I've sent 1000 advance.")
2. In WhatsApp, **long-press the voice note** → tap **⋮** (top right) → **Share** → pick **Season Rush**.
3. **You should see** the app open with "WhatsApp నుండి వచ్చింది" ("Received from WhatsApp"), then "వాయిస్ నోట్ వింటోంది…" ("Listening to the voice note…", 20–60 s), "ఆర్డర్ చదువుతోంది…" ("Reading the order…"), "క్యాలెండర్ చూస్తోంది…" ("Checking your calendar…"), and finally the draft.
4. Open **"💬 మేము విన్నది"** ("What we heard") at the bottom: it shows what Transcribe heard.
5. **Screen-record this whole flow** (Android quick settings → Screen record). We may use it in the demo video.

If **Season Rush is missing from the Share list**:
- Make sure step 7a.3 installed it. Open the app once from its home-screen icon, then try again.
- If it's still missing, use **📎** in the app and pick the voice note file (WhatsApp → Media → WhatsApp Voice Notes). Tell us it was missing.

### 7d. Other inputs
- **🎙️ Record** inside the app (allow the microphone), speak an order, then tap ⏹.
- **📎** a photo of a **handwritten measurement slip** (write one yourself: name, "blouse", "chest 36, waist 30", a date).

---

## 8. Send back to the team chat

1. Output of step 5: `smoke_bedrock`, `ingest_local` and the **eval_extraction table**.
2. Output of step 6: `smoke_api` (or the error screenshot).
3. For each phone test (7b, 7c Telugu, 7c Hindi, 7d record, 7d photo): ✅ or ❌, plus a screenshot of the draft card. Especially note:
   - any **wrong field** (name, date, price, measurement);
   - anything confusing on screen;
   - how long the voice note took, start to draft.
4. The screen recording from 7c.
5. The `AppUrl` and the PIN (privately).

## 9. Day 3 + Day 4 update: redeploy and test the new screens (~40 min)

The app now has 5 tabs: ☀️ **Today**, 📋 **Orders**, ＋ **New order**, 📅 **Calendar** and ⚙️ **Settings**. Tip: switch the language to **English** in ⚙️ while testing, so you can match the labels below; switch back to తెలుగు afterwards.

### 9a. Update and redeploy (laptop)
```powershell
cd C:\Users\<you>\Desktop\SeasonRush
git pull
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
cd web; npm install; npm run build; cd ..
cd infra; npx aws-cdk@2 deploy SeasonRushStack -c pin=<PIN> -c demoToday=2026-12-17; cd ..
python scripts/seed_demo.py --reset
python scripts/check_aws.py --pin <PIN>
```
`pytest` should say about 150 passed. The deploy adds a **morning** Lambda, a 7 AM schedule and Polly permissions; say yes to the IAM changes. `check_aws.py` checks every AWS piece and prints ✅ / ⚠️ / ❌ with a fix for each problem. **Send the whole output to the team chat.** It takes about 3 minutes (the voice-note check waits for Transcribe).

On the phone, close and reopen the installed app (pull down to refresh if it looks old).

### 9b. Test each screen (✅ or ❌ + screenshot for each)
1. **☀️ Today:** a stitching list (Swathi, Ramesh, Anitha…), "16 of 16 h", deliveries, and money to collect this week.
2. **Morning plan:** tap **Make today's plan**. Within about 30 s a short summary appears, in the shop's language.
   - In ⚙️, set the language to **हिंदी**, save, go back to ☀️ and tap **Make it again**. A **▶** button appears: it should **speak in Hindi**. Try English too.
   - In Telugu you get text only, with a note "no Telugu voice in Polly". That's expected.
3. **Tick a job** on the Today list. It should stay ticked, and the hours should update.
4. **📅 Calendar:** 17–24 Dec red/orange, 25 Dec onwards green. Tap 22 → "Nothing more fits". Tap 28 → "You can still promise … h ≈ n × Blouse".
5. **📋 Orders:** tap an order → **Ready** (status changes) → **✅ Ready msg** → the message appears in the customer's language → **Open in WhatsApp** opens a chat with that text. Also try **⏰ Delay msg** with a new date: the order's due date should change.
6. **⚙️ Settings:** change Helpers from 1 to 2 → **Save shop settings**. Then **＋** → type "Sneha, designer blouse, 22nd" → it should now say ✅ fits (more hands). Set Helpers back to 1 and save.
7. **Baker preset (for the video ending):** ⚙️ → Item list → **🎂 Home baker (Christmas)** (saves at once) → 📅 Calendar. Then tap **🧵 Tailor** and run `python scripts/seed_demo.py --reset` again.

### 9c. Accuracy numbers for the README (laptop, ~5 min)
```powershell
python scripts/eval_extraction.py --write
```
Send the printed table. It also writes `eval/RESULTS.md`: commit and push it (`git add eval/RESULTS.md; git commit -m "eval results"; git push`).
If you have real voice notes from the tailor (with permission), put them in `eval/private/samples/` with an answer file in `eval/private/expected/` (same format as `eval/expected/`), and run it again. They are never committed.

### 9d. Day 4: record the demo
Follow **`SUBMISSION.md` section 2**. Before recording, run `python scripts/seed_demo.py --reset`, then put the phone on Do Not Disturb and use the built-in screen recorder.

---

## Cost and safety
- Every order calls Claude once (a few US cents), and Transcribe charges per minute of audio. Testing costs very little, but don't loop scripts.
- Never commit `.env` files or keys, and never paste the secret key anywhere.
- After the hackathon, delete everything with `cd infra; npx aws-cdk@2 destroy SeasonRushStack`, then delete the IAM user.
