# Season Rush: teammate test guide

For the teammate with the **Android phone**. You don't need an AWS account, and nothing here costs money.

| Part | What you do | Time |
|---|---|---|
| **A. Phone** | Install the live app and share a WhatsApp voice note to it | ~20 min |
| **B. Laptop** | Run the app with your own free AI key | ~40 min |

**If time is short, do Part A first.** It's what the judges will see, and only an Android phone can do it.

If something doesn't match "you should see", take a screenshot and send it to the team chat. Don't try random fixes.

**Use made-up orders only.** On the AI's free tier, Google may use what we send to improve its products. Never send a real customer's name, number, message or photo.

---

## Part A: test on the Android phone

**Wait until Likitha says "the live app is updated".** Likitha then sends you two things privately: the **app link** and the **shop PIN**.

### A1. Install the app
1. Open the app link in **Chrome** (not inside WhatsApp, not Samsung Internet).
2. Tap **⚙️** → type the PIN in **షాప్ PIN** (Shop PIN) → **సేవ్** (Save).
3. On the same screen, set the language to **English** while you test, so the labels match this guide.
4. Chrome menu **⋮** → **Add to Home screen** → **Install**.
5. Close Chrome and open **Season Rush from its home-screen icon**. It should open full screen, without an address bar.

**You should see** the Today screen with a stitching list and about 16 hours of work.

### A2. Typed message
1. Tap **＋ New order** → **⌨️ Type or paste message**, and paste:
   ```
   నమస్తే అన్నా, నా పేరు స్నేహ. పెళ్లికి ఒక డిజైనర్ బ్లౌజ్ కావాలి, ఈ నెల 22 కి కావాలి. చాతీ 34, నడుము 28. 1800 అన్నారు కదా, 500 అడ్వాన్స్ GPay చేశాను.
   ```
2. Tap **Read this order**. **You should see** Sneha's order, then a red banner: **"Not by … 22 Dec"** with an **"Offer … 25 Dec"** button.
3. Tap a **🔍**. It shows the exact words that value came from.
4. Tap **Offer … 25 Dec**. The banner turns green.
5. Change the phone number to **your own**, then tap **Reply on WhatsApp**. WhatsApp should open with a message ready. You don't need to send it.
6. Go back and tap **Confirm order**. Sneha should now be in the 📋 Orders tab.

### A3. ⭐ Share a voice note from WhatsApp (the most important test)
1. Ask Likitha to send you a **WhatsApp voice note under 30 seconds**, spoken naturally:
   > నమస్తే అన్నా, నా పేరు స్నేహ. ఒక డిజైనర్ బ్లౌజ్ కావాలి, ఈ నెల 22 కి కావాలి. చాతీ 34, నడుము 28. 1800 అన్నారు, 500 అడ్వాన్స్ GPay చేశాను.
2. **Start your phone's screen recorder.** We may use this in the demo video.
3. In WhatsApp, **long-press the voice note** → **⋮** or the share icon → **Share** → **Season Rush**.
4. **You should see** "Listening to the voice note…", "Reading the order…", "Checking your calendar…", and then the order.
5. Open **What we heard** at the bottom and check the Telugu text against what was said.

If **Season Rush isn't in the Share list**, open the app once from its icon and try again. Still missing? Use **📎 Voice note / photo** in the app, and tell us.

### A4. Other ways to add an order
- **🎙️ Record voice note:** allow the microphone, speak an order in Telugu or Hindi, then tap **Stop and send**.
- **📎 Photo:** write a made-up slip by hand (a name, "blouse", "chest 36, waist 30", a date) and pick its photo.

### A5. The other screens
1. **☀️ Today:** tap **Make today's plan**. A short summary appears. Telugu is text only, because Amazon Polly has no Telugu voice.
2. **📅 Calendar:** tap 22 Dec → nothing more fits. Tap 28 Dec → it says how many more hours you can promise.
3. **📋 Orders:** tap an order → **Ready msg**. A message appears in the customer's language. These are made-up customers, so **don't send it**.

---

## Part B: run it on your laptop

### B1. Install the tools (skip what you have)

| Tool | Where | Note |
|---|---|---|
| Git | https://git-scm.com/downloads | defaults are fine |
| Python **3.12 or 3.13** | https://www.python.org/downloads/ | on Windows, tick **"Add python.exe to PATH"** |
| Node.js **22 LTS** | https://nodejs.org/ | defaults are fine |

Close every terminal, then open a new PowerShell (Mac: Terminal).

### B2. Get the code

**Windows:**
```powershell
cd $HOME\Desktop
git clone -b speech-to-text https://github.com/likithareddykallem/SeasonRush SeasonRush
cd SeasonRush
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```
**Mac:**
```bash
cd ~/Desktop
git clone -b speech-to-text https://github.com/likithareddykallem/SeasonRush SeasonRush
cd SeasonRush
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```
**You should see** `182 passed` (or a little more).

- **Already have the folder?** Open it in the terminal and run `git fetch`, `git checkout speech-to-text`, `git pull`. Then activate `.venv` and run the last two lines above.
- **"running scripts is disabled"?** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then the Activate line again.

### B3. Add your own free AI key
1. Open https://aistudio.google.com/apikey, sign in with Google, and tap **Create API key**. Copy it. If it asks you to set up billing, stop and tell us.
2. Make your settings file:
   - Windows: `copy .env.example .env` then `notepad .env`
   - Mac: `cp .env.example .env` then `open -e .env`
3. Paste the key after `GEMINI_API_KEY=` and save. Leave the Sarvam and Anthropic lines empty.

**Never share this key** in chat, a screenshot or GitHub. Git ignores `.env`, so it won't be committed.

### B4. Test the AI
```powershell
python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt
```
**You should see** a draft order for Sneha (the name may be in Telugu), one designer blouse, and "Not by 22 Dec … Offer 25 Dec".

Now a voice note. Save one from WhatsApp to your laptop, then use its real path:
```powershell
python scripts/ingest_local.py "C:\path\to\voice-note.ogg"
```
**You should see** the Telugu or Hindi text, then the order.

### B5. Open the app on the laptop
**Terminal 1** (with `(.venv)` showing), leave it running:
```powershell
python scripts/dev_server.py
```
**Terminal 2**, in the SeasonRush folder:
```powershell
cd web
npm install
npm run dev
```
Open **http://localhost:5173** in Chrome and repeat A2, A4 and A5. No PIN is needed here. The morning plan is text only, because the voice comes from AWS. Press **Ctrl+C** in both terminals when you finish.

### If something goes wrong

| You see | Do this |
|---|---|
| `GEMINI_API_KEY is not set` | The key is missing in `.env`, or the file was saved as `.env.txt` |
| `API key not valid` | Copy the key again, with no spaces |
| `no Gemini model could answer` with HTTP 429 | The free limit is used up. Wait a few minutes; if it continues, tell us |
| "No connection to the server" in the app | Start Terminal 1 first, then refresh the page |

To see the screens without any AI, run `python scripts/dev_server.py --fake`. It gives the same sample order whatever you type, so **never film it**.

---

## Send this back

Copy this into the team chat and fill it in:
```
A1 installed, opens full screen:      ✅/❌
A2 typed message, offers 25 Dec:      ✅/❌
A3 WhatsApp voice note shared:        ✅/❌   seconds from share to order:
A3 "What we heard" is correct:        ✅/❌   wrong words:
A4 recorded in the app:               ✅/❌
A4 photo of a slip:                   ✅/❌
A5 today / calendar / orders:         ✅/❌
B2 tests passed:                      ✅/❌
B4 text and voice on the laptop:      ✅/❌
Wrong name, date, price or size:
Anything confusing:
Phone model:
```
Also send a screenshot of each ❌ and the screen recording from A3.
