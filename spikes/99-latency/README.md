# Spike #99 — LLM latency against the 30-second add-on execution cap

Measured 8 Aug 2026 for wayfinder ticket
[#99](https://github.com/RaphS03/fit3162-gmail-ai-assistant/issues/99).

## What this measures

Wall-clock end-to-end time for the three add-on operations — classify, summarise,
draft — across three synthetic thread sizes and three models, called directly
against the Gemini API. Synthetic mail only (NFR-01); no real inbox was touched.

## What it does NOT measure

- `UrlFetchApp` latency from Google's infrastructure. These calls came from a
  local machine, so they capture model time, not platform time.
- Gmail thread fetch, Apps Script startup, or card render — all of which also
  come out of the same 30-second budget.
- Paid-tier (Tier 1) latency. These ran on free-tier quota.

Treat every number here as a **lower bound**. The Apps Script overhead delta is
still outstanding and rides along with the #100 session.

## Reproducing

```sh
export API_KEY=<a Gemini API key>
python3 harness.py lite    lite.json      # 3.5 Flash-Lite, default + low thinking, 3 reps
python3 harness.py flash   flash.json     # 3.5 Flash, default thinking, 1 rep
python3 harness.py flash25 flash25.json   # 2.5 Flash — fails, see below
```

Call spacing is derived from each model's free-tier RPM, so the sweep is slow by
design. 72 calls total, 63 successful.

## Results

Medians over the reps recorded in the JSON files:

| Model | Task | short | medium | long | thinking tokens |
|---|---|---|---|---|---|
| 3.5 Flash-Lite | classify | 1.16s | 1.08s | 1.20s | 0 |
| 3.5 Flash-Lite | summarise | 0.94s | 1.06s | 1.28s | 0 |
| 3.5 Flash-Lite | draft | 1.12s | 0.96s | 1.15s | 0 |
| 3.5 Flash | classify | 2.70s | 3.26s | 0.68s* | 307–533 |
| 3.5 Flash | summarise | 2.53s | 3.36s | 4.14s | 428–616 |
| 3.5 Flash | draft | 5.16s | 5.52s | 5.07s | ~1,000 |

\* n=1 and out of line with the rest of the row; treat as noise, not as evidence
that long threads are faster.

**Worst case observed: 5.52s against a 30s cap.**

## Three findings beyond the headline

1. **Thread length is not the driver; thinking tokens are.** A 1,650-token thread
   costs Flash-Lite no more than a 98-token one. Flash spent ~1,000 thinking
   tokens producing a 62-token draft, and that is where its 5s goes.
2. **`gemini-2.5-flash` is no longer available to new users.** All 9 calls failed
   with that message. The model named throughout Semester 1 planning cannot be
   used by this project — see #87.
3. **`thinkingLevel: "low"` is not a suppression switch on Flash-Lite.** It
   *enabled* thinking on some calls (353 thinking tokens where the default
   produced none) and made summarise-long slower — 3.05s vs 1.28s. Verify the
   knob empirically before relying on it.
