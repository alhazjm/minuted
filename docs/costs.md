# What it costs — measured, then compared

## Measured (logged per run in `meta.json`)

AssemblyAI universal-3.5-pro: USD 0.21/h + diarisation 0.02/h + keyterms 0.05/h = **0.28/recorded hour**; +0.02/h when `identify.py` names the speakers; +0.045/h for the experimental diarisation tier (off by default — it measured worse, see [speakers.md](speakers.md)). LLM summary at list rates: fractions of a cent per call on the default cost-tier model.

Real runs: a 42-minute call = USD 0.1976 transcription + 0.0033 summary = **USD 0.20**. A 90-minute meeting ≈ **USD 0.43** all-in. A 56-second smoke test = USD 0.005. AssemblyAI starts you with USD 50 free credit (~178 hours).

Everything else is free at this volume: Resend (3,000 emails/month), GitHub Actions (private repo, 2,000 min/month; a run uses 1–3 min), git storage.

## Compared (USD list prices, per user, annual billing; verified 19 Aug 2026 — they WILL drift, re-verify before quoting)

Volume assumption: 5 calls × 1.5 h a week ≈ **32 recorded hours/month**, one person, several clients, in-person recordings on an iPhone.

| Option | USD/month | Records in-person from an iPhone? | Custom vocabulary | Where the output lives |
|---|---|---|---|---|
| **This pipeline** | **~9.1** usage-based (~0.43 per 90-min call) | Yes — Voice Memos → share sheet → one tap | **Per client**, up to 1,000 keyterms + deterministic aliases, human-reviewed candidates | Your private git repo + email + GitHub Issues. Transcript never leaves the repo |
| Otter Pro | 8.33 | Yes | 100 names + 100 terms, one list | Otter cloud; no API. 1,200 min/month cap = 20 h; 90-min cap per conversation |
| Otter Business | 19.99 | Yes | 800 + 800, workspace-wide, one list | Otter cloud. Trains on your recordings by default |
| Google Workspace Business Standard (Meet notes) | 14 | In-person mode on iOS from 31 Aug 2026 | None | Google Doc + recap email |
| Zoom Workplace Pro | 14.16 | Yes | Only with ZoomMate licence (+16.67/mo) | Zoom portal + email |
| Microsoft 365 + Copilot | 25–28 | Only with Copilot licence; 120-min cap | Tenant-wide admin dictionary | OneDrive/SharePoint/Loop |
| Fireflies Pro | 10 | Yes; 2-h cap | One workspace list | Fireflies cloud; API. Closest hosted rival on price |
| Krisp Core | 8 | Yes | 750 words, workspace-wide | Krisp cloud; .txt export |
| Granola Business | 14 | Records live; **no upload** of an existing memo | One jargon list | Granola cloud |
| Notion Business (AI Meeting Notes) | 20 | Yes | None | Notion pages; labels tuned for 1:1s |
| Plaud + Unlimited | 19.99 + device 159–190 | Yes (hardware) | 500 words, account-wide | Plaud cloud |
| Apple built-in (iOS 18+) | 0 | Yes | None | On device. **No speaker labels**, no action items |
| DIY on OpenAI STT | ~9–12 usage | Build the plumbing yourself | keywords but no diarisation, or diarisation but no vocabulary (~23-min/request cap) | Wherever your script puts it |
| DIY on Deepgram Nova-3 | ~8.3–10.8 usage | Build it yourself | Keyterms +0.08/h; diarisation included | Yours. Cheap rate assumes staying in their data programme |
| DIY on Meta Muse Voice Transcribe (Sep 2026) | ~6 usage (0.18/h flat incl. diarisation + keywords) | Build it yourself — file endpoint is mono PCM WAV only, ≤10 min / 32 MB per request, no URL ingestion: 9+ chunks per 90-min call | `keywords` biasing included | Yours. ZDR at parity; best published DER, but labels are not consistent across chunks and there is no roster Speaker ID |
| DIY local Whisper (whisper.cpp / WhisperX) | 0 | Files must reach a Mac; nothing is one-tap | Weak (~224-token prompt); WhisperX for diarisation | Yours, fully offline |

**Reading the table honestly.** On price alone the pipeline is level with the cheapest hosted apps and 1.5–3× cheaper than the ones most people would pick — and its cost scales with hours recorded, so a quiet month costs cents while every subscription is flat. What none of the alternatives offer at any price: per-client vocabularies improved through a reviewed queue, a transcript in a repo you control, actions that become GitHub Issues, no seat to cancel. What you give up: a bot that joins Zoom/Meet, live captions, a searchable web UI (you have `git grep`), and someone else's uptime — you own the plumbing.

**Watch-outs that matter more than price:** Otter trains on your recordings by default; Deepgram's cheap rate assumes their data programme; **AssemblyAI may use submitted audio for training unless you opt out in the dashboard — do this once**; OpenAI's API does not train on API data by default. AssemblyAI deletes async transcripts after 30 days — the repo is the record.

## Why AssemblyAI — the STT bake-off, explicitly

The pipeline needs four things from a speech-to-text vendor **at once**: (1) diarisation that holds up on mono room audio, (2) per-request custom vocabulary (the per-client dictionaries are the point of the project), (3) an HTTPS upload endpoint an iOS Shortcut can POST raw bytes to plus an async job an Action can poll, and (4) no per-request duration cap that breaks a 90-minute meeting. As of Aug 2026:

- **OpenAI STT** — `gpt-transcribe` has `keywords` but **no diarisation**; `gpt-4o-transcribe-diarize` has diarisation but **no vocabulary** and a ~23-min per-request cap. Fails (1)+(2) together at any price.
- **Deepgram Nova-3** — the closest real alternative: diarisation included, keyterms +0.08/h, comparable all-in cost. The catch: the cheap rate assumes you stay enrolled in their model-improvement (training) programme; opting out roughly **doubles** it. If that trade reads differently to you, `scripts/transcribe.py` is the only file you'd swap.
- **Gemini 3.5 Transcribe** (evaluated Aug 2026) — price parity with AssemblyAI, but diarisation capped at ~30 minutes per request, no speaker hints / roster identification, and the Shortcut's raw-bytes upload path doesn't fit its API. Not a drop-in.
- **Meta Muse Voice Transcribe 1.0** (launched 1 Sep 2026, evaluated the same week) — on paper the strongest challenger: USD 0.18/h flat *including* diarisation and `keywords` biasing (vs 0.28/h here), the best published diarisation error rate (17.5% vs AssemblyAI U3.5 Pro's 21.1%, on Meta's own chart), zero-data-retention at the same price, 25 languages with code-switching. What kills it for this pipeline: the file endpoint takes **mono 16-bit PCM WAV only, at most 10 minutes / 32 MB per request, synchronously, with no URL ingestion** — and the streaming endpoint must be fed at real-time pace and stops at 60 minutes. A 90-minute Voice Memo would mean ffmpeg conversion plus nine-plus chunks, and speaker labels are documented as "session-scoped identifiers" with no consistency across requests — so cluster A in chunk one is not A in chunk two, which breaks whole-meeting diarisation, and there is no roster-based Speaker Identification at all. Fails (3) and (4) outright; (1) survives only inside a chunk. Re-check the moment Meta ships an async long-file endpoint — the price and DER are real.
- **Local Whisper** (whisper.cpp / WhisperX) — free and fully private, but nothing is one-tap (files must reach a Mac), the ~224-token prompt is a weak substitute for keyterms, and diarisation means bolting on WhisperX yourself.

AssemblyAI was the only one clearing all four; it also carries the one setup obligation worth repeating: **opt out of training in the dashboard (Data Controls) once**.
