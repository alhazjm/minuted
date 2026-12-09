# minuted

## "Wet Ink"

_Only this section is written by me; everything else in this repo is AI-assisted_

**Tl;dr (What this does)** - One tap on your iPhone turns a meeting recording into a diarised transcript, a summary with action items, an email, and GitHub Issues — committed to a private repo you own. No app or subscription is needed (*a dictation model is needed). It works via an iOS Shortcut + one GitHub Actions workflow.

| | |
|---|---|
| **Why I built this** | 1. I realised I was at a disadvantage during f2f meetings with no Otter/Google/Zoom listening in; I still needed summaries and action items  <br>  2. I was determined that I did not need a Pocket/Plaud or an iPhone app equivalent.  |
| **Status** | I use it extensively for offline meetings; a 90-minute meeting worked with no issues. I also find myself using it for planning family events. Tip: use an external mic for clearer audio, otherwise the iPhone mic is sufficient. |
| **What I verified myself** | • I ran this myself end-to-end on my own phone on real meetings <br>• The cost figures are read from meta.json of real runs <br>• I built the Shortcut step-by-step on my phone (you need to have patience for this) <br>• The dictionary review loop works <br>• Emails arrived and issues were created  |
| **What I didn't verify** | • This public copy has never processed a real call <br>• Competitor prices were checked once on 19 Aug 2026 - I've not ran a review since <br>• I have not tested this on non-English audio |
| **Me vs AI** | • I set the workflow; I knew I wanted it to start with the iPhone and end with an email of the meeting summary and action items. <br>• I also knew I wanted - speaker diarisation; a vocab injection (for example within a particular project, the client/company names and jargon) that would self-improve over time; a processor capable of processing long audio files so there is no need for audio chunking; summary and action items stored as md within the project repo that serves as memory. <br>• The AI worked around the constraints that I set for it. I did the tests and the prompt & workflow refining. |


## How

```
Voice Memos → share sheet → iOS Shortcut
  audio → AssemblyAI /v2/upload            (diarisation + your per-client vocabulary)
  upload_url + client/title/date → GitHub repository_dispatch
GitHub Action
  → calls/<date>-<client>/{transcript.md, summary.md, actions.json, meta.json} committed
  → summary email (Resend) · one Issue per action you own
  → unknown terms → a review queue you promote by hand
```

The one-tap run labels speakers with letters (A, B, C…). Putting names on them is a separate command you run by hand from a checkout: [docs/speakers.md](docs/speakers.md).

Three rules hold it together: **audio never touches git** (only a URL travels) · **the dictionary never touches the phone** (keyterms merge inside the Action) · **nothing guesses** — vocabulary is human-promoted, ambiguous speakers stay letters, and `transcript.md` is never rewritten.

## Before you record

Tell everyone in the room that you are recording, and get their agreement. The audio goes to AssemblyAI; the transcript goes to your LLM provider and, attached to the summary email, through Resend to your inbox. Whether a given meeting may be recorded at all is yours to check: the law where you are, your employer's policy, the client's contract or NDA.

## Cost

~USD 0.43 per 90-minute meeting, usage-based (~$9/month at 32 recorded hours; a quiet month costs cents). Every run logs its exact cost to `meta.json`. Why AssemblyAI, and the comparison against Otter, Fireflies, Deepgram, Whisper & co: [docs/costs.md](docs/costs.md).

## Setup

1. [Repo, secrets, AssemblyAI, Resend](docs/setup.md) — ~30 min. **Keep your copy PRIVATE, and never make it by forking** (a fork of a public repo is always public): `calls/` will hold real names and real conversations.
2. [Build the iOS Shortcut](docs/shortcut.md) — ~15 min, tap by tap.
3. [Per-client dictionaries](docs/dictionaries.md) — the vocabulary loop.
4. [Speaker attribution](docs/speakers.md) — read before trusting a transcript.

A fully worked example client (dictionary, mis-hearing aliases, roster) lives in [tests/fixtures/clients/](tests/fixtures/clients/) — it's what the test suite runs against; copy it as a starting point.

**For**: one person recording in-person client meetings, several clients with different vocabularies, already lives in GitHub. **Not for**: teams needing a shared workspace, bot-joins-your-Zoom workflows, or no-third-party-cloud environments.

MIT — [LICENSE](LICENSE).
