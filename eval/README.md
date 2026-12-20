# Extraction evaluation set

13 hand-written messages (Telugu, Telugu in English letters, Hindi, Hinglish, English) with the right
answer for each in `expected/<name>.json`. They cover the hard cases a tailor actually sends:
two blouses in one note, centimetres instead of inches, "day after tomorrow", "kal", no date at all,
"same as last time", a father-and-son order, a trial date separate from delivery, +91 phone numbers.

```
python scripts/eval_extraction.py            # uses the provider in .env (run smoke_ai.py first)
python scripts/eval_extraction.py --write    # also writes eval/RESULTS.md for the main README
python scripts/eval_extraction.py --model anthropic.claude-sonnet-5-5   # compare models
```

**Real voice notes and photos** (with the tailor's permission) go in `eval/private/samples/` with answers in
`eval/private/expected/`. That folder is gitignored, so real names and phone numbers never reach GitHub.
Audio (`.ogg`, `.opus`, `.m4a`, `.mp3`) goes through the configured speech-to-text first (Amazon Transcribe needs the deployed stack).
Photos (`.jpg`, `.png`, `.webp`) go straight to the model. Don't use Gemini's free tier for real customers' data.

Expected format: `customer_name`, `phone`, `language`, `items` (list of item types, one per piece),
`measurements` (`{name: inches}`), `delivery_date`, `trial_date`, `price`, `advance_paid`. `null` means
"the message doesn't say": the model must also return null. Inventing a value counts as wrong.
All samples assume today is **2026-12-17**.
