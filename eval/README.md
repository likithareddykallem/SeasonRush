# Extraction evaluation set

Each `samples/<name>.txt` (or `.ogg` / `.jpg`) has a hand-written answer in `expected/<name>.json`.
Run `python scripts/eval_extraction.py` to get per-field accuracy. Put the numbers in the main README.

**Day 3 goal: 10–15 samples**, including real voice notes and photos from your tailor (with permission).
Keep anything with real customer names or phone numbers in `eval/private/`, which is gitignored.

Expected format: `customer_name`, `phone`, `language`, `items` (list of item types, one per piece),
`measurements` (`{name: inches}`), `delivery_date`, `trial_date`, `price`, `advance_paid`. `null` means
"the message doesn't say": the model must also return null (no inventing).
All samples assume today is **2026-12-17**.
