# Building Season Rush with Claude Code (Days 2–4)

Open the repo in Claude Code. It reads `CLAUDE.md` automatically. For each step: plan mode first (Shift+Tab), review the plan, then build. End each prompt with "run it and show me the output". Commit after each working step. Before merging, run `/code-review`. After each step, ask: *"explain this as if I'll be asked about it in an Amazon interview."*

**A = backend and AWS · B = AI and app**

## Day 2: pipeline + app skeleton (Milestone 2: share a voice note on a real phone → draft with verdict)
**A1:**
> Read PLAN.md §2 and §6. Add Lambda handlers in `backend/handlers/` (uploads, ingest, orders, check) and an HTTP API to SeasonRushStack, plus an IngestWorkflow state machine (Transcribe for audio → extract → capacity check → save draft). Orders persist in the Orders table; the shop profile in Shops (seed it from `seasonrush.seed`). Package `backend/seasonrush` into the Lambdas. Deploy and show me curl calls for each endpoint.

**B1:**
> Create `web/` with React + Vite + Tailwind as an installable PWA. Its manifest needs a `share_target` (POST, multipart, accepting `audio/*`, `image/*`, `text/plain`) so WhatsApp's Share sheet can send to it. Build the "New order" flow: upload via a presigned URL → start ingest → poll → draft card with 🔍 source quotes, ⚠️ uncertain fields, and the capacity banner with "Offer <date>" / "Accept". Mobile-first with big buttons, and interface text in Telugu/Hindi/English from a strings table. Test on a real Android phone.

## Day 3: daily use + polish
**A2:**
> Add the morning plan: an EventBridge Scheduler at 07:00 Asia/Kolkata → Lambda builds `today_list()` → Claude writes a 3-sentence friendly summary in the shop's language → Polly (Hindi/English voice; Telugu falls back to text) → MP3 in S3 under audio/. Add `/today`, `/pulse`, `/money` and `/orders/{id}/notify` (Claude writes the update in the customer's language → `whatsapp_link()`).

**B2:**
> Build the Today screen (▶ Play, stitching list with ticks, trials, deliveries), the Season Pulse calendar (colour by status, tap a day to see promisable hours and deliveries), the Orders list with Notify buttons, and Settings (hours, helpers, item times, catalogue preset tailor/baker). Add loading, empty and error states.

**Both:**
> Grow `eval/` to 10–15 samples, including real voice notes and photos (private ones in eval/private/). Extend `scripts/eval_extraction.py` to handle audio (via Transcribe) and images. Run it, show per-field accuracy, and propose prompt fixes for the failures without overfitting to single samples.

## Day 4: story
> Using PLAN.md, the accuracy table and the repo, update README.md: problem (with the tailor's quote), demo GIF, how it works, architecture diagram, AWS services and why, capacity algorithm, accuracy, privacy, limitations, "Built with Claude Code". Claim only what we built.
